"""Shared by the SensFit windows: theme colours, fixed texts and small Windows functions
that do not need any GUI library."""
import os
import platform
import sys
import threading

import jezyk
import konfiguracja as kfg
from jezyk import t
from rdzen import CEL_FLICKOW

# Two themes. Dark: graphite like the in-game HUD, amber as the accent. Light: the same proportions.
# Every key has a different colour (off by 1 where they were meant to be equal), because przemaluj() in tkinter finds the key by colour.
MOTYWY = {
    "ciemny": {
        "tlo": "#14161a", "panel": "#1b1f26", "panel2": "#222630", "linia": "#2a2f38",
        "tekst": "#e8eaed", "mocny": "#ffffff", "szary": "#9aa1ac", "akcent": "#ffb020",
        "akcent_tekst": "#ffb021", "akcent_hover": "#ffc457", "na_akcencie": "#1a1204",
        "ok": "#4ade80", "uwaga": "#fbbf24", "zle": "#f97373", "pasek": "#0e1013",
        "pole": "#0e1014", "hover": "#343a46", "stara": "#7d8590",
    },
    "jasny": {
        "tlo": "#eef1f5", "panel": "#ffffff", "panel2": "#f5f7fa", "linia": "#d6dde6",
        "tekst": "#18212d", "mocny": "#0d141d", "szary": "#556171", "akcent": "#ffb020",
        "akcent_tekst": "#8f5200", "akcent_hover": "#ffc457", "na_akcencie": "#1a1204",
        "ok": "#17803d", "uwaga": "#9a6400", "zle": "#c23b32", "pasek": "#e7ebf0",
        "pole": "#fffffe", "hover": "#dfe5ec", "stara": "#7a8594",
    },
}


def przygotuj_jezyk():
    """On the first start the language comes from the system (Polish gives PL, anything else EN), later from the settings. Returns the theme name."""
    ust = kfg.wczytaj_ustawienia()
    if ust.get("jezyk") not in jezyk.JEZYKI:
        ust["jezyk"] = jezyk.jezyk_systemu()
        try:
            kfg.zapisz_ustawienia(ust)
        except OSError:
            pass
    jezyk.ustaw(ust["jezyk"])
    return ust.get("motyw") if ust.get("motyw") in MOTYWY else "ciemny"


def folder_danych_opis():
    """Text with the location of the program data (Windows: %APPDATA%\\SensFit, Linux: the path)."""
    return r"%APPDATA%\SensFit" if sys.platform == "win32" else kfg.FOLDER.replace(os.path.expanduser("~"), "~", 1)


def opis_windows():
    if sys.platform == "win32":
        try:
            v = sys.getwindowsversion()
            nazwa = "Windows 11" if v.major == 10 and v.build >= 22000 else f"Windows {platform.release()}"
            return f"{nazwa} (build {v.build})"
        except AttributeError:
            pass
    return platform.platform()


def dzwiek(czestotliwosc, ile=1):
    """A short beep for the hotkey (in a separate thread, because Beep blocks). None means the Windows error sound."""
    if sys.platform != "win32":
        return
    import winsound

    def graj():
        try:
            if czestotliwosc is None:
                winsound.MessageBeep(winsound.MB_ICONHAND)
            for _ in range(ile if czestotliwosc else 0):
                winsound.Beep(czestotliwosc, 110)
        except RuntimeError:
            pass
    threading.Thread(target=graj, daemon=True).start()


def ciemny_pasek_hwnd(hwnd, ciemny):
    """Dark Windows 10/11 title bar (DWMWA_USE_IMMERSIVE_DARK_MODE) for the window with handle hwnd."""
    if sys.platform != "win32" or not hwnd:
        return
    try:
        import ctypes
        wartosc = ctypes.c_int(1 if ciemny else 0)
        for atrybut in (20, 19):  # 19 = Windows 10 before build 18985
            if ctypes.windll.dwmapi.DwmSetWindowAttribute(hwnd, atrybut, ctypes.byref(wartosc), 4) == 0:
                break
    except (AttributeError, OSError):
        pass


_MUTEX = None


def druga_kopia():
    """True when SensFit is already running (Windows mutex); then that window is shown and this one exits."""
    global _MUTEX
    if sys.platform != "win32":  # Linux: a file lock in the data folder
        try:
            import fcntl
            os.makedirs(kfg.FOLDER, exist_ok=True)
            _MUTEX = open(os.path.join(kfg.FOLDER, ".sensfit.lock"), "w")
            fcntl.flock(_MUTEX, fcntl.LOCK_EX | fcntl.LOCK_NB)
            return False
        except BlockingIOError:
            return True
        except (ImportError, OSError):
            return False
    try:
        import ctypes
        k32 = ctypes.WinDLL("kernel32", use_last_error=True)
        _MUTEX = k32.CreateMutexW(None, False, "Local\\SensFit_jedna_kopia")
        if ctypes.get_last_error() != 183:  # ERROR_ALREADY_EXISTS
            return False
        u32 = ctypes.windll.user32
        hwnd = u32.FindWindowW(None, "SensFit")
        if hwnd:
            u32.ShowWindow(hwnd, 9)  # SW_RESTORE
            u32.SetForegroundWindow(hwnd)
        return True
    except (AttributeError, OSError):
        return False


# ---------------------------------------------------------------------- fixed texts (call after the language is set)
def kroki_nagrywania():
    return (
        t("Kliknij „Rozpocznij nagrywanie” (albo użyj skrótu, także w grze) i graj 20-30 minut deathmatchu "
          "karabinem lub pistoletem.",
          "Click “Start recording” (or use the shortcut, also in game) and play 20-30 minutes of deathmatch "
          "with a rifle or pistol."),
        t("SensFit sam pomija menu, czas po śmierci, nóż, granaty i AWP. Co 30 s nagranie zapisuje się na dysku.",
          "SensFit skips menus, time after death, the knife, grenades and the AWP. Every 30 s the recording "
          "is saved to disk."),
        t("Na koniec użyj skrótu albo kliknij „Zakończ i analizuj”. Raport pojawi się w zakładce Wyniki.",
          "When done, use the shortcut or click “Stop and analyse”. The report appears in the Results tab."))


def tematy_pomocy():
    """[(title, subtitle, paragraph)] in the Help tab."""
    return [
        (t("Pierwsze uruchomienie i instalacja GSI", "First launch and GSI setup"),
         t("Ustawienie DPI i pliku integracji z CS2.", "Setting DPI and the CS2 integration file."),
         t("1. Ustawienia → Ustawienia CS2 → wpisz DPI myszki i kliknij „Zapisz ustawienia”. Czułość program "
           "odczyta sam z CS2.\n2. Kliknij „Zainstaluj plik GSI”, a potem uruchom CS2 ponownie.\n\nPlik "
           "gamestate_integration_sensfit.cfg to oficjalna funkcja CS2 (Game State Integration). SensFit nie czyta "
           "pamięci gry i nic do niej nie wysyła.",
           "1. Settings → CS2 settings → enter your mouse DPI and click “Save settings”. The app reads your "
           "sensitivity from CS2 by itself.\n2. Click “Install GSI file”, then restart CS2.\n\nThe "
           "gamestate_integration_sensfit.cfg file is an official CS2 feature (Game State Integration). SensFit "
           "does not read game memory and sends nothing to the game.")),
        (t("Nagrywanie sesji", "Recording a session"),
         t("Skrót, ile grać i kiedy nagrywanie się wstrzymuje.", "Shortcut, how long to play and when recording pauses."),
         t("Nagrywanie → Rozpocznij nagrywanie albo skrót klawiszowy (domyślnie F10, działa też w grze). Graj "
           f"20-30 min deathmatchu karabinem lub pistoletem; do zalecenia potrzeba około {CEL_FLICKOW} flicków. "
           "Program sam pomija menu, czas po śmierci, nóż, granaty i AWP. Co 30 s nagranie zapisuje się na dysku, "
           "więc po awarii można je odzyskać. Na koniec kliknij „Zakończ i analizuj”.",
           "Recording → Start recording or the keyboard shortcut (F10 by default, also works in game). Play 20-30 "
           f"min of deathmatch with a rifle or pistol; about {CEL_FLICKOW} flicks are needed for a recommendation. "
           "The app skips menus, time after death, the knife, grenades and the AWP. Every 30 s the recording is "
           "saved to disk, so it can be recovered after a crash. When done, click “Stop and analyse”.")),
        (t("Jak działa ocena celowania (0-100)", "How the aim score (0-100) works"),
         t("Co mierzymy w każdym flicku.", "What is measured in each flick."),
         t("Liczą się flicki zakończone strzałem. Dla każdego program mierzy czas do strzału, tempo, rozrzut i liczbę "
           "mikrokorekt. Flicki zakończone zabójstwem (dane z GSI) liczą się potrójnie, a śledzenie ruchomego celu "
           "- w połowie. Ruch w trakcie serii (odrzut) jest pomijany, a pierwsza sesja po zmianie czułości liczy "
           "się słabiej (przyzwyczajanie się). Ocena służy do porównywania czułości ze sobą.",
           "Only flicks that end in a shot count. For each one the app measures time to shot, pace, spread and the "
           "number of micro-corrections. Flicks that end in a kill (GSI data) count three times, and tracking a "
           "moving target counts half. Movement during a spray (recoil) is skipped, and the first session after a "
           "sensitivity change counts less (getting used to it). The score is for comparing sensitivities.")),
        (t("Wyniki i zmiana czułości", "Results and changing sensitivity"),
         t("Zalecenie, pewność, kopiowanie komendy i eksport.", "Recommendation, confidence, copying and export."),
         t("Zalecenie mówi, czy zostać, czy zmienić czułość, a pasek pewności (wysoka / średnia / niska) - na ile mu "
           "ufać. Kliknij „Kopiuj komendę”, w CS2 otwórz konsolę (~) i wklej. Graj na nowej czułości 3-4 dni, "
           "potem nagraj nową sesję. Sesje na tym samym eDPI są łączone. „Eksportuj raport” zapisuje wynik jako "
           "obrazek PNG albo plik tekstowy.",
           "The recommendation says whether to stay or change, and the confidence bar (high / medium / low) how "
           "much to trust it. Click “Copy command”, open the console in CS2 (~) and paste. Play on the new "
           "sensitivity for 3-4 days, then record a new session. Sessions on the same eDPI are combined. “Export "
           "report” saves the result as a PNG image or a text file.")),
        (t("Rozdzielczość, 4:3 i cm/360°", "Resolution, 4:3 and cm/360°"),
         t("Dlaczego cm/360° nie zależy od rozdzielczości.", "Why cm/360° does not depend on resolution."),
         t("cm/360° to odległość, o jaką przesuwasz mysz, żeby obrócić się o pełny obrót. Zależy tylko od DPI, "
           "czułości i m_yaw. Rozdzielczość zmienia pole widzenia i - przy obrazie 4:3 rozciągniętym - szybkość, "
           "z jaką obraz przesuwa się w poziomie. Sesje z różnych rozdzielczości są liczone osobno.",
           "cm/360° is how far you move the mouse for a full turn. It depends only on DPI, sensitivity and m_yaw. "
           "Resolution changes the field of view and, with a stretched 4:3 picture, how fast the picture moves "
           "horizontally. Sessions at different resolutions are counted separately.")),
        (t("Rozwiązywanie problemów", "Troubleshooting"),
         t("Brak sygnału z CS2, mysz, uprawnienia.", "No signal from CS2, mouse, permissions."),
         t("Żółta lub czerwona kropka przy CS2: plik GSI nie jest zainstalowany albo gra nie była zrestartowana. "
           "Jeśli program nie znalazł gry, wskaż folder „Counter-Strike Global Offensive” przyciskiem „Wybierz "
           "folder CS2”. Mysz nie działa: uruchom SensFit ponownie albo jako administrator. Coś innego: zapisz dane "
           "diagnostyczne i wyślij je na Discordzie (Pomoc → Kontakt i wsparcie).",
           "Yellow or red dot next to CS2: the GSI file is not installed or the game was not restarted. If the app "
           "did not find the game, choose the “Counter-Strike Global Offensive” folder with “Choose CS2 folder”. "
           "Mouse does not work: restart SensFit or run it as administrator. Anything else: save the diagnostic "
           "data and send it on Discord (Help → Contact and support).")),
    ]


def kafle_kontaktu():
    """[(title, description)] the three tiles in Help, Contact and support."""
    return [
        (t("Pytania", "Questions"),
         t("Kanał #ogólny albo #faq: jak coś ustawić lub zrozumieć wynik.",
           "Channel #general or #faq: how to set something up or understand a result.")),
        (t("Zgłoszenie błędu", "Bug report"),
         t("Forum #bugi (dla testerów): opisz, co się stało, i dołącz plik z danymi.",
           "Forum #bug-reports (testers): describe what happened and attach the data file.")),
        (t("Wyniki testów", "Test results"),
         t("Forum #wyniki-testów (dla testerów): wklej raport i napisz, czy zalecenie pasowało.",
           "Forum #test-results (testers): paste your report and say whether the recommendation felt right.")),
    ]


def jak_wykrywa_zmiany():
    return t(
        "Przy starcie i co 20 s SensFit czyta czułość i m_yaw z plików ustawień CS2 (cs2_user_convars w folderze "
        "Steam). DPI bierze z Ustawień programu. Gdy coś się zmieni, dodaje wpis do dziennika. Sesja nagrana po "
        "zmianie liczy się już do nowych ustawień, a sesje z tym samym eDPI liczą się razem.",
        "At start and every 20 s SensFit reads sensitivity and m_yaw from the CS2 settings files (cs2_user_convars "
        "in the Steam folder). DPI comes from the app Settings. When something changes, it adds a log entry. A "
        "session recorded after the change counts for the new settings, and sessions with the same eDPI count "
        "together.")


def info_map():
    return t("Link otwiera stronę mapy w Steam. Kliknij tam „Subskrybuj”, a w CS2 wybierz mapę "
             "w zakładce Warsztat. Mapy dobiera ręcznie autor programu.",
             "The link opens the map page in Steam. Click “Subscribe” there, then pick the map in "
             "the Workshop tab in CS2. Maps are picked by hand by the app author.")


def zrodlo_wpisu(wpis):
    """Badge for the source of an entry in the settings log, or None."""
    return {"start": t("punkt startowy", "starting point"),
            "cs2": t("odczytano z plików CS2", "read from CS2 files"),
            "ustawienia": t("zmienione w Ustawieniach", "changed in Settings")}.get(wpis.get("zrodlo"))


def zapisano_diagnostyke(ile, sciezka):
    return t(f"Zapisano {ile} plików:\n{sciezka}\n\nDołącz ten plik do zgłoszenia na Discordzie (#bugi). "
             "W środku są Twoje nagrane sesje i dzienniki programu, bez danych logowania.",
             f"Saved {ile} files:\n{sciezka}\n\nAttach this file to your report on Discord (#bug-reports). "
             "It contains your recorded sessions and the app logs, without login data.")
