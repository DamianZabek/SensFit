"""Benchmarks for comparing GUI versions: the program started with `--pomiar`.

Every GUI uses the same test data (a separate folder in %TEMP%, the player's real sessions are not touched)
and measures: window start, tab switching, theme change, analysis with showing the result, scrolling
and memory. Result: pomiar_<gui>.json next to the program (or in the current folder).
"""
import json
import os
import platform
import statistics
import sys
import tempfile
import time

T0 = time.perf_counter()  # when the process creation time cannot be read


def aktywny():
    return "--pomiar" in sys.argv


def przygotuj_srodowisko():
    """Before konfiguracja is imported: APPDATA in a temporary folder (test settings and sessions go there)."""
    os.environ["APPDATA"] = tempfile.mkdtemp(prefix="sensfit_pomiar_")


def dane_testowe():
    """5 sessions (3 on the current sensitivity) and a log, as in the screenshots. Call after przygotuj_srodowisko."""
    from datetime import datetime, timedelta

    import konfiguracja as kfg
    from testy import syntetyczne
    os.makedirs(kfg.FOLDER_SESJI, exist_ok=True)
    kfg.zapisz_ustawienia({**kfg.wczytaj_ustawienia(), "dpi": 800, "sens": 0.62, "jezyk": "pl", "motyw": "ciemny",
                           "statystyki_info": True, "gsi_pierwszy": True, "rozdzielczosc": "1920x1080",
                           "proporcje": "16:9", "skrot": None})
    teraz = datetime.now()
    for sens, r, seed, dni in ((0.62, 0.95, 1, 0), (0.62, 0.94, 2, 1), (0.62, 0.95, 3, 2),
                               (0.68, 1.06, 4, 4), (0.58, 0.88, 5, 6)):
        d = syntetyczne.sesja(r=r, n=150, sens=sens, seed=seed, minuty=22)
        d["obraz"] = "1920x1080"
        with open(os.path.join(kfg.FOLDER_SESJI, f"sesja_{teraz - timedelta(days=dni):%Y%m%d_%H%M%S}.json"), "w",
                  encoding="utf-8") as f:
            json.dump(d, f)


def ms_od_startu_procesu():
    """Time since the process was created (Windows) or since this module was imported, in ms."""
    if sys.platform == "win32":
        try:
            import ctypes
            from ctypes import wintypes
            k32 = ctypes.windll.kernel32
            utw, kon, jadro, uzyt, teraz = (wintypes.FILETIME() for _ in range(5))
            k32.GetProcessTimes(k32.GetCurrentProcess(), ctypes.byref(utw), ctypes.byref(kon),
                                ctypes.byref(jadro), ctypes.byref(uzyt))
            k32.GetSystemTimeAsFileTime(ctypes.byref(teraz))
            liczba = lambda f: (f.dwHighDateTime << 32) | f.dwLowDateTime  # noqa: E731
            return (liczba(teraz) - liczba(utw)) / 10_000
        except (AttributeError, OSError):
            pass
    return (time.perf_counter() - T0) * 1000


def pamiec_mb():
    """Process memory (working set on Windows, RSS on Linux)."""
    try:
        if sys.platform == "win32":
            import ctypes
            from ctypes import wintypes

            class Liczniki(ctypes.Structure):
                _fields_ = [("cb", wintypes.DWORD), ("PageFaultCount", wintypes.DWORD)] + [
                    (n, ctypes.c_size_t) for n in ("PeakWorkingSetSize", "WorkingSetSize", "QuotaPeakPagedPoolUsage",
                                                   "QuotaPagedPoolUsage", "QuotaPeakNonPagedPoolUsage",
                                                   "QuotaNonPagedPoolUsage", "PagefileUsage", "PeakPagefileUsage")]
            c = Liczniki()
            c.cb = ctypes.sizeof(c)
            ctypes.windll.psapi.GetProcessMemoryInfo(ctypes.windll.kernel32.GetCurrentProcess(), ctypes.byref(c), c.cb)
            return round(c.WorkingSetSize / 2**20, 1)
        with open("/proc/self/status", encoding="ascii") as f:
            for linia in f:
                if linia.startswith("VmRSS:"):
                    return round(int(linia.split()[1]) / 1024, 1)
    except (AttributeError, OSError, ValueError):
        pass
    return None


def pamiec_z_potomnymi_mb():
    """Process memory together with child processes (WebView2 runs in separate msedgewebview2.exe processes).

    Windows: the working set of the process and all its descendants; elsewhere the same as pamiec_mb().
    """
    if sys.platform != "win32":
        return pamiec_mb()
    try:
        import ctypes
        from ctypes import wintypes

        class Wpis(ctypes.Structure):
            _fields_ = [("dwSize", wintypes.DWORD), ("cntUsage", wintypes.DWORD), ("th32ProcessID", wintypes.DWORD),
                        ("th32DefaultHeapID", ctypes.c_size_t), ("th32ModuleID", wintypes.DWORD),
                        ("cntThreads", wintypes.DWORD), ("th32ParentProcessID", wintypes.DWORD),
                        ("pcPriClassBase", ctypes.c_long), ("dwFlags", wintypes.DWORD), ("szExeFile", ctypes.c_char * 260)]

        class Liczniki(ctypes.Structure):
            _fields_ = [("cb", wintypes.DWORD), ("PageFaultCount", wintypes.DWORD)] + [
                (n, ctypes.c_size_t) for n in ("PeakWorkingSetSize", "WorkingSetSize", "QuotaPeakPagedPoolUsage",
                                               "QuotaPagedPoolUsage", "QuotaPeakNonPagedPoolUsage",
                                               "QuotaNonPagedPoolUsage", "PagefileUsage", "PeakPagefileUsage")]
        k32, psapi = ctypes.windll.kernel32, ctypes.windll.psapi
        k32.CreateToolhelp32Snapshot.restype = wintypes.HANDLE
        k32.OpenProcess.restype = wintypes.HANDLE
        migawka = k32.CreateToolhelp32Snapshot(0x2, 0)  # TH32CS_SNAPPROCESS
        rodzice = {}
        w = Wpis()
        w.dwSize = ctypes.sizeof(w)
        ok = k32.Process32First(migawka, ctypes.byref(w))
        while ok:
            rodzice[w.th32ProcessID] = w.th32ParentProcessID
            ok = k32.Process32Next(migawka, ctypes.byref(w))
        k32.CloseHandle(migawka)
        moje = {os.getpid()}
        zmiana = True
        while zmiana:  # descendants of descendants (WebView2 has several levels)
            nowe = {p for p, r in rodzice.items() if r in moje and p not in moje}
            moje |= nowe
            zmiana = bool(nowe)
        suma = 0
        for pid in moje:
            uchwyt = k32.OpenProcess(0x1000 | 0x0010, False, pid)  # QUERY_LIMITED_INFORMATION | VM_READ
            if not uchwyt:
                continue
            c = Liczniki()
            c.cb = ctypes.sizeof(c)
            if psapi.GetProcessMemoryInfo(uchwyt, ctypes.byref(c), c.cb):
                suma += c.WorkingSetSize
            k32.CloseHandle(uchwyt)
        return round(suma / 2**20, 1)
    except (AttributeError, OSError, ValueError):
        return None


def rozmiar_programu_mb():
    """Size of the folder with the built program (only in the Nuitka .exe)."""
    if "__compiled__" not in globals():
        return None
    folder = os.path.dirname(os.path.abspath(sys.argv[0]))
    return round(sum(os.path.getsize(os.path.join(k, p)) for k, _d, pliki in os.walk(folder) for p in pliki) / 2**20, 1)


class Stoper:
    """Collects times (ms) under names; median and maximum in the result."""

    def __init__(self, gui):
        self.gui = gui
        self.czasy = {}
        self.dodatkowe = {}

    def dodaj(self, nazwa, ms):
        self.czasy.setdefault(nazwa, []).append(round(ms, 1))

    def zmierz(self, nazwa, akcja, czekaj):
        """akcja(), then czekaj() (until the GUI has painted everything); records the time of both."""
        t = time.perf_counter()
        akcja()
        czekaj()
        self.dodaj(nazwa, (time.perf_counter() - t) * 1000)

    def zapisz(self, folder=None):
        wynik = {
            "gui": self.gui,
            "kiedy": time.strftime("%Y-%m-%d %H:%M:%S"),
            "system": platform.platform(),
            "python": platform.python_version(),
            "pamiec_mb": pamiec_mb(),
            "pamiec_z_procesami_potomnymi_mb": pamiec_z_potomnymi_mb(),
            "rozmiar_programu_mb": rozmiar_programu_mb(),
            **self.dodatkowe,
            "czasy_ms": {n: {"mediana": round(statistics.median(v), 1), "max": max(v), "proby": len(v)}
                         for n, v in self.czasy.items()},
        }
        folder = folder or (os.path.dirname(os.path.abspath(sys.argv[0])) if "__compiled__" in globals()
                            else os.getcwd())
        sciezka = os.path.join(folder, f"pomiar_{self.gui}.json")
        with open(sciezka, "w", encoding="utf-8") as f:
            json.dump(wynik, f, ensure_ascii=False, indent=2)
        return sciezka
