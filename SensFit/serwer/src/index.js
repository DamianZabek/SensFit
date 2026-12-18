// SensFit access server (Cloudflare Worker).
//
// Lets members of the SensFit Discord server into SensFit (no role is needed).
// The app receives a signed "bilet" (ticket) from here and verifies it on its own, also offline.
//
//   GET  /login?port=53682&state=...  redirects to the Discord login
//   POST /bilet    {code, redirect_uri, hw}  returns a new ticket after logging in
//   POST /odnow    {bilet, hw}               returns a new ticket without logging in (membership is checked again)
//   POST /zdarzenie {bilet, hw, typ, ...}    anonymous statistics from the app
//   POST /api/pobrania {data, src}           download counts from the update server (header x-sekret = STAT_SEKRET)
//
// Settings (wrangler.toml [vars]): DISCORD_CLIENT_ID, GUILD_ID, WAZNOSC_GODZ, MAX_KOMPUTEROW
// Secrets (wrangler secret put):   DISCORD_CLIENT_SECRET, KLUCZ_PRYWATNY (JWK produced by klucze.py)
// KV storage (binding "KONTA"):    u:<Discord id> -> Discord tokens and the list of computers
// KV storage (binding "STATYSTYKI"): d:YYYY-MM-DD -> daily counters (only written here, the admin panel reads them)

const DISCORD = "https://discord.com/api/v10";
const ODNOWIENIE_MAX_DNI = 60; // a ticket older than this many days requires a new login

export default {
  async fetch(req, env) {
    const url = new URL(req.url);
    try {
      if (req.method === "GET" && url.pathname === "/login") return login(url, env);
      if (req.method === "POST" && url.pathname === "/bilet") return await nowyBilet(req, env);
      if (req.method === "POST" && url.pathname === "/odnow") return await odnow(req, env);
      if (req.method === "POST" && url.pathname === "/zdarzenie") return await zdarzenie(req, env);
      if (req.method === "POST" && url.pathname === "/api/pobrania") return await pobrania(req, env);
      if (url.pathname === "/") return new Response("SensFit - serwer dostępu działa.");
      return odp(404, { blad: "nie_ma" });
    } catch (e) {
      if (e instanceof Odmowa) return odp(e.status, { blad: e.kod, komunikat: e.message });
      console.log("blad", e && e.stack);
      return odp(500, { blad: "serwer", komunikat: "Błąd serwera. Spróbuj za chwilę." });
    }
  },
};

class Odmowa extends Error {
  constructor(status, kod, komunikat) {
    super(komunikat);
    this.status = status;
    this.kod = kod;
  }
}

function odp(status, dane) {
  return new Response(JSON.stringify(dane), {
    status,
    headers: { "content-type": "application/json; charset=utf-8" },
  });
}

// Login

function adresZwrotny(port) {
  const p = Number(port);
  if (!Number.isInteger(p) || p < 1024 || p > 65535) throw new Odmowa(400, "port", "Zły port.");
  return `http://127.0.0.1:${p}/callback`;
}

function login(url, env) {
  const redirect = adresZwrotny(url.searchParams.get("port"));
  const state = (url.searchParams.get("state") || "").slice(0, 100);
  const cel = new URL("https://discord.com/oauth2/authorize");
  cel.searchParams.set("client_id", env.DISCORD_CLIENT_ID);
  cel.searchParams.set("response_type", "code");
  cel.searchParams.set("redirect_uri", redirect);
  cel.searchParams.set("scope", "identify guilds.members.read");
  cel.searchParams.set("state", state);
  cel.searchParams.set("prompt", "none"); // later logins without asking for consent again
  return Response.redirect(cel.toString(), 302);
}

async function nowyBilet(req, env) {
  const { code, redirect_uri, hw } = await req.json();
  sprawdzHw(hw);
  if (!code || typeof code !== "string") throw new Odmowa(400, "kod", "Brak kodu logowania.");
  let port = null;
  try {
    port = new URL(redirect_uri).port;
  } catch {}
  if (!port || redirect_uri !== adresZwrotny(port)) throw new Odmowa(400, "redirect", "Zły adres zwrotny.");

  const tokeny = await tokenDiscord(env, { grant_type: "authorization_code", code, redirect_uri });
  const czlonek = await sprawdzCzlonka(tokeny.access_token, env);
  const id = czlonek.user.id;

  const istniejace = await env.KONTA.get(`u:${id}`, "json");
  const konto = istniejace || { hw: [] };
  dodajKomputer(konto, hw, env);
  zapiszTokeny(konto, tokeny);
  konto.nazwa = czlonek.user.global_name || czlonek.user.username;
  await env.KONTA.put(`u:${id}`, JSON.stringify(konto));
  if (!istniejace) await licznik(env, "logowania_nowe"); // funnel, no ID in the statistics
  await licznik(env, "uruchomienia");
  console.log("login", id, konto.nazwa);
  return odp(200, { bilet: await wystawBilet(env, id, konto.nazwa, hw) });
}

async function odnow(req, env) {
  const { bilet, hw } = await req.json();
  sprawdzHw(hw);
  const dane = await odczytajBilet(env, bilet);
  if (!dane || dane.hw !== hw) throw new Odmowa(401, "bilet", "Zaloguj się ponownie.");
  if (Date.now() / 1000 - dane.iat > ODNOWIENIE_MAX_DNI * 86400)
    throw new Odmowa(401, "bilet", "Zaloguj się ponownie.");

  const konto = await env.KONTA.get(`u:${dane.uid}`, "json");
  if (!konto || !konto.hw.includes(hw)) throw new Odmowa(401, "bilet", "Zaloguj się ponownie.");

  let token = konto.at;
  if (!token || konto.at_do < Date.now() + 3600e3) {
    let nowe;
    try {
      nowe = await tokenDiscord(env, { grant_type: "refresh_token", refresh_token: konto.rt });
    } catch (e) {
      if (e instanceof Odmowa && e.kod === "discord_token") throw new Odmowa(401, "bilet", "Zaloguj się ponownie.");
      throw e;
    }
    zapiszTokeny(konto, nowe);
    await env.KONTA.put(`u:${dane.uid}`, JSON.stringify(konto));
    token = nowe.access_token;
  }
  const czlonek = await sprawdzCzlonka(token, env);
  await licznik(env, "uruchomienia"); // a start with internet, membership checked
  return odp(200, { bilet: await wystawBilet(env, dane.uid, czlonek.user.global_name || czlonek.user.username, hw) });
}

// Discord

async function tokenDiscord(env, pola) {
  const r = await fetch(`${DISCORD}/oauth2/token`, {
    method: "POST",
    headers: { "content-type": "application/x-www-form-urlencoded" },
    body: new URLSearchParams({
      client_id: env.DISCORD_CLIENT_ID,
      client_secret: env.DISCORD_CLIENT_SECRET,
      ...pola,
    }),
  });
  if (r.status >= 500) throw new Error(`Discord token ${r.status}`);
  if (!r.ok) throw new Odmowa(401, "discord_token", "Logowanie Discord nie powiodło się. Spróbuj jeszcze raz.");
  return r.json();
}

async function sprawdzCzlonka(accessToken, env) {
  const r = await fetch(`${DISCORD}/users/@me/guilds/${env.GUILD_ID}/member`, {
    headers: { authorization: `Bearer ${accessToken}` },
  });
  if (r.status === 404) throw new Odmowa(403, "brak_serwera", "Nie jesteś na serwerze Discord SensFit. Dołącz do serwera i zaloguj się ponownie.");
  if (r.status === 401) throw new Odmowa(401, "bilet", "Zaloguj się ponownie.");
  if (!r.ok) throw new Error(`Discord member ${r.status}`);
  return r.json(); // open beta: membership of the server is enough, the role is not checked
}

function zapiszTokeny(konto, t) {
  konto.at = t.access_token;
  konto.at_do = Date.now() + t.expires_in * 1000;
  konto.rt = t.refresh_token;
}

function sprawdzHw(hw) {
  if (typeof hw !== "string" || !/^[0-9a-f]{32}$/.test(hw)) throw new Odmowa(400, "hw", "Zły kod komputera.");
}

function dodajKomputer(konto, hw, env) {
  if (konto.hw.includes(hw)) return;
  const max = Number(env.MAX_KOMPUTEROW || 2);
  if (konto.hw.length >= max)
    throw new Odmowa(409, "limit_komputerow",
      `To konto Discord jest już używane na ${max} komputerach. Napisz do autora SensFit, żeby zwolnił miejsce.`);
  konto.hw.push(hw);
}

// Ticket (Ed25519)
// A ticket is base64url(JSON) + "." + base64url(signature). The app has the public key built in.

let kluczCache = null;
async function kluczPrywatny(env) {
  if (!kluczCache) {
    kluczCache = await crypto.subtle.importKey("jwk", JSON.parse(env.KLUCZ_PRYWATNY), { name: "Ed25519" }, true, ["sign"]);
  }
  return kluczCache;
}

async function kluczPublicznyZPrywatnego(env) {
  const jwk = JSON.parse(env.KLUCZ_PRYWATNY);
  return crypto.subtle.importKey("jwk", { kty: "OKP", crv: "Ed25519", x: jwk.x }, { name: "Ed25519" }, true, ["verify"]);
}

async function wystawBilet(env, uid, nazwa, hw) {
  const teraz = Math.floor(Date.now() / 1000);
  const dane = { v: 1, uid, nazwa, hw, iat: teraz, exp: teraz + Number(env.WAZNOSC_GODZ || 72) * 3600 };
  const tresc = b64url(new TextEncoder().encode(JSON.stringify(dane)));
  const podpis = await crypto.subtle.sign({ name: "Ed25519" }, await kluczPrywatny(env), new TextEncoder().encode(tresc));
  return `${tresc}.${b64url(new Uint8Array(podpis))}`;
}

// Reads a ticket for renewal: the signature has to be ours, the expiry date may already be in the past.
async function odczytajBilet(env, bilet) {
  if (typeof bilet !== "string" || bilet.length > 2000) return null;
  const [tresc, podpis] = bilet.split(".");
  if (!tresc || !podpis) return null;
  const ok = await crypto.subtle.verify({ name: "Ed25519" }, await kluczPublicznyZPrywatnego(env),
    zB64url(podpis), new TextEncoder().encode(tresc));
  if (!ok) return null;
  try {
    return JSON.parse(new TextDecoder().decode(zB64url(tresc)));
  } catch {
    return null;
  }
}

function b64url(bajty) {
  let s = "";
  for (const b of bajty) s += String.fromCharCode(b);
  return btoa(s).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");
}

function zB64url(s) {
  const b = atob(s.replace(/-/g, "+").replace(/_/g, "/") + "===".slice((s.length + 3) % 4));
  return Uint8Array.from(b, (c) => c.charCodeAt(0));
}

// ---------------------------------------------------------------- statistics
// One document per day (UTC) in a separate KV "sensfit-statystyki" (binding STATYSTYKI), without user IDs:
//   d:YYYY-MM-DD = { pobrania: {src: n}, logowania_nowe, gsi_pierwszy, sesje_ukonczone, uruchomienia }
// The admin panel reads this KV with its own Worker; this Worker does not serve anything from it.
// Statistics are an extra: a write error (for example the KV write limit) never breaks the login.
// shortcut: the read and write of a document is not atomic (simultaneous events can undercount slightly),
// good enough for a few hundred events a day; with more traffic use a Durable Object or Analytics Engine.

const TYPY_APLIKACJI = { gsi_pierwszy: "gsi_pierwszy", sesja_ukonczona: "sesje_ukonczone" };
const DNI_STATYSTYK = 90; // documents expire on their own after this many days

function dzis() {
  return new Date().toISOString().slice(0, 10);
}

// Changes the document of day `data` with `zmien(d)`; returns false when the binding is missing or the write failed.
async function zmienDzien(env, data, zmien) {
  if (!env.STATYSTYKI) return false;
  try {
    const klucz = `d:${data}`;
    const d = (await env.STATYSTYKI.get(klucz, "json")) || {};
    zmien(d);
    await env.STATYSTYKI.put(klucz, JSON.stringify(d), { expirationTtl: DNI_STATYSTYK * 86400 });
    return true;
  } catch (e) {
    console.log("statystyka", e && e.message);
    return false;
  }
}

const licznik = (env, pole) => zmienDzien(env, dzis(), (d) => { d[pole] = (d[pole] || 0) + 1; });

// POST /zdarzenie {bilet, hw, typ} from the app, one attempt, empty response
async function zdarzenie(req, env) {
  const { bilet, hw, typ } = await req.json();
  if (!Object.hasOwn(TYPY_APLIKACJI, typ)) throw new Odmowa(400, "typ", "Nieznane zdarzenie.");
  sprawdzHw(hw);
  const dane = await odczytajBilet(env, bilet); // our signature; validity as for /odnow
  if (!dane || dane.hw !== hw || Date.now() / 1000 - dane.iat > ODNOWIENIE_MAX_DNI * 86400)
    throw new Odmowa(401, "bilet", "Zaloguj się ponownie.");
  await licznik(env, TYPY_APLIKACJI[typ]);
  return new Response(null, { status: 204 });
}

// POST /api/pobrania {data, src: {channel: count}} once a day from a script on the update server (x-sekret header)
async function pobrania(req, env) {
  const sekret = req.headers.get("x-sekret") || "";
  if (!env.STAT_SEKRET || !(await rowne(sekret, env.STAT_SEKRET))) throw new Odmowa(403, "sekret", "Brak dostępu.");
  const { data, src } = await req.json();
  if (!/^\d{4}-\d{2}-\d{2}$/.test(data || "") || typeof src !== "object" || !src)
    throw new Odmowa(400, "dane", "Złe dane.");
  const kanaly = {};
  for (const [kanal, ile] of Object.entries(src).slice(0, 50)) {
    const nazwa = String(kanal).toLowerCase().replace(/[^a-z0-9_-]/g, "").slice(0, 32) || "brak";
    kanaly[nazwa] = Math.max(0, Math.floor(Number(ile) || 0));
  }
  // overwrite, not add: running the script again for the same day does not double the numbers
  if (!(await zmienDzien(env, data, (d) => { d.pobrania = kanaly; }))) throw new Odmowa(503, "statystyki", "Statystyki niedostępne.");
  return odp(200, { ok: true });
}

async function rowne(a, b) {
  const [x, y] = await Promise.all([a, b].map((s) => crypto.subtle.digest("SHA-256", new TextEncoder().encode(s))));
  const u = new Uint8Array(x), w = new Uint8Array(y);
  let roznica = 0;
  for (let i = 0; i < u.length; i++) roznica |= u[i] ^ w[i];
  return roznica === 0;
}
