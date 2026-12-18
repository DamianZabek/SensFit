"""SensFit program logic without a GUI (shared by the GUI versions).

`Rdzen` holds the settings, recording, background analysis, CS2/GSI status, updates and the hotkey.
The GUI inherits from it and overrides the `ui_*` methods (they do nothing by default) and `po`,
`komunikat` and `pytaj`. Threads (mouse, GSI, analysis, updates) only put data into `self.kolejka`;
every 0.5 s the GUI calls `tik()` from the main thread and receives the results through the `ui_*` methods.
`widok_*` return ready texts and colours (keys from KOLOR), so every GUI shows the same thing.
"""
import os
import queue
import sys
import threading
import time
from datetime import datetime

import aktualizacja
import analiza
import dostep
import dziennik
import gsi
import konfiguracja as kfg
import mapy
import raport
import rozdzielczosc as rozdz
import sesje
import skrot
from jezyk import t
if sys.platform == "win32":
    from mysz_windows import NagrywaczMyszy
else:  # Linux: /dev/input (evdev) instead of Raw Input
    from mysz_linux import NagrywaczMyszy

MIN_MINUT = 3  # shorter recordings make no sense
CEL_FLICKOW = 150  # the "flicks: 65/150" counter during recording
CO_ILE_FLICKI_S = 10
DISCORD = "https://discord.gg/g56qwVZAsh"
CO_ILE_SPRAWDZAC_CS2_S = 20  # how often to look for a sensitivity change in the CS2 files
CO_ILE_AUTOZAPIS_S = 30  # a copy of the recording in progress on disk (recovery after a crash)
MIN_MINUT_STATYSTYKI = 30  # the "sesja_ukonczona" event is sent from this many minutes


def zapisz_blad(tekst):
    """Appends an error to %APPDATA%\\SensFit\\blad.txt (the .exe version has no console)."""
    folder = kfg.FOLDER
    plik = os.path.join(folder, "blad.txt")
    try:
        os.makedirs(folder, exist_ok=True)
        with open(plik, "a", encoding="utf-8") as f:
            f.write(f"--- {datetime.now():%Y-%m-%d %H:%M:%S} ---\n{tekst}\n")
    except OSError:
        pass
    return plik


def BLAD_MYSZY(przyczyna=None):
    """Text for the player. przyczyna (Linux, mysz_linux): brak_praw / brak_myszy / other."""
    if przyczyna == "brak_myszy":
        return t("Nie znaleziono myszy. Podłącz mysz (albo odbiornik myszy bezprzewodowej) i uruchom SensFit ponownie.",
                 "No mouse found. Connect the mouse (or the wireless receiver) and start SensFit again.")
    if przyczyna == "brak_praw":
        return t("Brak dostępu do myszy. W terminalu wpisz: sudo usermod -aG input $USER, potem wyloguj się i zaloguj "
                 "ponownie, a następnie uruchom SensFit.",
                 "No access to the mouse. In a terminal run: sudo usermod -aG input $USER, then log out and back in "
                 "and start SensFit again.")
    return t("Odczyt myszy nie działa. Uruchom SensFit ponownie; jeśli to nie pomoże, zapisz dane diagnostyczne "
             "(Kontakt) i wyślij je na Discordzie.",
             "Mouse input does not work. Restart SensFit; if that does not help, save the diagnostic data "
             "(Contact) and send it on Discord.")


def sprawdz_ustawienia_cs2(dpi_tekst, sens_tekst):
    """(dpi, sens) from the form fields, or ValueError with a message for the player."""
    try:
        dpi = int(float(str(dpi_tekst).replace(",", ".")))
        sens = round(float(str(sens_tekst).replace(",", ".")), 4)
        if 50 <= dpi <= 50000 and 0.01 <= sens <= 20:
            return dpi, sens
    except ValueError:
        pass
    raise ValueError(t("DPI musi być liczbą 50-50000, a czułość liczbą 0.01-20 (np. 1.25).",
                       "DPI must be a number 50-50000 and sensitivity a number 0.01-20 (e.g. 1.25)."))


class Rdzen:
    def __init__(self, uzytkownik=None):
        self.uzytkownik = uzytkownik or {}
        self.ust = kfg.wczytaj_ustawienia()
        sens_cs2 = kfg.odczytaj_sens_z_cs2()
        if sens_cs2:
            self.ust["sens"] = sens_cs2
        self.wczytaj_obraz()
        try:
            dziennik.zanotuj(self.ust["sens"], self.ust["dpi"], "cs2")
        except OSError:  # the log is an extra and must not block the start
            pass

        # GSI server: receives from CS2 whether you are playing
        self.stan = gsi.StanGry()
        try:
            gsi.uruchom_serwer(self.stan)
            self.blad_gsi = None
        except OSError:
            self.blad_gsi = t(f"Port {gsi.PORT} zajmuje inny program (np. nakładka albo narzędzie do statystyk, które "
                              "też korzysta z GSI CS2). Zamknij go i uruchom SensFit ponownie - bez tego portu "
                              "SensFit nie wie, kiedy grasz.",
                              f"Port {gsi.PORT} is used by another program (e.g. an overlay or a stats tool that also "
                              "uses CS2 GSI). Close it and restart SensFit - without this port SensFit cannot tell "
                              "when you are playing.")

        # Mouse reading runs all the time, but movement is stored only when czy_nagrywac() == True
        self.nagrywanie = False
        self.analizuje = False
        self.komunikat_nagrania = ""
        self.bez_gsi = False
        self.czas_gry_s = 0.0
        self.sens_nagrania = self.ust["sens"]
        self.liczba_flickow, self._flicki_od, self._flicki_t = 0, 0, 0.0
        self.ostatnie_flicki = time.monotonic()
        self.cs2_dziala = None
        self.ostatni_tik = time.monotonic()
        self.ostatnie_sprawdzenie_cs2 = time.monotonic()
        self.ostatni_autozapis = time.monotonic()
        self.nagrywacz = NagrywaczMyszy(self.czy_nagrywac)
        self.mysz_ok = self.nagrywacz.start()
        if not self.mysz_ok:
            zapisz_blad(f"Odczyt myszy: {self.nagrywacz.blad}")

        self.kolejka = queue.Queue()  # results from threads (analysis, log, update, hotkey)
        # Start/stop hotkey, it also works in game (no key in the settings means the default F10)
        self.ust.setdefault("skrot", dict(skrot.DOMYSLNY))
        self.skrot = skrot.Skrot(lambda: self.kolejka.put(("skrot",)))
        self.skrot.ustaw((self.ust["skrot"] or {}).get("vk"))
        self.wybieram_skrot = False
        self.ostatni = None           # (result, info, sens, dpi) for export and for rebuilding the window
        self.porady_klucze = []       # [(key, title, what, how)] from the last result
        self.akt_stan, self.akt_info, self.akt_recznie = "sprawdzam", None, False
        self.komenda = None

    # ------------------------------------------------------------------ overridden in the GUI
    def po(self, ms, funkcja):
        """Calls the function in the main GUI thread after `ms` ms."""
        raise NotImplementedError

    def komunikat(self, tekst, rodzaj="info", przyciski=None, rodzic=None):
        raise NotImplementedError

    def pytaj(self, tekst, rodzic=None, anuluj=False):
        """Tak = True, Nie = False, Anuluj/Esc = None."""
        raise NotImplementedError

    def ui_nagrywanie(self):
        """The recording state changed (start, analysis, end)."""

    def ui_analiza(self):
        """A background analysis started (self.analizuje == True)."""

    def ui_wynik(self, przelacz):
        """A new result in self.ostatni, or an analysis error in self.blad_analizy."""

    def ui_dziennik(self, lista):
        pass

    def ui_aktualizacje(self):
        """self.akt_stan changed."""

    def ui_otworz_aktualizacje(self):
        pass

    def ui_najnowsza(self):
        """Manual check: you have the latest version."""

    def ui_sens(self):
        """The sensitivity or resolution changed (header, form fields)."""

    def ui_statusy(self):
        """Co 0,5 s: statusy, liczniki, folder GSI."""

    def ui_pokaz_ustawienia_cs2(self):
        pass

    def ui_folder(self):
        """Every CO_ILE_SPRAWDZAC_CS2_S s when not recording: game folder and GSI file in the CS2 settings."""

    def ui_skrot(self):
        """The hotkey was pressed (by default: start/stop)."""
        self.start_stop()

    # ------------------------------------------------------------------ display (resolution)
    def wczytaj_obraz(self):
        """The monitor always comes from Windows, the game resolution from the CS2 files or from the settings."""
        self.ust.setdefault("skalowanie", "rozciagniete")
        mon = rozdz.rozdzielczosc_monitora()
        if mon:
            self.ust["monitor"] = f"{mon[0]}x{mon[1]}"
        elif not rozdz.parsuj(self.ust.get("monitor")):
            self.ust["monitor"] = "1920x1080"
        gra = rozdz.odczytaj_z_cs2(kfg.folder_steam())
        if gra:
            self.ust["rozdzielczosc"] = f"{gra[0]}x{gra[1]}"
        elif not rozdz.parsuj(self.ust.get("rozdzielczosc")):
            self.ust["rozdzielczosc"] = self.ust["monitor"]
        if self.ust.get("proporcje") not in rozdz.PROPORCJE or gra:
            g = rozdz.parsuj(self.ust["rozdzielczosc"])
            nazwa = rozdz.proporcje_nazwa(*g) if g else "16:9"
            self.ust["proporcje"] = nazwa if nazwa in rozdz.PROPORCJE else self.ust.get("proporcje") or "16:9"

    def obraz(self):
        """(game resolution, monitor resolution, scaling)"""
        return (rozdz.parsuj(self.ust.get("rozdzielczosc")), rozdz.parsuj(self.ust.get("monitor")),
                self.ust.get("skalowanie", "rozciagniete"))

    def klucz_obrazu(self):
        return rozdz.klucz_sesji(*self.obraz())

    def ocena_obrazu(self, sens=None):
        return rozdz.ocen(sens or self.ust["sens"], self.ust["dpi"], *self.obraz())

    def proporcje_monitora(self):
        mon = rozdz.parsuj(self.ust.get("monitor"))
        return rozdz.proporcje_nazwa(*mon) if mon else "16:9"

    # ------------------------------------------------------------------ logic
    def czy_nagrywac(self):
        """Called from the mouse thread, it only reads simple fields."""
        return self.nagrywanie and (self.bez_gsi or self.stan.czy_nagrywac())

    def cs2_polaczone(self):
        return time.monotonic() - self.stan.ostatnia_wiadomosc < 30

    def zapisz_cicho(self):
        try:
            kfg.zapisz_ustawienia(self.ust)
        except OSError:
            pass

    def zmien_sens(self, sens, zrodlo):
        """A new sensitivity (detected in CS2): save, log entry and a new analysis."""
        self.ust["sens"] = sens
        self.zapisz_cicho()
        dziennik.zanotuj(sens, self.ust["dpi"], zrodlo)
        self.ui_sens()
        self.uruchom_analize()

    def zapisz_ustawienia_cs2(self, dpi_tekst, sens_tekst, gra, proporcje, skalowanie):
        """The CS2 settings form. Returns (ok, message); gra = (width, height) or None."""
        try:
            dpi, sens = sprawdz_ustawienia_cs2(dpi_tekst, sens_tekst)
        except ValueError as e:
            return False, str(e)
        if not gra:
            return False, t("Rozdzielczość wpisz jako szerokość x wysokość, np. 1600x900.",
                            "Enter the resolution as width x height, e.g. 1600x900.")
        self.ust["dpi"], self.ust["sens"] = dpi, sens
        self.ust["rozdzielczosc"] = f"{gra[0]}x{gra[1]}"
        self.ust["proporcje"] = proporcje
        self.ust["skalowanie"] = skalowanie
        try:
            kfg.zapisz_ustawienia(self.ust)
        except OSError as e:
            return False, t("Nie udało się zapisać: ", "Could not save: ") + str(e)
        dziennik.zanotuj(sens, dpi, "ustawienia")
        self.ui_sens()
        self.uruchom_analize()
        return True, t("Zapisano.", "Saved.")

    def zdarzenie(self, typ):
        """Anonymous statistics (a daily total on the server)."""
        dostep.wyslij_zdarzenie(typ)

    def mozna_startowac(self):
        return not self.nagrywanie and not getattr(self, "_konczy", False)

    def start_stop(self, bez_gsi=None):
        """Start or end of recording. bez_gsi: the "record without CS2" box from the window (None means no change)."""
        if self.nagrywanie:
            self.nagrywanie = False
            self.nagrywacz.wlaczony = False
            self._konczy = True
            self.ui_nagrywanie()
            self.po(150, self.zakoncz_nagrywanie)  # a moment for the mouse thread to finish
            return
        if getattr(self, "_konczy", False):
            return
        if not self.ust["dpi"] or not self.ust["sens"]:
            self.komunikat(t("Najpierw uzupełnij DPI i czułość w zakładce Ustawienia.",
                             "First fill in DPI and sensitivity in the Settings tab."), "uwaga")
            self.ui_pokaz_ustawienia_cs2()
            return
        if not self.mysz_ok:
            self.komunikat(BLAD_MYSZY(getattr(self.nagrywacz, "przyczyna", None)), "blad")
            return
        sens_cs2 = kfg.odczytaj_sens_z_cs2()  # the player may have changed the sensitivity since the program started
        if sens_cs2 and sens_cs2 != self.ust["sens"]:
            self.zmien_sens(sens_cs2, "cs2")
        gra = rozdz.odczytaj_z_cs2(kfg.folder_steam())  # ...and the resolution
        if gra and f"{gra[0]}x{gra[1]}" != self.ust.get("rozdzielczosc"):
            self.ust["rozdzielczosc"] = f"{gra[0]}x{gra[1]}"
            nazwa = rozdz.proporcje_nazwa(*gra)
            if nazwa in rozdz.PROPORCJE:
                self.ust["proporcje"] = nazwa
            self.ui_sens()

        if bez_gsi is not None:
            self.bez_gsi = bez_gsi
        self.nagrywacz.reset()
        self.stan.zabojstwa = []  # count kills from this session only
        self.czas_gry_s = 0.0
        self.liczba_flickow, self._flicki_od, self._flicki_t = 0, 0, 0.0
        self.sens_nagrania = self.ust["sens"]
        self.ostatni_autozapis = time.monotonic()
        self.komunikat_nagrania = ""
        self.nagrywacz.wlaczony = True
        self.nagrywanie = True
        self.ui_nagrywanie()

    def pozwol_zamknac(self, rodzic=None):
        """Before the program closes: if recording, ask whether to save. False means the user cancelled."""
        if not self.nagrywanie:
            return True
        odp = self.pytaj(t("Trwa nagrywanie. Zapisać sesję przed zamknięciem programu?",
                           "Recording is in progress. Save the session before closing the app?"), rodzic, anuluj=True)
        if odp is None:
            return False
        self.nagrywanie = False
        self.nagrywacz.wlaczony = False
        if odp:
            self.zakoncz_nagrywanie(analizuj=False)
        else:
            sesje.usun_w_toku()
        return True

    def dane_nagrania(self, kubelki=None, klikniecia=None, puszczenia=None):
        """Session dict from the current recording (without arguments: closes the current bucket and takes everything)."""
        if kubelki is None:
            kubelki, klikniecia, puszczenia = self.nagrywacz.pobierz()
        return sesje.dane(self.sens_nagrania, self.ust["dpi"], self.czas_gry_s / 60, kubelki, klikniecia,
                          self.klucz_obrazu(), puszczenia, list(self.stan.zabojstwa), kfg.cs2["m_yaw"],
                          kfg.cs2["m_pitch"])

    def zapisz_nagranie(self, d):
        """Saves the session from the dict. False means it was too short (nothing saved)."""
        if (d.get("minuty") or 0) < MIN_MINUT or not d.get("kubelki"):
            return False
        sesje.zapisz_dane(d)
        if d["minuty"] >= MIN_MINUT_STATYSTYKI:
            self.zdarzenie("sesja_ukonczona")
        return True

    def zakoncz_nagrywanie(self, analizuj=True):
        d = self.dane_nagrania()
        sesje.usun_w_toku()
        self._konczy = False
        self.ui_nagrywanie()
        # a sensitivity change right before the end (during recording it splits the session every 20 s), save with the old sensitivity
        sens_teraz = kfg.odczytaj_sens_z_cs2()
        if not self.zapisz_nagranie(d):
            self.komunikat(t(f"Nagrano tylko {d['minuty']:.1f} min gry. Sesja nie została zapisana - "
                             f"potrzeba co najmniej {MIN_MINUT} min (zalecane 20-30).",
                             f"Only {d['minuty']:.1f} min of play was recorded. The session was not "
                             f"saved - at least {MIN_MINUT} min is needed (20-30 recommended)."))
        elif analizuj:
            self.uruchom_analize(przelacz=True)
        if sens_teraz and sens_teraz != self.ust["sens"]:
            self.zmien_sens(sens_teraz, "cs2")

    def podziel_nagranie(self, nowa):
        """A sensitivity change during recording ends the session on the old sensitivity and starts a new one.

        shortcut: up to CO_ILE_SPRAWDZAC_CS2_S s of movement on the new sensitivity still goes to the old session
        (CS2 does not report when it changed); if this clearly affects results, check the CS2 file more often.
        """
        stara, d = self.sens_nagrania, self.dane_nagrania()
        zapisano = self.zapisz_nagranie(d)
        self.nagrywacz.reset()
        self.stan.zabojstwa = []
        self.czas_gry_s = 0.0
        self.liczba_flickow, self._flicki_od, self._flicki_t = 0, 0, 0.0
        self.sens_nagrania = nowa
        sesje.usun_w_toku()
        self.komunikat_nagrania = t(
            f"Czułość {stara:g} → {nowa:g}: poprzednia część " + (f"zapisana ({d['minuty']:.0f} min)" if zapisano
                                                                 else "za krótka, nie zapisana")
            + ". Nagrywanie trwa dalej na nowej czułości.",
            f"Sensitivity {stara:g} → {nowa:g}: the previous part was " + (f"saved ({d['minuty']:.0f} min)"
                                                                         if zapisano else "too short, not saved")
            + ". Recording continues on the new sensitivity.")
        self.zmien_sens(nowa, "cs2")

    def autozapis(self):
        """A copy of the recording on disk every CO_ILE_AUTOZAPIS_S, written in a thread so the window does not freeze."""
        d = self.dane_nagrania(*self.nagrywacz.kopia(0))  # closed buckets only, no effect on the recording

        def praca():
            try:
                sesje.zapisz_w_toku(d)
            except OSError:
                pass
        threading.Thread(target=praca, daemon=True).start()

    def odzyskaj_nagranie(self):
        """After a crash or a close during recording: asks whether to save what was left on disk."""
        d = sesje.w_toku()
        if not d:
            return
        if (d.get("minuty") or 0) >= MIN_MINUT and d.get("kubelki") and self.pytaj(t(
                f"Poprzednie nagranie ({d['minuty']:.0f} min, czułość {d.get('sens')}) nie zostało zakończone - "
                "program został zamknięty albo uległ awarii. Zapisać je jako sesję?",
                f"The previous recording ({d['minuty']:.0f} min, sensitivity {d.get('sens')}) was not finished - "
                "the app was closed or crashed. Save it as a session?")):
            self.zapisz_nagranie(d)
            self.uruchom_analize()
        sesje.usun_w_toku()

    def po_starcie(self):
        """0.9.7: odzyskanie przerwanego nagrania."""
        self.odzyskaj_nagranie()

    def licz_flicki_na_zywo(self):
        """Adds the flicks from the new part of the recording, up to the last pause in movement longer than 0.5 s.

        After such a pause the movement and the shot window are closed, so the part counts the same as in the analysis.
        shortcut: with movement that has no 0.5 s pause the counter waits; the final result counts the whole session anyway.
        """
        kubelki, klikniecia, puszczenia = self.nagrywacz.kopia(self._flicki_od)
        if len(kubelki) < 2:
            return
        koniec = next((i for i in range(len(kubelki) - 1, 0, -1)
                       if kubelki[i][0] - kubelki[i - 1][0] > 0.5 and kubelki[-1][0] - kubelki[i][0] > 0.5), None)
        if not koniec:
            return
        t1 = kubelki[koniec][0]
        klik = [k for k in klikniecia if self._flicki_t <= k < t1]
        if klik:
            try:
                flicki = analiza.znajdz_flicki(kubelki[:koniec], klik, self.sens_nagrania,
                                               [p for p in puszczenia if p >= self._flicki_t], None,
                                               self.ust["dpi"], kfg.cs2["m_yaw"], kfg.cs2["m_pitch"])[0]
                self.liczba_flickow += len(flicki)
            except Exception:  # the counter is only a preview, an error must not stop the recording
                pass
        self._flicki_od += koniec
        self._flicki_t = t1

    def zeruj_liczniki(self):
        """Clears the counters from the previous recording (only when not recording)."""
        if self.nagrywanie:
            return
        self.czas_gry_s = 0.0
        self.liczba_flickow, self._flicki_od, self._flicki_t = 0, 0, 0.0
        self.nagrywacz.reset()
        self.stan.zabojstwa = []
        self.ui_statusy()

    def uruchom_analize(self, przelacz=False):
        """Session analysis in a thread; the result goes to the queue and then to ui_wynik in tik()."""
        sens, dpi = self.ust["sens"], self.ust["dpi"]
        if not sens or not dpi:
            return
        self.analizuje = True
        self.ui_analiza()
        obraz, ocena = self.klucz_obrazu(), self.ocena_obrazu()

        def praca():
            try:
                self.kolejka.put(("wynik", sesje.analizuj(sens, dpi, obraz, ocena, kfg.m_yaw()), sens, dpi, przelacz))
            except Exception as e:  # a damaged file and so on: show it instead of failing silently
                self.kolejka.put(("blad", str(e)))
        threading.Thread(target=praca, daemon=True).start()

    def odswiez_dziennik(self):
        def praca():
            try:
                self.kolejka.put(("dziennik", dziennik.statystyki()))
            except Exception:  # the log must not block the window
                self.kolejka.put(("dziennik", []))
        threading.Thread(target=praca, daemon=True).start()

    def usun_sesje(self):
        sens, dpi = self.ust["sens"], self.ust["dpi"]
        if self.pytaj(t(f"Usunąć wszystkie sesje nagrane na eDPI {kfg.edpi(sens, dpi):.0f} "
                        f"(sens {sens}, {dpi} DPI) i {self.klucz_obrazu()}?",
                        f"Delete all sessions recorded at eDPI {kfg.edpi(sens, dpi):.0f} "
                        f"(sens {sens}, {dpi} DPI) and {self.klucz_obrazu()}?")):
            sesje.usun(sens, dpi, self.klucz_obrazu(), kfg.m_yaw())
            self.ostatni = None
            self.uruchom_analize()

    def tik(self):
        """Every 0.5 s from the main GUI thread: play time, results from threads, autosave, sensitivity change, status."""
        teraz = time.monotonic()
        if self.czy_nagrywac():
            self.czas_gry_s += teraz - self.ostatni_tik
        self.ostatni_tik = teraz

        while not self.kolejka.empty():
            wiadomosc = self.kolejka.get()
            rodzaj = wiadomosc[0]
            if rodzaj == "wynik":
                (wynik, info), sens, dpi, przelacz = wiadomosc[1:]
                self.analizuje, self.blad_analizy = False, None
                self.ostatni = (wynik, info, sens, dpi)
                self.ui_wynik(przelacz)
            elif rodzaj == "blad":
                self.analizuje, self.blad_analizy = False, wiadomosc[1]
                self.ui_wynik(False)
            elif rodzaj == "dziennik":
                self.ui_dziennik(wiadomosc[1])
            elif rodzaj == "aktualizacja":
                self.po_sprawdzeniu(wiadomosc[1], wiadomosc[2])
            elif rodzaj == "skrot" and not self.wybieram_skrot:
                self.ui_skrot()

        if self.nagrywanie and teraz - self.ostatnie_flicki > CO_ILE_FLICKI_S:
            self.ostatnie_flicki = teraz
            self.licz_flicki_na_zywo()
        if self.nagrywanie and teraz - self.ostatni_autozapis > CO_ILE_AUTOZAPIS_S:
            self.ostatni_autozapis = teraz
            self.autozapis()

        # the first GSI packet on this installation (funnel: the installation works), once, local flag
        if not self.ust.get("gsi_pierwszy") and self.stan.ostatnia_wiadomosc > float("-inf"):
            self.ust["gsi_pierwszy"] = True
            self.zapisz_cicho()
            self.zdarzenie("gsi_pierwszy")

        # A sensitivity change in CS2 without restarting the program (for example during the day); during a recording it splits the session
        if teraz - self.ostatnie_sprawdzenie_cs2 > CO_ILE_SPRAWDZAC_CS2_S:
            self.ostatnie_sprawdzenie_cs2 = teraz
            sens_cs2 = kfg.odczytaj_sens_z_cs2()
            if self.nagrywanie:
                if sens_cs2 and sens_cs2 != self.sens_nagrania:
                    self.podziel_nagranie(sens_cs2)
            else:
                if sens_cs2 and sens_cs2 != self.ust["sens"]:
                    self.zmien_sens(sens_cs2, "cs2")
                if not self.cs2_polaczone():  # only when there is no data, then a game restart is suggested
                    threading.Thread(target=lambda: setattr(self, "cs2_dziala", kfg.cs2_uruchomione()),
                                     daemon=True).start()
                self.ui_folder()
        self.ui_statusy()

    # ------------------------------------------------------------------ updates
    def sprawdz_aktualizacje(self, recznie=False):
        self.akt_stan, self.akt_recznie = "sprawdzam", recznie
        self.ui_aktualizacje()

        def praca():
            try:
                self.kolejka.put(("aktualizacja", aktualizacja.sprawdz(), None))
            except Exception as e:  # BladAktualizacji or any other error must not block the program
                self.kolejka.put(("aktualizacja", None, str(e)))
        threading.Thread(target=praca, daemon=True).start()

    def po_sprawdzeniu(self, info, blad):
        recznie = self.akt_recznie
        self.akt_recznie = False
        if blad:
            self.akt_stan, self.akt_info = "blad", None
            if recznie:
                self.komunikat(t("Nie udało się sprawdzić aktualizacji.\n\n", "Could not check for updates.\n\n")
                               + blad, "uwaga")
        elif info:
            self.akt_stan, self.akt_info = "dostepna", info
            if recznie:
                self.ui_otworz_aktualizacje()
        else:
            self.akt_stan, self.akt_info = "aktualna", None
            if recznie:
                self.ui_najnowsza()
        self.ui_aktualizacje()

    def klik_aktualizuj(self):
        if self.akt_stan == "dostepna":
            self.ui_otworz_aktualizacje()
        elif self.akt_stan != "sprawdzam":
            self.sprawdz_aktualizacje(recznie=True)

    # ------------------------------------------------------------------ hotkey
    def ustaw_skrot(self, nazwa=None, vk=None):
        """A new hotkey; without arguments it is turned off."""
        self.ust["skrot"] = {"nazwa": nazwa, "vk": vk} if vk else None
        self.zapisz_cicho()
        self.skrot.ustaw(vk)

    def opis_skrotu(self):
        ust = self.ust.get("skrot")
        if not ust:
            return t("Skrót klawiszowy wyłączony (Ustawienia → Ustawienia aplikacji)",
                     "Keyboard shortcut off (Settings → App settings)")
        if self.skrot.blad:  # without the system text, the detail goes to blad.txt
            if self.skrot.blad != getattr(self, "_zapisany_blad_skrotu", None):
                self._zapisany_blad_skrotu = self.skrot.blad
                zapisz_blad(f"Skrót {ust['nazwa']}: {self.skrot.blad}")
            return t(f"Skrót {ust['nazwa']} nie działa - prawdopodobnie używa go inny program. Wybierz inny klawisz.",
                     f"Shortcut {ust['nazwa']} does not work - another program probably uses it. Choose another key.")
        return t(f"Skrót {ust['nazwa']} rozpoczyna i kończy nagrywanie, także w trakcie gry (z sygnałem dźwiękowym).",
                 f"The {ust['nazwa']} shortcut starts and stops recording, also during a game (with a beep).")

    def stan_skrotu(self):
        """(badge text, colour) for the hotkey."""
        ust = self.ust.get("skrot")
        return ((t("Nie działa", "Not working"), "zle") if ust and self.skrot.blad else
                (t("Aktywny", "Active"), "ok") if ust else (t("Wyłączony", "Off"), "szary"))

    # ------------------------------------------------------------------ views (texts for every GUI)
    def naglowek(self):
        sens, dpi = self.ust["sens"], self.ust["dpi"]
        if sens and dpi:
            return (f"sens {sens} · {dpi} DPI · eDPI {kfg.edpi(sens, dpi):.0f} · "
                    f"{kfg.cm_na_360(sens, dpi):.1f} cm/360°")
        return t("uzupełnij ustawienia", "fill in your settings")

    def widok_statusow(self):
        """Status of the pre-start checks, menu and recording. ok: True/False/None (waiting)."""
        s = {}
        if self.mysz_ok:
            s["mysz"] = (True, t("AKTYWNY", "ACTIVE"), t(
                "Raw Input działa. Gdyby przestał: uruchom SensFit ponownie albo jako administrator.",
                "Raw Input works. If it stops: restart SensFit or run it as administrator.") if sys.platform == "win32" else t(
                "Odczyt myszy działa. Gdyby przestał (np. po odłączeniu myszy): uruchom SensFit ponownie.",
                "Mouse input works. If it stops (e.g. after unplugging the mouse): restart SensFit."))
        else:
            s["mysz"] = (False, t("NIE DZIAŁA", "NOT WORKING"), BLAD_MYSZY(getattr(self.nagrywacz, "przyczyna", None)))

        # "works" only after the first packet from the game, the file alone may be in the wrong folder
        if self.stan.ostatnia_wiadomosc > float("-inf"):
            s["gsi"] = (True, t("DZIAŁA", "WORKING"), t("CS2 przysłał dane przez plik GSI.",
                                                        "CS2 sent data through the GSI file."))
        elif kfg.gsi_zainstalowane(self.ust["folder_cfg"]):
            s["gsi"] = (None, t("ZAINSTALOWANY", "INSTALLED"), t(
                "Czekam na pierwsze dane z CS2 - po instalacji uruchom grę ponownie. Plik: ",
                "Waiting for the first data from CS2 - restart the game after installing. File: ")
                + kfg.plik_gsi(self.ust["folder_cfg"]))
        else:
            s["gsi"] = (False, t("BRAK PLIKU", "NO FILE"), t(
                "Przejdź do Ustawienia → Ustawienia CS2 i kliknij „Zainstaluj plik GSI”, a potem uruchom CS2 ponownie.",
                "Go to Settings → CS2 settings and click “Install GSI file”, then restart CS2."))

        if self.blad_gsi:
            s["cs2"] = (False, t("BŁĄD PORTU", "PORT ERROR"), self.blad_gsi)
        elif self.cs2_polaczone():
            s["cs2"] = (True, t("POŁĄCZONO", "CONNECTED"), t("CS2 wysyła dane. ", "CS2 is sending data. ") + kfg.opis_cs2())
        elif self.cs2_dziala and kfg.gsi_zainstalowane(self.ust["folder_cfg"]):
            s["cs2"] = (False, t("BRAK DANYCH", "NO DATA"), t(
                "CS2 działa, ale nie wysyła danych - uruchom grę ponownie (plik GSI wczytuje się tylko przy starcie). "
                "Jeśli to nie pomoże, sprawdź ścieżkę pliku GSI w Ustawieniach.",
                "CS2 is running but sends no data - restart the game (the GSI file is only loaded at start). "
                "If that does not help, check the GSI file path in Settings."))
        else:
            s["cs2"] = (None, t("BRAK SYGNAŁU", "NO SIGNAL"), t(
                "Uruchom CS2 i wejdź na mapę albo do meczu (po instalacji pliku GSI: restart gry).",
                "Start CS2 and load a map or match (after installing the GSI file: restart the game)."))
        ile = sum(s[k][0] is True for k in ("mysz", "gsi", "cs2"))
        s["suma"] = ((t("✓ Wszystko działa (3/3)", "✓ All good (3/3)") if ile == 3 else
                      t(f"Gotowe {ile}/3", f"Ready {ile}/3")), "ok" if ile == 3 else "uwaga")

        if self.blad_gsi:
            s["menu"] = ("zle", t("CS2: błąd portu", "CS2: port error"))
        elif self.cs2_polaczone():
            s["menu"] = ("ok", t("CS2 wysyła dane", "CS2 is sending data"))
        else:
            s["menu"] = ("uwaga", t("CS2: brak sygnału", "CS2: no signal"))

        nagrywa = self.nagrywanie and self.czy_nagrywac()
        stan = (t("NAGRYWANIE", "RECORDING") if nagrywa else t("PAUZA", "PAUSED") if self.nagrywanie
                else t("BEZCZYNNY", "IDLE"))
        s["chip"] = (f"●  {t('STAN', 'STATE')}: {stan}", "ok" if nagrywa else "uwaga" if self.nagrywanie else "szary")
        if nagrywa:
            s["stan"] = (t("● NAGRYWAM", "● RECORDING"), "ok",
                         (t("ruch myszy jest zapisywany", "mouse movement is being recorded") if self.bez_gsi
                          else self.stan.powod) + ("\n" + self.komunikat_nagrania if self.komunikat_nagrania else ""))
        elif self.nagrywanie:
            s["stan"] = (t("❚❚ PAUZA", "❚❚ PAUSED"), "uwaga", self.stan.powod)
        else:
            s["stan"] = (t("Gotowy do nagrywania", "Ready to record"), "mocny",
                         t("Uruchom nagrywanie przed rozpoczęciem rundy lub treningu.",
                           "Start recording before the round or training begins."))
        minuty, sekundy = divmod(int(self.czas_gry_s), 60)
        s["czas"] = f"{minuty:02d}:{sekundy:02d}"
        s["strzaly"] = str(len(self.nagrywacz.klikniecia))
        s["zabojstwa"] = str(len(self.stan.zabojstwa))
        s["flicki"] = (f"{self.liczba_flickow} / {CEL_FLICKOW}", "ok" if self.liczba_flickow >= CEL_FLICKOW else "tekst")
        s["przycisk"] = (t("Analizuję…", "Analysing…") if getattr(self, "_konczy", False) else
                         t("Zakończ i analizuj", "Stop and analyse") if self.nagrywanie else
                         t("Rozpocznij nagrywanie", "Start recording"))
        return s

    def widok_folderu(self):
        """Game folder and GSI file in the CS2 settings."""
        folder = self.ust["folder_cfg"]
        plik = kfg.plik_gsi(folder)
        jest = kfg.gsi_zainstalowane(folder)
        if self.stan.ostatnia_wiadomosc > float("-inf"):
            znak = (t("● Plik GSI zainstalowany i aktywny", "● GSI file installed and active"), "ok")
        elif jest:
            znak = (t("● Plik zapisany, czekam na dane z CS2", "● File saved, waiting for CS2 data"), "uwaga")
        else:
            znak = (t("● Brak pliku GSI", "● No GSI file"), "zle")
        return {
            "folder": folder or t("Nie znaleziono folderu CS2 - wskaż go ręcznie.",
                                  "CS2 folder not found - choose it manually."),
            "plik": (t("Plik: ", "File: ") + plik + "  " + (t("(jest)", "(present)") if jest else t("(brak)", "(missing)")))
            if plik else "",
            "cs2": kfg.opis_cs2(),
            "przycisk": t("↻ Zainstaluj ponownie plik GSI", "↻ Reinstall GSI file") if jest
            else t("Zainstaluj plik GSI", "Install GSI file"),
            "znacznik": znak,
        }

    def wybierz_folder_cs2(self, wybrany):
        """Folder wskazany przez gracza -> (ok, komunikat). Przy sukcesie instaluje plik GSI."""
        cfg = kfg.popraw_folder_cs2(wybrany)
        if not cfg:
            return False, t("W tym folderze nie ma CS2. Wskaż folder „Counter-Strike Global "
                            "Offensive” (w Steam: PPM na CS2 → Zarządzaj → Przeglądaj pliki lokalne).",
                            "CS2 is not in this folder. Choose the “Counter-Strike Global Offensive” "
                            "folder (in Steam: right-click CS2 → Manage → Browse local files).")
        self.ust["folder_cfg"] = cfg
        kfg.zapisz_ustawienia(self.ust)
        return kfg.zainstaluj_gsi(cfg)

    def porady_obrazu(self, ocena, sens):
        """Resolution tips with keys, like the report tips."""
        wynik = []
        for tytul, co, jak in rozdz.porady(ocena, sens):
            klucz = "piksele" if ocena and ocena["stosunek"] > 1 and not wynik else "rozciagniete"
            wynik.append((klucz, tytul, co, jak))
        return wynik

    def widok_wyniku(self):
        """Everything the Results tab shows for self.ostatni. Also sets porady_klucze and komenda.

        Keys: tytul (text, colour), znacznik (text, colour) | None, liczby (old, new, change) | None,
        pod, pewnosc {kod, poziom, kolor, powody} | None, ocena (0-100) | None, ocena_pod, wykres [(sens, score,
        current)], porady [(no, title, what, how, map|None)], porady_pusto, szczegoly [(text, style)], eksport.
        """
        w, info, sens, dpi = self.ostatni or (None, {}, self.ust["sens"], self.ust["dpi"])
        ocena = self.ocena_obrazu(sens) if sens and dpi else None
        v = {"znacznik": None, "liczby": None, "pewnosc": None, "ocena": None, "ocena_pod": "", "wykres": [],
             "porady": [], "porady_pusto": None, "szczegoly": [], "eksport": False}
        self.komenda = None
        szcz = v["szczegoly"]

        def obraz():
            if ocena:
                szcz.append((t("Obraz i rozdzielczość", "Picture and resolution"), "h"))
                szcz.append((t("cm/360 nie zależy od rozdzielczości, ale zmienia się pole widzenia i to, "
                               "jak szybko obraz przesuwa się na monitorze",
                               "cm/360 does not depend on resolution, but the field of view changes, and so does "
                               "how fast the picture moves on the monitor"), "szary"))
                szcz.extend((linia, "mono") for linia in rozdz.opis(ocena))

        def porady(lista, pusto=None):
            self.porady_klucze = lista
            mapy_porad = {klucz: mapa["nazwa"] for mapa in mapy.lista() for klucz in mapa["klucze"]}
            v["porady"] = [(i + 1, tytul, co, jak, mapy_porad.get(klucz)) for i, (klucz, tytul, co, jak) in enumerate(lista)]
            v["porady_pusto"] = pusto

        if w is None:
            v["tytul"] = (t("Brak wyników - nagraj pierwszą sesję.", "No results yet - record your first session."), "tekst")
            v["pod"] = t(f"Sesje są liczone osobno dla każdego eDPI i rozdzielczości (teraz: sens {sens}, {dpi} DPI, "
                         f"{self.klucz_obrazu() or 'rozdzielczość nieznana'}).",
                         f"Sessions are counted separately for each eDPI and resolution (now: sens {sens}, {dpi} DPI, "
                         f"{self.klucz_obrazu() or 'unknown resolution'}).")
            porady(self.porady_obrazu(ocena, sens) if ocena else [],
                   t("Porady pojawią się po pierwszej analizie.", "Tips will appear after the first analysis."))
            obraz()
            if not ocena:
                szcz.append((t("Tu pojawią się szczegóły analizy.", "Analysis details will appear here."), "szary"))
            return v

        pod = (dziennik.liczba_sesji_tekst(info["sesje"]) + t(f" · ok. {info['minuty']:.0f} min gry · "
                                                              f"{w['liczba']} flicków zakończonych strzałem",
                                                              f" · about {info['minuty']:.0f} min played · "
                                                              f"{w['liczba']} flicks ending in a shot"))
        if "r_mediana" not in w:
            v["tytul"] = (t("Za mało danych do oceny", "Not enough data yet"), "uwaga")
            v["pod"] = pod + t(". Zagraj dłużej - potrzeba co najmniej kilkudziesięciu flicków.",
                               ". Play longer - at least a few dozen flicks are needed.")
            porady([], t("Porady pojawią się, gdy będzie więcej danych.", "Tips will appear when there is more data."))
            obraz()
            return v

        nowa = w["nowa_sens"]
        if nowa != sens:
            v["tytul"] = (t("Zmień czułość", "Change your sensitivity"), "mocny")
            v["znacznik"] = (t("Zmień", "Change"), "akcent_tekst")
            v["liczby"] = (f"{sens:g}", f"{nowa:g}", f"{w['zmiana']:+.0%}".replace("-", "−"))
            pod += t("\nNowe eDPI ", "\nNew eDPI ") + f"{kfg.edpi(nowa, dpi):.0f} · {kfg.cm_na_360(nowa, dpi):.1f} cm/360°"
            self.komenda = f"sensitivity {nowa}"
            nowa_ocena = self.ocena_obrazu(nowa)  # whether the crosshair will start jumping between pixels at the new sensitivity
            if nowa_ocena and nowa_ocena["stosunek"] > 1 and nowa_ocena["propozycja"]:
                d, s2 = nowa_ocena["propozycja"]
                pod += t(f"\nPrzy sens {nowa} celownik przeskakiwałby piksele w {self.ust['rozdzielczosc']} - "
                         f"lepiej ustaw DPI {d} i sens {s2} (ta sama czułość)",
                         f"\nAt sens {nowa} the crosshair would skip pixels at {self.ust['rozdzielczosc']} - "
                         f"better set DPI {d} and sens {s2} (same sensitivity)")
            pod += "\n" + raport.zrodla().get(w.get("zrodlo"), "")
        elif w.get("bez_zmiany") == "za_malo":
            v["tytul"] = (t("Za mało danych na zalecenie", "Not enough data for a recommendation"), "uwaga")
            v["znacznik"] = (t("Za mało danych", "Not enough data"), "uwaga")
            pod += "\n" + raport.powod_bez_zmiany(w)
        elif w.get("bez_zmiany") in ("krzywa", "niezgodne", "zapadka"):
            v["tytul"] = (t("Zostań przy tej czułości", "Stay on this sensitivity"), "ok")
            v["znacznik"] = (t("Zostań", "Stay"), "ok")
            pod += "\n" + raport.powod_bez_zmiany(w)
        else:
            v["tytul"] = (t("Czułość wygląda dobrze", "Your sensitivity looks fine") + f": {sens:g}", "ok")
            v["znacznik"] = (t("Zostań", "Stay"), "ok")
            pod += t("\nBrak wyraźnego sygnału, żeby ją zmieniać.", "\nNo clear signal to change it.")
        if w.get("pewnosc"):
            opis = raport.opis_pewnosci(w)
            poziom = opis.split(": ", 1)[1].split(" (")[0]
            v["pewnosc"] = {"kod": w["pewnosc"], "poziom": poziom[:1].upper() + poziom[1:],
                            "kolor": {"wysoka": "ok", "srednia": "akcent_tekst", "niska": "uwaga"}[w["pewnosc"]],
                            "powody": opis.split(" (", 1)[1].rstrip(")") if " (" in opis else
                            t(f"{w['liczba']} flicków, wyraźny wynik", f"{w['liczba']} flicks, clear result")}
        if info.get("rozgrzewka"):
            pod += t(f"\nPierwsza sesja po zmianie czułości liczy się w {analiza.WAGA_ROZGRZEWKI:.0%} (przyzwyczajanie się).",
                     f"\nThe first session after a sensitivity change counts {analiza.WAGA_ROZGRZEWKI:.0%} (getting used to it).")
        if w["liczba"] < raport.MIN_FLICKOW and w.get("bez_zmiany") != "za_malo":
            pod += t(f"\nUwaga: tylko {w['liczba']} flicków (zalecane {raport.MIN_FLICKOW}+) - traktuj wynik ostrożnie.",
                     f"\nNote: only {w['liczba']} flicks ({raport.MIN_FLICKOW}+ recommended) - treat the result with care.")
        v["pod"] = pod
        v["eksport"] = True
        v["ocena"] = w["ocena"]
        v["ocena_pod"] = t(f"{w['liczba']} flicków", f"{w['liczba']} flicks")
        v["wykres"] = [(p["sens"], p["ocena"], False) for p in (info.get("porownanie") or [])] + [(sens, w["ocena"], True)]
        porady(raport.porady_z_kluczami(w) + self.porady_obrazu(ocena, sens))

        szcz.append((t("Gdzie kończy się Twój ruch główny", "Where your main movement ends"), "h"))
        szcz.append((t("100% = dokładnie na celu, 95% = idealnie (lekkie niedociągnięcie jest naturalne)",
                       "100% = exactly on target, 95% = ideal (slightly short is natural)"), "szary"))
        szcz.append((t(f"mediana {w['r_mediana']:.0%}   przestrzał {w['przestrzal']:.0%}   "
                       f"w punkt {w['w_punkt']:.0%}   niedociągnięcie {w['niedociagniecie']:.0%}",
                       f"median {w['r_mediana']:.0%}   overshoot {w['przestrzal']:.0%}   "
                       f"on target {w['w_punkt']:.0%}   undershoot {w['niedociagniecie']:.0%}"), "mono"))
        if w.get("grupy"):
            szcz.append((t("Małe, średnie i duże flicki osobno", "Small, medium and large flicks separately"), "h"))
        szcz.extend((raport.linia_grupy(klucz, g), "mono") for klucz, g in w.get("grupy", {}).items())
        szcz.append((t(f"Ocena celowania: {w['ocena']}/100", f"Aim score: {w['ocena']}/100"), "h"))
        szcz.append((t("służy do porównywania czułości ze sobą - liczy celność, rozrzut, korekty i tempo",
                       "for comparing sensitivities - it counts accuracy, spread, corrections and pace"), "szary"))
        szcz.extend((linia, "mono") for linia in raport.linie_oceny(w, info)[1:])
        porownanie = raport.linie_porownania(info, sens, w["ocena"], w.get("ocena_pm", 0))
        if porownanie:
            szcz.append((t("Na innych czułościach (to samo DPI i rozdzielczość)",
                           "At other sensitivities (same DPI and resolution)"), "h"))
            szcz.extend((linia, "mono") for linia in porownanie)
        if w.get("sygnaly"):
            szcz.append((t("Sygnały", "Signals"), "h"))
            szcz.extend(("• " + linia, None) for linia in raport.linie_sygnalow(w, sens))
        szcz.append((t("Twoja czułość na tle badań i zawodowców", "Your sensitivity next to research and pros"), "h"))
        szcz.extend((linia, "szary" if linia.startswith(("To tylko", "Background")) else None)
                    for linia in raport.linie_cm360(sens, dpi))
        obraz()
        return v

    def widok_map(self):
        """[(map, titles of the tips it fits)], recommended ones first."""
        return mapy.dopasuj([(p[0], p[1]) for p in self.porady_klucze])
