"""SensFit program window in PySide6 (Qt). This is the window of the Windows build.

The logic is in rdzen.py, fixed texts and colours in wspolne_gui.py.
Qt may only be touched from the main thread: threads write to the core queue and a QTimer calls Rdzen.tik every 0.5 s.
Look: one style sheet (QSS) built from the theme colours; a theme change means a new sheet, without rebuilding the window.
A language change rebuilds the window (recording and results stay). `--pomiar`: benchmarks as in pomiar.py.
"""
import os
import queue
import re
import sys
import threading
import time
import traceback
import webbrowser
from datetime import datetime

if "--pomiar" in sys.argv:  # GUI benchmark: test data in %TEMP%, before konfiguracja reads APPDATA
    import pomiar
    pomiar.przygotuj_srodowisko()

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QFont, QGuiApplication, QIcon, QPainter, QPainterPath, QPen, QPixmap
from PySide6.QtWidgets import (QAbstractItemView, QApplication, QButtonGroup, QCheckBox, QComboBox, QDialog,
                               QFileDialog, QFrame, QGridLayout, QHBoxLayout, QHeaderView, QLabel, QLineEdit,
                               QMainWindow, QMessageBox, QPlainTextEdit, QProgressBar, QPushButton, QScrollArea,
                               QSizePolicy, QStackedWidget, QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget)

import aktualizacja
import dostep
import dziennik
import eksport
import jezyk
import konfiguracja as kfg
import mapy
import rozdzielczosc as rozdz
import sesje
import skrot
import wersja
import wspolne_gui as wsp
from jezyk import t
from rdzen import DISCORD, Rdzen, zapisz_blad as zapisz_blad_pliku

WERSJA = wersja.OPIS
KOLOR = dict(wsp.MOTYWY["ciemny"])
MOTYW = "ciemny"
CZCIONKA, MONO = ("Segoe UI", "Consolas") if sys.platform == "win32" else ("Noto Sans", "DejaVu Sans Mono")


def zapisz_blad(tekst, pokaz=True):
    """To %APPDATA%\\SensFit\\blad.txt and (when pokaz) a message box, because the .exe version has no console."""
    zapisz_blad_pliku(tekst)
    if pokaz and QApplication.instance():
        try:
            QMessageBox.critical(None, "SensFit", "SensFit napotkał błąd / SensFit hit an error:\n\n" + tekst[-1500:])
        except Exception:
            pass


def _blad_globalny(typ, wartosc, slad):
    zapisz_blad("".join(traceback.format_exception(typ, wartosc, slad)))


sys.excepthook = _blad_globalny


def ustaw_motyw(nazwa):
    global MOTYW
    MOTYW = nazwa if nazwa in wsp.MOTYWY else "ciemny"
    KOLOR.clear()
    KOLOR.update(wsp.MOTYWY[MOTYW])


def sciezka_zasobu(nazwa):
    return os.path.join(os.path.dirname(os.path.abspath(__file__)), nazwa)


def arkusz():
    """The whole look of the program as QSS from the theme colours. Widget properties (kolor, tlo, znak...) pick the colour."""
    k = KOLOR
    css = [f"""
QWidget {{ color: {k['tekst']}; }}
QMainWindow, QDialog, QWidget#tlo, QScrollArea, QScrollArea > QWidget > QWidget {{ background: {k['tlo']}; }}
QDialog {{ background: {k['panel']}; }}
QFrame#karta {{ background: {k['panel']}; border: 1px solid {k['linia']}; border-radius: 12px; }}
QFrame#pole {{ background: {k['pole']}; border: 1px solid {k['linia']}; border-radius: 8px; }}
QFrame#pasek2 {{ background: {k['panel2']}; border: 1px solid {k['linia']}; border-radius: 8px; }}
QFrame#menu {{ background: {k['pasek']}; border-right: 1px solid {k['linia']}; }}
QFrame#stopka {{ background: {k['pasek']}; border-top: 1px solid {k['linia']}; }}
QFrame#baner {{ background: {k['panel']}; border: 1px solid {k['akcent']}; border-radius: 10px; }}
QFrame#linia {{ background: {k['linia']}; border: none; max-height: 1px; min-height: 1px; }}
QFrame#wiersz {{ background: transparent; border: none; border-top: 1px solid {k['linia']}; }}
QFrame#wiersz[pierwszy="true"] {{ border-top: none; }}
QFrame#akcent_pasek {{ background: {k['akcent']}; border: none; }}
QLabel {{ background: transparent; border: none; }}
QLabel#chip {{ background: {k['pole']}; border: 1px solid {k['linia']}; border-radius: 6px; padding: 4px 10px; }}
QLabel#naglowek {{ background: {k['panel2']}; border: 1px solid {k['linia']}; border-radius: 8px; padding: 5px 10px;
                   color: {k['szary']}; }}
QLabel#kolo {{ background: {k['pole']}; border: 1px solid {k['linia']}; border-radius: 30px; color: {k['ok']}; }}
QLabel#ikona_akt {{ background: {k['pole']}; border: 1px solid {k['linia']}; border-radius: 8px;
                    color: {k['akcent_tekst']}; }}
QPushButton {{ background: {k['panel2']}; color: {k['tekst']}; border: 1px solid {k['linia']}; border-radius: 9px;
              padding: 6px 14px; }}
QPushButton:hover {{ background: {k['hover']}; }}
QPushButton:disabled {{ background: {k['panel']}; color: {k['szary']}; }}
QPushButton:focus {{ border-color: {k['akcent']}; }}
QPushButton[akcent="true"] {{ background: {k['akcent']}; color: {k['na_akcencie']}; border-color: {k['akcent']};
                              font-weight: bold; padding: 6px 16px; }}
QPushButton[akcent="true"]:hover {{ background: {k['akcent_hover']}; }}
QPushButton[akcent="true"]:disabled {{ background: {k['linia']}; border-color: {k['linia']}; color: {k['szary']}; }}
QPushButton[duzy="true"] {{ font-size: 12pt; padding: 11px 22px; }}
QPushButton#link {{ background: transparent; border: none; color: {k['akcent_tekst']}; font-weight: bold;
                    font-size: 9pt; padding: 0; }}
QPushButton#motyw {{ background: {k['panel']}; font-size: 12pt; padding: 1px 9px; }}
QPushButton#menu_poz {{ background: transparent; border: none; border-radius: 8px; color: {k['szary']};
                        font-size: 11pt; text-align: left; padding: 9px 12px; }}
QPushButton#menu_poz:hover {{ background: {k['panel']}; }}
QPushButton#menu_poz:checked {{ background: {k['panel2']}; color: {k['mocny']}; font-weight: bold;
                                border-left: 3px solid {k['akcent']}; }}
QPushButton#rozwin {{ background: transparent; border: none; text-align: left; padding: 0; }}
QFrame#przelacznik {{ background: {k['linia']}; border: 1px solid {k['linia']}; border-radius: 8px; }}
QFrame#przelacznik QPushButton {{ background: {k['panel2']}; color: {k['szary']}; border: none; border-radius: 6px;
                                  font-size: 9pt; font-weight: bold; padding: 5px 12px; }}
QFrame#przelacznik QPushButton:hover {{ background: {k['hover']}; }}
QFrame#przelacznik QPushButton:checked {{ background: {k['akcent']}; color: {k['na_akcencie']}; }}
QFrame#przelacznik QPushButton:focus {{ border: 2px solid {k['mocny']}; }}
QLineEdit, QComboBox, QPlainTextEdit {{ background: {k['pole']}; color: {k['mocny']}; border: 1px solid {k['linia']};
                                        border-radius: 7px; padding: 5px 8px; selection-background-color: {k['akcent']};
                                        selection-color: {k['na_akcencie']}; }}
QLineEdit:focus, QComboBox:focus {{ border-color: {k['akcent']}; }}
QComboBox QAbstractItemView {{ background: {k['panel']}; color: {k['tekst']}; border: 1px solid {k['linia']};
                               selection-background-color: {k['hover']}; }}
QComboBox::drop-down {{ border: none; width: 18px; }}
QCheckBox {{ color: {k['tekst']}; spacing: 8px; }}
QCheckBox::indicator {{ width: 14px; height: 14px; border: 1px solid {k['szary']}; border-radius: 3px;
                        background: {k['pole']}; }}
QCheckBox::indicator:checked {{ background: {k['akcent']}; border-color: {k['akcent']}; }}
QCheckBox:disabled {{ color: {k['szary']}; }}
QProgressBar {{ background: {k['linia']}; border: none; border-radius: 3px; max-height: 6px; min-height: 6px; }}
QProgressBar::chunk {{ background: {k['akcent']}; border-radius: 3px; }}
QScrollBar:vertical {{ background: {k['tlo']}; width: 10px; margin: 0; }}
QScrollBar::handle:vertical {{ background: {k['linia']}; border-radius: 5px; min-height: 30px; }}
QScrollBar::handle:vertical:hover {{ background: {k['hover']}; }}
QScrollBar::add-line, QScrollBar::sub-line {{ height: 0; }}
QScrollBar::add-page, QScrollBar::sub-page {{ background: none; }}
QTableWidget {{ background: {k['pole']}; color: {k['tekst']}; border: 1px solid {k['linia']}; gridline-color: {k['linia']};
                selection-background-color: {k['hover']}; selection-color: {k['mocny']}; }}
QHeaderView::section {{ background: {k['panel2']}; color: {k['szary']}; border: none;
                        border-bottom: 1px solid {k['linia']}; padding: 5px; font-weight: bold; }}
QToolTip {{ background: {k['panel2']}; color: {k['tekst']}; border: 1px solid {k['linia']}; }}
"""]
    for nazwa, kolor in k.items():
        css.append(f'QLabel[kolor="{nazwa}"] {{ color: {kolor}; }}')
        css.append(f'QLabel[znacznik="{nazwa}"] {{ color: {kolor}; border: 1px solid {kolor}; border-radius: 4px; '
                   f'padding: 1px 6px; font-family: "{MONO}"; font-size: 8pt; font-weight: bold; }}')
        css.append(f'QLabel[znak="{nazwa}"] {{ background: {kolor}; color: {k["na_akcencie"]}; border-radius: 4px; '
                   f'font-weight: bold; }}')
    return "\n".join(css)


# ---------------------------------------------------------------------- small window elements
def ustaw(w, **wlasciwosci):
    """Changes the properties used in QSS (kolor, znacznik, znak...) and repaints the widget at once."""
    for nazwa, wartosc in wlasciwosci.items():
        w.setProperty(nazwa, wartosc)
    w.style().unpolish(w)
    w.style().polish(w)


def czcionka(rozmiar=10, gruba=False, mono=False):
    f = QFont(MONO if mono else CZCIONKA)
    f.setPointSizeF(rozmiar)
    f.setBold(gruba)
    return f


def etykieta(tekst="", kolor="tekst", rozmiar=10, gruba=False, mono=False, zawin=False, srodek=False):
    lbl = QLabel(tekst)
    lbl.setProperty("kolor", kolor)
    lbl.setFont(czcionka(rozmiar, gruba, mono))
    if zawin:
        lbl.setWordWrap(True)
    if srodek:
        lbl.setAlignment(Qt.AlignCenter)
    return lbl


def nadtytul(tekst, akcent=False):
    return etykieta(tekst.upper(), "akcent_tekst" if akcent else "szary", 9, True)


def znacznik(tekst, kolor="szary"):
    lbl = QLabel(tekst)
    lbl.setProperty("znacznik", kolor)
    lbl.setSizePolicy(QSizePolicy.Maximum, QSizePolicy.Fixed)
    return lbl


def przycisk(tekst, polecenie=None, akcent=False, duzy=False):
    b = QPushButton(tekst)
    b.setCursor(Qt.PointingHandCursor)
    if akcent:
        b.setProperty("akcent", True)
    if duzy:
        b.setProperty("duzy", True)
    if polecenie:
        b.clicked.connect(lambda _=False: polecenie())
    return b


def link(tekst, polecenie):
    b = przycisk(tekst, polecenie)
    b.setObjectName("link")
    return b


def linia():
    f = QFrame()
    f.setObjectName("linia")
    return f


def uklad(rodzic, poziomy=False, marg=(0, 0, 0, 0), odstep=0):
    u = (QHBoxLayout if poziomy else QVBoxLayout)(rodzic)
    u.setContentsMargins(*marg)
    u.setSpacing(odstep)
    return u


def ramka(nazwa=None, poziomy=False, marg=(0, 0, 0, 0), odstep=0):
    """A QFrame (with a name for QSS) with a layout. Returns (frame, layout)."""
    f = QFrame()
    if nazwa:
        f.setObjectName(nazwa)
    return f, uklad(f, poziomy, marg, odstep)


def karta(padx=20, pady=16, poziomy=False, odstep=0):
    return ramka("karta", poziomy, (padx, pady, padx, pady), odstep)


def rzad(*widzety, odstep=8, rozciagnij=None):
    """A horizontal row of widgets; None in the list means a stretch."""
    w = QWidget()
    u = uklad(w, True, odstep=odstep)
    for x in widzety:
        if x is None:
            u.addStretch(1)
        else:
            u.addWidget(x)
    return w


def wyczysc(u):
    while u.count():
        el = u.takeAt(0)
        w = el.widget()
        if w:  # setParent(None) hides it at once; deleteLater alone waits for the event loop
            w.setParent(None)
            w.deleteLater()
        elif el.layout():
            wyczysc(el.layout())


def kopiuj_do_schowka(tekst):
    QGuiApplication.clipboard().setText(tekst)


def ciemny_pasek(okno):
    wsp.ciemny_pasek_hwnd(int(okno.winId()), MOTYW == "ciemny")


class Przelacznik(QFrame):
    """Buttons side by side with one selected (PL | EN, Dark | Light)."""

    def __init__(self, opcje, wybrana, po_wyborze=None):
        super().__init__()
        self.setObjectName("przelacznik")
        self.setSizePolicy(QSizePolicy.Maximum, QSizePolicy.Fixed)
        u = uklad(self, True, (2, 2, 2, 2), 2)
        self.grupa = QButtonGroup(self)
        self.przyciski = {}
        self.po_wyborze = po_wyborze
        for klucz, tekst in opcje:
            b = QPushButton(tekst)
            b.setCheckable(True)
            b.setCursor(Qt.PointingHandCursor)
            b.clicked.connect(lambda _=False, k=klucz: self.wybierz(k, True))
            self.grupa.addButton(b)
            u.addWidget(b)
            self.przyciski[klucz] = b
        self.wybrana = None
        self.wybierz(wybrana)

    def wybierz(self, klucz, wywolaj=False):
        self.wybrana = klucz
        self.przyciski[klucz].setChecked(True)
        if wywolaj and self.po_wyborze:
            self.po_wyborze(klucz)


class Rozwijana(QFrame):
    """A card with a clickable header, the content shows when expanded (Help, Details)."""

    def __init__(self, tytul, podtytul="", otwarta=False):
        super().__init__()
        self.setObjectName("karta")
        u = uklad(self, marg=(18, 12, 18, 12))
        self.naglowek = QPushButton()
        self.naglowek.setObjectName("rozwin")
        self.naglowek.setCursor(Qt.PointingHandCursor)
        self.naglowek.clicked.connect(lambda _=False: self.przelacz())
        g = uklad(self.naglowek, True)
        lewa = QWidget()
        lewa.setAttribute(Qt.WA_TransparentForMouseEvents)
        lu = uklad(lewa)
        lu.addWidget(etykieta(tytul, "mocny", gruba=True))
        if podtytul:
            lu.addWidget(etykieta(podtytul, "szary", 9))
        g.addWidget(lewa, 1)
        self.znak = etykieta("", "akcent_tekst", 9, True, True)
        self.znak.setAttribute(Qt.WA_TransparentForMouseEvents)
        g.addWidget(self.znak, 0, Qt.AlignTop)
        self.naglowek.setMinimumHeight(lewa.sizeHint().height())
        u.addWidget(self.naglowek)
        self.tresc = QWidget()
        self.uklad = uklad(self.tresc, marg=(0, 10, 0, 0), odstep=2)
        u.addWidget(self.tresc)
        self.otwarta = not otwarta
        self.przelacz()

    def przelacz(self, otwarta=None):
        self.otwarta = (not self.otwarta) if otwarta is None else otwarta
        self.znak.setText(t("[- Zwiń]", "[- Collapse]") if self.otwarta else t("[+ Rozwiń]", "[+ Expand]"))
        self.tresc.setVisible(self.otwarta)


def rysuj_ikone(p, nazwa, kolor, r):
    """Menu icon in the rectangle r (QRectF), the same shapes as ksztalty.rysuj_ikone."""
    import math
    n, x0, y0 = r.width(), r.left(), r.top()
    g = 1.8
    c = n / 2
    pen = QPen(QColor(kolor), g)
    p.setPen(pen)
    p.setBrush(Qt.NoBrush)
    P = lambda x, y: QPointF(x0 + x, y0 + y)  # noqa: E731
    if nazwa == "rec":
        p.drawEllipse(QRectF(x0 + g, y0 + g, n - 2 * g, n - 2 * g))
        p.setBrush(QColor(kolor))
        p.drawEllipse(P(c, c), 2.8, 2.8)
    elif nazwa == "res":
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(kolor))
        for i, wys in enumerate((0.45, 0.8, 0.6)):
            x = n * (0.12 + 0.29 * i)
            p.drawRoundedRect(QRectF(x0 + x, y0 + n * (0.92 - 0.84 * wys), n * 0.18, n * 0.84 * wys), 1, 1)
    elif nazwa == "maps":
        p.drawEllipse(QRectF(x0 + n * 0.2, y0 + n * 0.2, n * 0.6, n * 0.6))
        for a, b in ((0.04, 0.3), (0.7, 0.96)):
            p.drawLine(P(c, n * a), P(c, n * b))
            p.drawLine(P(n * a, c), P(n * b, c))
    elif nazwa == "log":
        for y in (0.25, 0.5, 0.75):
            p.setBrush(QColor(kolor))
            p.drawEllipse(P(n * 0.08 + 1.4, n * y), 1.4, 1.4)
            p.drawLine(P(n * 0.32, n * y), P(n * 0.92, n * y))
    elif nazwa == "set":
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(kolor))
        sciezka = QPainterPath()
        sciezka.setFillRule(Qt.OddEvenFill)
        for k in range(8):
            kat = k * math.pi / 4
            pkt = [P(c + n * (dx * math.cos(kat) - dy * math.sin(kat)), c + n * (dx * math.sin(kat) + dy * math.cos(kat)))
                   for dx, dy in ((-0.08, 0.26), (0.08, 0.26), (0.08, 0.47), (-0.08, 0.47))]
            p.drawPolygon(pkt)
        sciezka.addEllipse(P(c, c), n * 0.33, n * 0.33)
        sciezka.addEllipse(P(c, c), n * 0.13, n * 0.13)
        p.drawPath(sciezka)
    else:
        p.drawEllipse(QRectF(x0 + g / 2, y0 + g / 2, n - g, n - g))
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(kolor))
        p.drawEllipse(P(c, n * 0.24 + 1.4), 1.4, 1.4)
        p.drawRoundedRect(QRectF(x0 + c - 1.2, y0 + n * 0.42, 2.4, n * 0.34), 1, 1)


class PozycjaMenu(QPushButton):
    def __init__(self, klucz, nazwa):
        super().__init__("       " + nazwa)
        self.klucz = klucz
        self.setObjectName("menu_poz")
        self.setCheckable(True)
        self.setCursor(Qt.PointingHandCursor)

    def paintEvent(self, e):
        super().paintEvent(e)
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        rysuj_ikone(p, self.klucz, KOLOR["akcent"] if self.isChecked() else KOLOR["szary"],
                    QRectF(14, (self.height() - 18) / 2, 18, 18))


class Zakladki:
    """Side menu and a stack of pages (each in a QScrollArea)."""

    def __init__(self, menu_uklad, stos, po_zmianie=None):
        self.menu_uklad, self.stos, self.po_zmianie = menu_uklad, stos, po_zmianie
        self.grupa = QButtonGroup()
        self.pozycje = {}
        self.aktywna = None

    def add(self, klucz, strona, nazwa):
        b = PozycjaMenu(klucz, nazwa)
        b.clicked.connect(lambda _=False: self.select(klucz))
        self.grupa.addButton(b)
        self.menu_uklad.addWidget(b)
        self.stos.addWidget(strona)
        self.pozycje[klucz] = (strona, b, nazwa)

    def select(self, klucz):
        self.aktywna = klucz
        strona, b, nazwa = self.pozycje[klucz]
        b.setChecked(True)
        self.stos.setCurrentWidget(strona)
        if self.po_zmianie:
            self.po_zmianie(klucz, nazwa)

    def strona(self):
        return self.pozycje[self.aktywna][0] if self.aktywna else None


def strona_przewijana():
    """Returns (QScrollArea, inner layout)."""
    s = QScrollArea()
    s.setWidgetResizable(True)
    s.setFrameShape(QFrame.NoFrame)
    s.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
    w = QWidget()
    w.setObjectName("tlo")
    u = uklad(w, marg=(0, 0, 14, 0), odstep=14)
    s.setWidget(w)
    return s, u


# ---------------------------------------------------------------------- drawings
class Pierscien(QWidget):
    def __init__(self):
        super().__init__()
        self.setFixedSize(170, 170)
        self.ocena = None

    def ustaw(self, ocena):
        self.ocena = ocena
        self.update()

    def paintEvent(self, _e):
        k = KOLOR
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(15, 15, 140, 140)
        p.setPen(QPen(QColor(k["linia"]), 14))
        p.drawEllipse(r)
        if self.ocena is None:
            p.setPen(QColor(k["szary"]))
            p.setFont(czcionka(36, True))
            p.drawText(self.rect(), Qt.AlignCenter, "-")
            return
        w = max(0, min(100, self.ocena))
        if w > 0:
            pioro = QPen(QColor(k["akcent"]), 14)
            pioro.setCapStyle(Qt.FlatCap)
            p.setPen(pioro)
            p.drawArc(r, 90 * 16, int(-min(359.9, 3.6 * w) * 16))
        p.setPen(QColor(k["mocny"]))
        p.setFont(czcionka(38, True))
        p.drawText(QRectF(0, 40, 170, 80), Qt.AlignCenter, str(self.ocena))
        p.setPen(QColor(k["szary"]))
        p.setFont(czcionka(9))
        p.drawText(QRectF(0, 106, 170, 20), Qt.AlignCenter, t("z 100", "out of 100"))


class PasekPewnosci(QWidget):
    def __init__(self):
        super().__init__()
        self.setFixedHeight(6)
        self.poziom = None

    def paintEvent(self, _e):
        ile = {"wysoka": 3, "srednia": 2, "niska": 1}.get(self.poziom, 0)
        kolor = KOLOR["ok"] if ile == 3 else KOLOR["akcent"] if ile == 2 else KOLOR["uwaga"]
        p = QPainter(self)
        szer = self.width()
        for i in range(3):
            x0 = i * (szer + 6) / 3
            p.fillRect(QRectF(x0, 0, (szer - 12) / 3, 6), QColor(kolor if i < ile else KOLOR["linia"]))


class Wykres(QWidget):
    """The "Score vs sensitivity" chart: points (sens, score, current)."""

    def __init__(self, etykieta_najlepszej):
        super().__init__()
        self.setFixedHeight(170)
        self.punkty = []
        self.najlepsza = etykieta_najlepszej

    def ustaw(self, punkty):
        self.punkty = sorted(punkty)
        best = max(self.punkty, key=lambda p: p[1]) if len(self.punkty) >= 2 else None
        self.najlepsza.setText(t("najlepsza: ", "best: ") + f"{best[0]:g}" if best else "")
        self.update()

    def paintEvent(self, _e):
        k = KOLOR
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        szer, wys = self.width(), self.height()
        p.setPen(QColor(k["linia"]))
        p.setBrush(QColor(k["pole"]))
        p.drawRoundedRect(QRectF(0.5, 0.5, szer - 1, wys - 1), 8, 8)
        punkty = self.punkty
        if len(punkty) < 2:
            p.setPen(QColor(k["szary"]))
            p.setFont(czcionka(10))
            p.drawText(self.rect(), Qt.AlignCenter, t(
                "Nagraj sesje na kilku czułościach (to samo DPI i rozdzielczość),\n"
                "a pojawi się tu krzywa „ocena a czułość”.",
                "Record sessions at a few sensitivities (same DPI and resolution)\n"
                "and a “score vs sensitivity” curve will appear here."))
            return
        lewo, prawo, gora, dol = 44, 26, 14, 30
        oceny = [q[1] for q in punkty]
        dolna = max(0, int(min(oceny) // 10 * 10) - 10)
        gorna = min(100, int(-(-max(oceny) // 10) * 10) + 10)
        if gorna - dolna < 20:
            gorna = min(100, dolna + 20)
        smin, smax = punkty[0][0], punkty[-1][0]
        zakres = (smax - smin) or 1
        px = lambda s: lewo + (s - smin) / zakres * (szer - lewo - prawo)  # noqa: E731
        py = lambda o: gora + (gorna - o) / (gorna - dolna) * (wys - gora - dol)  # noqa: E731
        p.setFont(czcionka(8, mono=True))
        for i in range(5):
            o = dolna + (gorna - dolna) * i / 4
            p.setPen(QColor(k["linia"]))
            p.drawLine(QPointF(lewo, py(o)), QPointF(szer - prawo, py(o)))
            p.setPen(QColor(k["szary"]))
            p.drawText(QRectF(0, py(o) - 8, lewo - 8, 16), Qt.AlignRight | Qt.AlignVCenter, f"{o:.0f}")
        sciezka = QPainterPath(QPointF(px(punkty[0][0]), py(punkty[0][1])))
        for (s0, o0, _), (s1, o1, _) in zip(punkty, punkty[1:]):  # a smooth curve through the points
            xm = (px(s0) + px(s1)) / 2
            sciezka.cubicTo(QPointF(xm, py(o0)), QPointF(xm, py(o1)), QPointF(px(s1), py(o1)))
        p.setPen(QPen(QColor(k["akcent"]), 3))
        p.setBrush(Qt.NoBrush)
        p.drawPath(sciezka)
        najlepsza = max(punkty, key=lambda q: q[1])
        for pkt in punkty:
            sens, o, teraz = pkt
            x, y = px(sens), py(o)
            if pkt == najlepsza:
                p.setPen(QColor(k["akcent"]))
                p.setBrush(QColor(k["akcent"]))
                p.drawEllipse(QPointF(x, y), 8, 8)
            else:
                p.setPen(QPen(QColor(k["akcent"]), 3))
                p.setBrush(QColor(k["pole"]))
                p.drawEllipse(QPointF(x, y), 6, 6)
            p.setPen(QColor(k["szary"]))
            p.setFont(czcionka(8, mono=True))
            p.drawText(QPointF(x + 10, y - 8), str(o))
            p.setPen(QColor(k["tekst"] if teraz else k["szary"]))
            p.setFont(czcionka(8, teraz, True))
            p.drawText(QRectF(x - 60, wys - 22, 120, 16), Qt.AlignCenter,
                       f"{sens:g}" + (t(" (teraz)", " (now)") if teraz else ""))


# ---------------------------------------------------------------------- main window and login screen
class OknoGlowne(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("SensFit")
        self.setWindowIcon(QIcon(sciezka_zasobu("ikona.ico")))
        self.resize(1000, 780)
        self.setMinimumSize(900, 620)
        self.przy_zamknieciu = None  # function returning True when the window may close

    def closeEvent(self, e):
        if self.przy_zamknieciu and not self.przy_zamknieciu():
            e.ignore()
        else:
            e.accept()


class EkranDostepu(QWidget):
    """First screen: checks the access ticket, and without one shows the Discord login (network in a thread)."""

    def __init__(self, okno, gdy_wpuszczony):
        super().__init__()
        self.setObjectName("tlo")
        self.okno, self.gdy_wpuszczony = okno, gdy_wpuszczony
        self.kolejka = queue.Queue()
        self.anuluj = False
        zew = uklad(self)
        zew.addStretch(4)
        srodek = QWidget()
        srodek.setMaximumWidth(520)
        u = uklad(srodek, odstep=0)
        logo = QLabel()
        logo.setPixmap(QPixmap(sciezka_zasobu("ikona_128.png")))
        logo.setAlignment(Qt.AlignCenter)
        u.addWidget(logo)
        u.addSpacing(14)
        u.addWidget(etykieta("SensFit", "mocny", 28, True, srodek=True))
        u.addWidget(etykieta(t("wersja beta - dostęp dla członków serwera Discord SensFit",
                               "beta version - access for members of the SensFit Discord server"), "szary", srodek=True))
        u.addSpacing(28)
        self.napis = etykieta("", "tekst", 11, zawin=True, srodek=True)
        u.addWidget(self.napis)
        u.addSpacing(18)
        self.przycisk = przycisk(t("Zaloguj przez Discord", "Log in with Discord"), self.zaloguj)
        self.przycisk.setStyleSheet("QPushButton{background:#5865F2;color:white;border:none;font-size:12pt;"
                                    "font-weight:bold;padding:10px 24px;} QPushButton:hover{background:#4752c4;}"
                                    "QPushButton:disabled{background:#3a3f7a;color:#c8c8c8;}")
        self.przycisk_anuluj = przycisk(t("Anuluj", "Cancel"), self.przerwij)
        for b in (self.przycisk, self.przycisk_anuluj):
            u.addWidget(b, 0, Qt.AlignCenter)
        self.przycisk_anuluj.hide()
        self.przycisk.hide()
        u.addSpacing(16)
        self.blad = etykieta("", "zle", zawin=True, srodek=True)
        u.addWidget(self.blad)
        u.addSpacing(28)
        u.addWidget(etykieta(t("Nie masz dostępu? Dołącz do serwera Discord SensFit i zaloguj się ponownie.",
                               "No access? Join the SensFit Discord server and log in again."),
                             "szary", 9, zawin=True, srodek=True))
        u.addWidget(link(DISCORD.replace("https://", ""), lambda: webbrowser.open(DISCORD)), 0, Qt.AlignCenter)
        rzad_ = QHBoxLayout()
        rzad_.addStretch(1)
        rzad_.addWidget(srodek, 3)
        rzad_.addStretch(1)
        zew.addLayout(rzad_)
        zew.addStretch(5)
        okno.setCentralWidget(self)
        self.zegar = QTimer(self)
        self.zegar.timeout.connect(self.odbierz)

        if not dostep.skonfigurowany():
            self.pokaz_logowanie(t("Ta kopia SensFit nie ma ustawionego serwera dostępu. "
                                   "Pobierz aktualną wersję od autora.",
                                   "This copy of SensFit has no access server set. "
                                   "Get the current version from the author."))
            self.przycisk.setEnabled(False)
            return
        self.napis.setText(t("Sprawdzam dostęp…", "Checking access…"))
        self.w_tle(dostep.sprawdz_przy_starcie)
        self.zegar.start(200)

    def w_tle(self, praca):
        def watek():
            try:
                self.kolejka.put(("wynik", praca()))
            except dostep.BladDostepu as e:
                self.kolejka.put(("blad", str(e)))
            except dostep.BrakPolaczenia as e:
                self.kolejka.put(("blad", f"{e} " + t("Sprawdź internet i spróbuj ponownie.",
                                                      "Check your internet connection and try again.")))
            except Exception as e:  # do not leave the window in the "waiting" state
                self.kolejka.put(("blad", t("Nieoczekiwany błąd: ", "Unexpected error: ") + str(e)))
        threading.Thread(target=watek, daemon=True).start()

    def odbierz(self):
        while not self.kolejka.empty():
            rodzaj, tresc = self.kolejka.get()
            if rodzaj == "blad":
                self.pokaz_logowanie("", tresc)
            elif isinstance(tresc, tuple):
                stan, dane = tresc
                if stan == "ok":
                    return self.wpusc(dane)
                self.pokaz_logowanie("", dane)
            else:
                return self.wpusc(dostep.odczytaj_bilet(tresc))

    def pokaz_logowanie(self, napis="", blad=""):
        self.napis.setText(napis or t("Zaloguj się kontem Discord, które jest na serwerze Discord SensFit.",
                                      "Log in with the Discord account that is on the SensFit Discord server."))
        self.blad.setText(blad)
        self.przycisk_anuluj.hide()
        self.przycisk.setEnabled(True)
        self.przycisk.show()

    def zaloguj(self):
        self.anuluj = False
        self.blad.setText("")
        self.napis.setText(t("Dokończ logowanie w przeglądarce, która się otworzyła…",
                             "Finish logging in in the browser window that opened…"))
        self.przycisk.hide()
        self.przycisk_anuluj.show()
        self.w_tle(lambda: dostep.zaloguj(lambda: self.anuluj))
        self.zegar.start(200)

    def przerwij(self):
        self.anuluj = True

    def wpusc(self, dane):
        self.zegar.stop()
        self.gdy_wpuszczony(dane or {})


# ---------------------------------------------------------------------- application
class Aplikacja(Rdzen):
    def __init__(self, okno, uzytkownik=None):
        self.okno = okno
        Rdzen.__init__(self, uzytkownik)
        okno.przy_zamknieciu = self.zamknij_program
        self.baner_ukryty = False
        self.pobrany_instalator = None
        self._wyjscie = False
        self.zakladka_ust = "cs"
        self.zbuduj_okno()
        self.przywroc_geometrie()
        QApplication.instance().installEventFilter(self._filtr_klawiszy())
        self.zegar = QTimer(okno)
        self.zegar.timeout.connect(self.odswiez)
        self.zegar.start(500)
        self.sprawdz_aktualizacje()
        QTimer.singleShot(400, self.po_starcie)
        if not self.ust["dpi"]:
            self.pokaz_ustawienia_cs2()
            self.pole_dpi.setFocus()
            self.pokaz_info_ustawien(t("Na start wpisz DPI swojej myszki i kliknij „Zapisz”.",
                                       "To start, enter your mouse DPI and click “Save”."), "uwaga")
        else:
            self.uruchom_analize()

    def przywroc_geometrie(self):
        m = re.fullmatch(r"(\d+)x(\d+)\+(-?\d+)\+(-?\d+)", self.ust.get("okno") or "")
        if not m:
            return
        w, h, x, y = map(int, m.groups())
        ekran = self.okno.screen().availableGeometry()
        if ekran.left() <= x and ekran.top() <= y and x + w <= ekran.right() + 1 and y + h <= ekran.bottom() + 1:
            self.okno.setGeometry(x, y, w, h)

    # ------------------------------------------------------------------ core hooks
    def po(self, ms, funkcja):
        QTimer.singleShot(ms, funkcja)

    def ui_sens(self):
        if hasattr(self, "pole_sens"):
            self.pole_sens.setText(str(self.ust["sens"]))
            self.wypelnij_obraz()
        self.odswiez_naglowek()
        self.odswiez_ocene_obrazu()

    def ui_nagrywanie(self):
        konczy = getattr(self, "_konczy", False)
        self.przycisk_start.setText(self.widok_statusow()["przycisk"])
        self.przycisk_start.setEnabled(not konczy)
        wolne = not (self.nagrywanie or konczy)
        self.check_bez_gsi.setEnabled(wolne)
        self.przycisk_zeruj.setEnabled(wolne)

    def ui_analiza(self):
        self.etykieta_wynik.setText(t("Analizuję sesje…", "Analysing sessions…"))
        ustaw(self.etykieta_wynik, kolor="szary")
        self.pasek_analizy.show()

    def ui_wynik(self, przelacz):
        self.pasek_analizy.hide()
        if getattr(self, "blad_analizy", None):
            self.etykieta_wynik.setText(t("Błąd analizy: ", "Analysis error: ") + self.blad_analizy)
            ustaw(self.etykieta_wynik, kolor="zle")
            return
        self.pokaz_wynik()
        if przelacz:
            self.zakladki.select("res")

    def ui_dziennik(self, lista):
        self.pokaz_dziennik(lista)

    def ui_aktualizacje(self):
        self.odswiez_aktualizacje_widok()

    def ui_otworz_aktualizacje(self):
        self.otworz_aktualizacje()

    def ui_najnowsza(self):
        OknoNajnowszej(self).exec()

    def ui_statusy(self):
        self.odswiez_statusy()

    def ui_folder(self):
        if hasattr(self, "etykieta_folder"):
            self.odswiez_folder()

    def ui_pokaz_ustawienia_cs2(self):
        self.pokaz_ustawienia_cs2()

    def ui_skrot(self):
        self.klik_skrotu()

    def komunikat(self, tekst, rodzaj="info", przyciski=None, rodzic=None):
        return Komunikat(self, tekst, rodzaj, przyciski, rodzic).wynik

    def pytaj(self, tekst, rodzic=None, anuluj=False):
        return self.komunikat(tekst, "uwaga", [(t("Tak", "Yes"), True), (t("Nie", "No"), False)]
                              + ([(t("Anuluj", "Cancel"), None)] if anuluj else []), rodzic)

    def start_stop(self, bez_gsi=None):
        Rdzen.start_stop(self, self.check_bez_gsi.isChecked() if bez_gsi is None else bez_gsi)

    def zamknij_program(self):
        if self._wyjscie:
            return True
        if not self.pozwol_zamknac():
            return False
        if not (self.okno.isMaximized() or self.okno.isMinimized() or self.okno.isFullScreen()):
            g = self.okno.geometry()
            self.ust["okno"] = f"{g.width()}x{g.height()}+{g.x()}+{g.y()}"
            self.zapisz_cicho()
        return True

    def zakoncz(self):
        """Close without asking (after logging out or before installing an update)."""
        self._wyjscie = True
        self.okno.close()

    def odswiez(self):
        try:
            self.tik()
        except Exception:
            slad = traceback.format_exc()
            if slad != getattr(self, "_ostatni_blad", None):
                self._ostatni_blad = slad
                zapisz_blad(slad, pokaz=False)

    # ------------------------------------------------------------------ building the window
    def zbuduj_okno(self, aktywna="rec"):
        glowny = QWidget()
        glowny.setObjectName("tlo")
        cala = uklad(glowny, True)

        menu, mu = ramka("menu", marg=(8, 22, 8, 16))
        menu.setFixedWidth(216)
        cala.addWidget(menu)
        logo = QLabel()
        logo.setPixmap(QPixmap(sciezka_zasobu("ikona_48.png")))
        mu.addWidget(rzad(logo, etykieta("SensFit", "mocny", 17, True), None, odstep=10))
        mu.addSpacing(20)
        menu_poz = QVBoxLayout()
        menu_poz.setSpacing(2)
        mu.addLayout(menu_poz)
        mu.addStretch(1)
        self.przycisk_akt = przycisk("", self.klik_aktualizuj)
        mu.addWidget(self.przycisk_akt)
        mu.addSpacing(12)
        self.kropka_menu = etykieta("●", "uwaga")
        self.tekst_menu = etykieta("", "tekst", 9)
        mu.addWidget(rzad(self.kropka_menu, self.tekst_menu, None, odstep=6))
        mu.addWidget(etykieta(f"v{WERSJA}", "szary", 9))

        prawa = QWidget()
        pu = uklad(prawa, marg=(24, 18, 10, 16), odstep=0)
        cala.addWidget(prawa, 1)
        self.tytul_strony = etykieta("", "mocny", 18, True)
        self.naglowek = QLabel()
        self.naglowek.setObjectName("naglowek")
        self.naglowek.setFont(czcionka(9, mono=True))
        self.przycisk_motywu = przycisk("☀" if MOTYW == "ciemny" else "☾",
                                        lambda: self.zmien_motyw("jasny" if MOTYW == "ciemny" else "ciemny"))
        self.przycisk_motywu.setObjectName("motyw")
        gora = rzad(self.tytul_strony, None, self.naglowek, self.przycisk_motywu, odstep=10)
        gora.layout().setContentsMargins(0, 0, 14, 0)
        pu.addWidget(gora)
        self.odswiez_naglowek()

        self.baner, bu = ramka("baner", True, (14, 8, 14, 8), 8)
        self.baner_tekst = etykieta("", gruba=True)
        bu.addWidget(self.baner_tekst, 1)
        bu.addWidget(przycisk(t("Aktualizuj", "Update"), self.otworz_aktualizacje, akcent=True))
        bu.addWidget(przycisk(t("Później", "Later"), self.ukryj_baner))
        pu.addSpacing(12)
        pu.addWidget(self.baner)
        self.baner.hide()
        pu.addSpacing(14)

        stos = QStackedWidget()
        pu.addWidget(stos, 1)
        self.zakladki = Zakladki(menu_poz, stos, self.po_zmianie_zakladki)
        for klucz, nazwa, budowa in (
                ("rec", t("Nagrywanie", "Recording"), self.zbuduj_nagrywanie),
                ("res", t("Wyniki", "Results"), self.zbuduj_wyniki),
                ("maps", t("Mapy treningowe", "Training maps"), self.zbuduj_mapy),
                ("log", t("Dziennik ustawień", "Settings log"), self.zbuduj_dziennik),
                ("set", t("Ustawienia", "Settings"), self.zbuduj_ustawienia),
                ("help", t("Pomoc", "Help"), self.zbuduj_pomoc)):
            strona, u = strona_przewijana()
            budowa(u)
            u.addStretch(1)
            self.zakladki.add(klucz, strona, nazwa)
        self.okno.setCentralWidget(glowny)
        self.zakladki.select(aktywna)
        self.odswiez_aktualizacje_widok()
        self.odswiez_statusy()

    def przebuduj(self):
        """New language: the window is rebuilt, recording and results stay."""
        aktywna = self.zakladki.aktywna or "rec"
        zakladka_ust = self.zakladka_ust
        bez_gsi = self.check_bez_gsi.isChecked()
        self.zbuduj_okno(aktywna)  # setCentralWidget deletes the old widget
        if zakladka_ust == "app":
            self.przelacz_ustawienia("app")
        self.check_bez_gsi.setChecked(bez_gsi)
        self.ui_nagrywanie()
        if self.ostatni:
            self.pokaz_wynik()
        elif self.ust["sens"] and self.ust["dpi"]:
            self.uruchom_analize()

    def po_zmianie_zakladki(self, klucz, nazwa):
        self.tytul_strony.setText(nazwa)
        if klucz == "log":
            self.odswiez_dziennik()

    # ------------------------------------------------------------------ Recording tab
    def zbuduj_nagrywanie(self, u):
        k1, c = karta(20, 16)
        u.addWidget(k1)
        pasek, pu = ramka("pasek2", True, (10, 8, 10, 8), 10)
        self.chip_skrotu = QLabel()
        self.chip_skrotu.setObjectName("chip")
        self.chip_skrotu.setFont(czcionka(9, True, True))
        self.etykieta_skrotu = etykieta("", rozmiar=9, zawin=True)
        pu.addWidget(self.chip_skrotu)
        pu.addWidget(self.etykieta_skrotu, 1)
        c.addWidget(pasek)
        c.addSpacing(16)
        c.addWidget(nadtytul(t("Jak nagrać sesję", "How to record a session")))
        c.addSpacing(8)
        kroki = QHBoxLayout()
        kroki.setSpacing(12)
        for i, tekst in enumerate(wsp.kroki_nagrywania()):
            krok, ku = ramka("pole", marg=(12, 10, 12, 12), odstep=4)
            ku.addWidget(etykieta(t(f"KROK 0{i + 1}", f"STEP 0{i + 1}"), "akcent_tekst", 8, True, True))
            ku.addWidget(etykieta(tekst, rozmiar=9, zawin=True))
            ku.addStretch(1)
            kroki.addWidget(krok, 1)
        c.addLayout(kroki)

        k2, s = karta(22, 18)
        u.addWidget(k2)
        self.etykieta_stan = etykieta("", "mocny", 20, True)
        self.chip_stanu = QLabel()
        self.chip_stanu.setObjectName("chip")
        self.chip_stanu.setFont(czcionka(9, True, True))
        g = rzad(self.etykieta_stan, None, self.chip_stanu)
        s.addWidget(g)
        self.etykieta_powod = etykieta("", "szary", zawin=True)
        s.addWidget(self.etykieta_powod)
        s.addSpacing(14)
        liczniki = QHBoxLayout()
        liczniki.setSpacing(12)
        self.licznik_czas = self.licznik(liczniki, t("czas gry", "play time"), t("cel: 20-30 min", "goal: 20-30 min"))
        self.licznik_strzaly = self.licznik(liczniki, t("kliknięcia", "clicks"), t("lewy przycisk", "left button"))
        self.licznik_zabojstw = self.licznik(liczniki, t("zabójstwa (GSI)", "kills (GSI)"), t("z CS2", "from CS2"))
        self.licznik_flickow = self.licznik(liczniki, t("flicki", "flicks"), t("cel do zalecenia", "goal for advice"), True)
        s.addLayout(liczniki)
        s.addSpacing(16)
        self.przycisk_start = przycisk(t("Rozpocznij nagrywanie", "Start recording"), self.start_stop, True, True)
        self.przycisk_zeruj = przycisk(t("↻ Zeruj liczniki", "↻ Reset counters"), self.zeruj_liczniki)
        self.przycisk_zeruj.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Expanding)
        s.addWidget(rzad(self.przycisk_start, self.przycisk_zeruj, None, odstep=10))
        s.addSpacing(14)
        self.check_bez_gsi = QCheckBox(
            t("Nagrywaj bez połączenia z CS2 (awaryjnie - nagrywa też menu i inne programy, mniej dokładne)",
              "Record without a CS2 connection (fallback - also records menus and other apps, less accurate)"))
        s.addWidget(self.check_bez_gsi)

        k3, kp = karta(20, 16, odstep=8)
        u.addWidget(k3)
        self.kontrola_suma = etykieta("", rozmiar=9, gruba=True, mono=True)
        kp.addWidget(rzad(etykieta(t("KONTROLA PRZED STARTEM", "PRE-START CHECK"), "mocny", 9, True), None,
                          self.kontrola_suma))
        kp.addSpacing(2)
        self.status_mysz = self.wiersz_statusu(kp, t("Odczyt myszy", "Mouse input"), "RAW INPUT" if sys.platform == "win32" else "EVDEV")
        self.status_gsi = self.wiersz_statusu(kp, t("Plik integracji GSI", "GSI integration file"), "GSI")
        self.status_cs2 = self.wiersz_statusu(kp, t("Połączenie z CS2", "CS2 connection"), "CS2")
        self.odswiez_skrot()

    def wiersz_statusu(self, u, tytul, kod):
        f, fu = ramka("pole", True, (12, 10, 12, 10), 10)
        znak = QLabel("!")
        znak.setFixedSize(22, 22)
        znak.setAlignment(Qt.AlignCenter)
        znak.setProperty("znak", "uwaga")
        fu.addWidget(znak, 0, Qt.AlignTop)
        srodek = QWidget()
        su = uklad(srodek, odstep=2)
        stan = etykieta("", rozmiar=9, gruba=True, mono=True)
        su.addWidget(rzad(etykieta(tytul + ":", "mocny", gruba=True), stan, None))
        opis = etykieta("", "szary", 9, zawin=True)
        su.addWidget(opis)
        fu.addWidget(srodek, 1)
        fu.addWidget(etykieta(kod, "szary", 8, mono=True), 0, Qt.AlignTop)
        u.addWidget(f)
        return znak, stan, opis

    def ustaw_status(self, wiersz, ok, stan, opis=""):
        kolor = {True: "ok", False: "zle", None: "uwaga"}[ok]
        znak, et_stan, et_opis = wiersz
        tekst = {True: "✓", False: "✕", None: "!"}[ok]
        if znak.text() != tekst or et_stan.text() != f"[{stan}]" or et_opis.text() != opis:
            znak.setText(tekst)
            ustaw(znak, znak=kolor)
            et_stan.setText(f"[{stan}]")
            ustaw(et_stan, kolor=kolor)
            et_opis.setText(opis)

    def licznik(self, u, podpis, pod, akcent=False):
        f, fu = ramka("pole", marg=(14, 12, 14, 12), odstep=4)
        fu.addWidget(etykieta(podpis.upper(), "szary", 8, True))
        fu.addSpacing(6)
        wartosc = etykieta("0", "mocny", 18, True, True)
        fu.addWidget(wartosc)
        fu.addWidget(etykieta(pod, "akcent_tekst" if akcent else "szary", 8, akcent, True))
        u.addWidget(f, 1)
        return wartosc

    # ------------------------------------------------------------------ Results tab
    def zbuduj_wyniki(self, u):
        gora = QHBoxLayout()
        gora.setSpacing(14)
        u.addLayout(gora)
        kz, h = karta(22, 16)
        gora.addWidget(kz, 1)
        ko, oc = karta(18, 14)
        gora.addWidget(ko)
        oc.addWidget(nadtytul(t("Ocena celowania", "Aim score")), 0, Qt.AlignHCenter)
        self.pierscien = Pierscien()
        oc.addWidget(self.pierscien, 0, Qt.AlignHCenter)
        self.ocena_pod = etykieta("", "szary", 9, mono=True, srodek=True)
        oc.addWidget(self.ocena_pod)
        oc.addStretch(1)

        self.znacznik_wyniku = znacznik("")
        self.znacznik_wyniku.hide()
        h.addWidget(rzad(nadtytul(t("Zalecenie", "Recommendation"), True), self.znacznik_wyniku, None, odstep=10))
        h.addSpacing(4)
        self.etykieta_wynik = etykieta(t("Brak wyników - nagraj pierwszą sesję.", "No results yet - record your first session."),
                                       rozmiar=17, gruba=True, zawin=True)
        h.addWidget(self.etykieta_wynik)
        self.pasek_analizy = QProgressBar()
        self.pasek_analizy.setRange(0, 0)
        self.pasek_analizy.setTextVisible(False)
        self.pasek_analizy.setFixedWidth(240)
        self.pasek_analizy.hide()
        h.addWidget(self.pasek_analizy)
        self.liczba_stara = etykieta("", "stara", 28, True)
        self.liczba_nowa = etykieta("", "mocny", 38, True)
        self.liczba_zmiana = etykieta("", "akcent_tekst", 16, True)
        self.liczby = rzad(self.liczba_stara, etykieta("→", "akcent_tekst", 22, True), self.liczba_nowa,
                           self.liczba_zmiana, None, odstep=14)
        self.liczby.hide()
        h.addWidget(self.liczby)
        h.addSpacing(6)
        self.etykieta_wynik_pod = etykieta("", "szary", zawin=True)
        h.addWidget(self.etykieta_wynik_pod)
        h.addSpacing(10)
        self.pewnosc = QWidget()
        pu = uklad(self.pewnosc, odstep=5)
        self.pewnosc_poziom = etykieta("", rozmiar=9, gruba=True, mono=True)
        pu.addWidget(rzad(etykieta(t("Pewność zalecenia", "Recommendation confidence"), "szary", 9), None,
                          self.pewnosc_poziom))
        self.pewnosc_pasek = PasekPewnosci()
        pu.addWidget(self.pewnosc_pasek)
        self.pewnosc_powody = etykieta("", "szary", 9, zawin=True)
        pu.addWidget(self.pewnosc_powody)
        self.pewnosc.hide()
        h.addWidget(self.pewnosc)
        h.addSpacing(12)
        h.addWidget(linia())
        h.addSpacing(12)
        self.przycisk_kopiuj = przycisk(t("Kopiuj komendę do konsoli CS2", "Copy command for the CS2 console"),
                                        self.kopiuj_komende, akcent=True)
        self.przycisk_eksport = przycisk(t("Eksportuj raport", "Export report"), self.otworz_eksport)
        self.przycisk_kopiuj.setEnabled(False)
        self.przycisk_eksport.setEnabled(False)
        h.addWidget(rzad(self.przycisk_kopiuj, self.przycisk_eksport, None))
        h.addStretch(1)

        u.addSpacing(4)
        u.addWidget(rzad(nadtytul(t("Co poprawić", "What to improve")), None,
                         etykieta(t("Ćwiczenia niezależne od czułości", "Practice that does not depend on sensitivity"),
                                  "szary", 9)))
        self.porady = QGridLayout()
        self.porady.setSpacing(14)
        self.porady.setColumnStretch(0, 1)
        self.porady.setColumnStretch(1, 1)
        u.addLayout(self.porady)

        kw, w = karta(18, 12)
        u.addWidget(kw)
        self.wykres_najlepsza = etykieta("", "akcent_tekst", 9, True, True)
        w.addWidget(rzad(nadtytul(t("Ocena a czułość", "Score vs sensitivity")), None, self.wykres_najlepsza))
        w.addSpacing(10)
        self.wykres = Wykres(self.wykres_najlepsza)
        w.addWidget(self.wykres)
        w.addSpacing(12)
        w.addWidget(linia())
        w.addSpacing(10)
        w.addWidget(rzad(None, przycisk(t("Analizuj ponownie", "Analyse again"), self.uruchom_analize),
                         przycisk(t("Lista sesji…", "Session list…"), lambda: OknoSesji(self).exec()),
                         przycisk(t("Usuń sesje z tej czułości", "Delete sessions for this sensitivity"), self.usun_sesje)))

        self.karta_szczegolow = Rozwijana(t("Szczegóły analizy", "Analysis details"),
                                          t("Liczby, z których wynika zalecenie", "The numbers behind the recommendation"))
        u.addWidget(self.karta_szczegolow)
        self.szczegoly = self.karta_szczegolow.uklad

    def zeruj_karty(self):
        self.liczby.hide()
        self.pewnosc.hide()
        self.znacznik_wyniku.hide()
        self.pierscien.ustaw(None)
        self.ocena_pod.setText("")
        self.wykres.ustaw([])
        wyczysc(self.porady)
        wyczysc(self.szczegoly)

    def pokaz_porady(self, porady, pusto=None):
        if not porady:
            k, w = karta(16, 12)
            w.addWidget(etykieta(pusto or t("Nie widać wyraźnych problemów. Tak trzymaj.", "No clear problems. Keep it up."),
                                 "szary" if pusto else "tekst", zawin=True))
            self.porady.addWidget(k, 0, 0, 1, 2)
            return
        for i, (_nr, tytul, co, jak, mapa) in enumerate(porady):
            k, w = karta(18, 14, odstep=4)
            self.porady.addWidget(k, i // 2, i % 2)
            g = QHBoxLayout()
            g.setSpacing(6)
            g.addWidget(etykieta(f"{i + 1}.", "akcent_tekst", 11, True), 0, Qt.AlignTop)
            g.addWidget(etykieta(tytul, "mocny", 11, True, zawin=True), 1)
            w.addLayout(g)
            w.addSpacing(2)
            w.addWidget(etykieta(co, "akcent_tekst", 9, True, zawin=True))
            w.addWidget(etykieta(jak, "szary", 9, zawin=True))
            w.addStretch(1)
            if mapa:
                w.addSpacing(8)
                w.addWidget(linia())
                w.addSpacing(4)
                w.addWidget(rzad(etykieta(t("Polecana mapa z warsztatu:", "Recommended Workshop map:"), "szary", 9), None,
                                 link(mapa + " ↗", lambda: self.zakladki.select("maps"))))

    def szczegol(self, tekst, styl=None):
        if styl == "h":
            if self.szczegoly.count():
                self.szczegoly.addSpacing(8)
            self.szczegoly.addWidget(etykieta(tekst, "akcent_tekst", 10, True, zawin=True))
            return
        self.szczegoly.addWidget(etykieta(tekst, "szary" if styl == "szary" else "tekst", 9, mono=styl == "mono", zawin=True))

    def pokaz_wynik(self):
        v = self.widok_wyniku()
        self.zeruj_karty()
        tekst, kolor = v["tytul"]
        self.etykieta_wynik.setText(tekst)
        ustaw(self.etykieta_wynik, kolor=kolor)
        if v["znacznik"]:
            tekst, kolor = v["znacznik"]
            self.znacznik_wyniku.setText(tekst)
            ustaw(self.znacznik_wyniku, znacznik=kolor)
            self.znacznik_wyniku.show()
        if v["liczby"]:
            stara, nowa, zmiana = v["liczby"]
            self.liczba_stara.setText(stara)
            self.liczba_nowa.setText(nowa)
            self.liczba_zmiana.setText(zmiana)
            self.liczby.show()
        self.etykieta_wynik_pod.setText(v["pod"])
        self.przycisk_kopiuj.setEnabled(bool(self.komenda))
        self.przycisk_eksport.setEnabled(bool(v["eksport"]))
        if v["pewnosc"]:
            p = v["pewnosc"]
            self.pewnosc_pasek.poziom = p["kod"]
            self.pewnosc_poziom.setText(p["poziom"])
            ustaw(self.pewnosc_poziom, kolor=p["kolor"])
            self.pewnosc_powody.setText(p["powody"])
            self.pewnosc.show()
            self.pewnosc_pasek.update()
        if v["ocena"] is not None:
            self.pierscien.ustaw(v["ocena"])
            self.ocena_pod.setText(v["ocena_pod"])
            self.wykres.ustaw(v["wykres"])
        self.pokaz_porady(v["porady"], v["porady_pusto"])
        for tekst, styl in v["szczegoly"]:
            self.szczegol(tekst, styl)
        self.odswiez_mapy()

    # ------------------------------------------------------------------ Maps tab
    def zbuduj_mapy(self, u):
        u.addWidget(etykieta(t("Mapy z warsztatu Steam dopasowane do wniosków z Twojego raportu.",
                               "Steam Workshop maps matched to the findings in your report."), "szary", zawin=True))
        self.mapy_lista = QVBoxLayout()
        self.mapy_lista.setSpacing(10)
        u.addLayout(self.mapy_lista)
        k, w = karta(18, 12)
        w.addWidget(etykieta("ⓘ  " + wsp.info_map(), "szary", 9, zawin=True))
        u.addWidget(k)
        self.odswiez_mapy()

    def odswiez_mapy(self):
        if not hasattr(self, "mapy_lista"):
            return
        wyczysc(self.mapy_lista)
        for mapa, tytuly in self.widok_map():
            k, w = karta(20, 14, poziomy=True, odstep=16)
            if tytuly:  # recommended: accent bar on the left
                pasek = QFrame()
                pasek.setObjectName("akcent_pasek")
                pasek.setFixedWidth(3)
                w.setContentsMargins(0, 14, 20, 14)
                w.addWidget(pasek)
            lewa = QWidget()
            lu = uklad(lewa, odstep=6)
            naz = [etykieta(mapa["nazwa"], "mocny", 12, True), znacznik(t("WARSZTAT STEAM", "STEAM WORKSHOP"))]
            if tytuly:
                naz.append(znacznik(t("REKOMENDACJA", "RECOMMENDED"), "akcent_tekst"))
            lu.addWidget(rzad(*naz, None))
            lu.addWidget(etykieta(mapa["opis"], rozmiar=9, zawin=True))
            if tytuly:
                lu.addSpacing(2)
                z = znacznik("✦ " + t("Dopasowane do raportu: ", "Matched to your report: ") + ", ".join(tytuly),
                             "akcent_tekst")
                lu.addWidget(rzad(z, None))  # badge in a frame without wrapping, Qt gets the height of a wrapped frame wrong
            w.addWidget(lewa, 1)
            w.addWidget(przycisk(t("Otwórz w warsztacie ↗", "Open in Workshop ↗"),
                                 lambda m=mapa: webbrowser.open(mapy.adres(m))), 0, Qt.AlignTop)
            self.mapy_lista.addWidget(k)

    # ------------------------------------------------------------------ Log tab
    def zbuduj_dziennik(self, u):
        u.addWidget(etykieta(t("SensFit zapisuje każdą zmianę czułości i DPI. Dzięki temu każda sesja jest przypisana "
                               "do konkretnych ustawień.",
                               "SensFit records every change of sensitivity and DPI, so every session belongs to an "
                               "exact setting."), "szary", zawin=True))
        self.dziennik_wiersze = QVBoxLayout()
        self.dziennik_wiersze.setSpacing(12)
        self.dziennik_wiersze.addWidget(etykieta(t("Wczytuję…", "Loading…"), "szary"))
        u.addLayout(self.dziennik_wiersze)
        jak = Rozwijana(t("Jak SensFit wykrywa zmiany?", "How does SensFit detect changes?"))
        jak.uklad.addWidget(etykieta(wsp.jak_wykrywa_zmiany(), "szary", 9, zawin=True))
        u.addWidget(jak)

    def pokaz_dziennik(self, lista):
        u = self.dziennik_wiersze
        wyczysc(u)
        if not lista:
            u.addWidget(etykieta(t("Brak wpisów. Pierwszy pojawi się po zapisaniu DPI i czułości.",
                                   "No entries yet. The first one appears after you save your DPI and sensitivity."), "szary"))
            return
        sens, dpi = self.ust["sens"], self.ust["dpi"]
        k, s = karta(20, 12, odstep=4)
        if sens and dpi:
            s.addWidget(etykieta("●  " + t("Bieżące ustawienia: ", "Current settings: ") + f"{sens:g} @ {dpi} DPI   "
                                 f"(eDPI {kfg.edpi(sens, dpi):.0f}, {kfg.cm_na_360(sens, dpi):.1f} cm/360°)",
                                 "mocny", 9, mono=True))
        s.addWidget(etykieta(t(f"Ostatnie zmiany: {len(lista)}", f"Recent changes: {len(lista)}"), "szary", 9, mono=True))
        u.addWidget(k)
        for i, (wpis, liczba, ocena) in enumerate(lista):
            k, w = karta(20, 14, odstep=0)
            gora = []
            if i == 0:
                gora.append(znacznik(t("BIEŻĄCE USTAWIENIE", "CURRENT SETTING"), "akcent_tekst"))
            gora.append(etykieta(dziennik.tytul(wpis), "mocny", 13, True, True))
            p = wpis.get("poprzedni")
            if p and p["sens"] != wpis["sens"] and p["dpi"] == wpis["dpi"]:
                r = wpis["sens"] - p["sens"]
                gora.append(znacznik(f"{r:+.2f} " + (t("(szybciej)", "(faster)") if r > 0 else t("(wolniej)", "(slower)")),
                                     "uwaga" if r > 0 else "ok"))
            gora.append(None)
            if i == 0:
                gora.append(przycisk(t("Sesje…", "Sessions…"), lambda: OknoSesji(self).exec()))
            elif wpis["dpi"] == dpi:
                gora.append(przycisk(t("Kopiuj komendę", "Copy command"),
                                     lambda s_=wpis["sens"]: self.kopiuj_tekst(f"sensitivity {s_:g}")))
            w.addWidget(rzad(*gora, odstep=10))
            try:
                kiedy = datetime.fromisoformat(wpis["czas"]).strftime("%d.%m.%Y, %H:%M")
            except ValueError:
                kiedy = wpis["czas"]
            w.addSpacing(6)
            w.addWidget(etykieta(f"◷ {kiedy}  ·  eDPI {kfg.edpi(wpis['sens'], wpis['dpi']):.0f}  ·  "
                                 f"{kfg.cm_na_360(wpis['sens'], wpis['dpi']):.1f} cm/360°", "szary", 9, mono=True))
            opis = dziennik.opis(wpis)
            if opis:
                w.addSpacing(2)
                w.addWidget(etykieta(opis, "szary", 9, zawin=True))
            w.addSpacing(12)
            w.addWidget(linia())
            w.addSpacing(10)
            pl = [znacznik(dziennik.liczba_sesji_tekst(liczba), "mocny")]
            if ocena is not None:
                pl.append(znacznik(t(f"Ocena: {ocena}/100", f"Score: {ocena}/100"), "akcent_tekst"))
            zrodlo = wsp.zrodlo_wpisu(wpis)
            if zrodlo:
                pl.append(znacznik("● " + zrodlo, "ok"))
            w.addWidget(rzad(*pl, None, odstep=6))
            u.addWidget(k)

    # ------------------------------------------------------------------ Settings tab
    def zbuduj_ustawienia(self, u):
        self.przelacznik_ust = Przelacznik([("cs", t("Ustawienia CS2", "CS2 settings")),
                                            ("app", t("Ustawienia aplikacji", "App settings"))], "cs",
                                           self.przelacz_ustawienia)
        u.addWidget(self.przelacznik_ust)
        self.ust_cs, cu = QWidget(), None
        cu = uklad(self.ust_cs, odstep=14)
        self.ust_app = QWidget()
        au = uklad(self.ust_app, odstep=14)
        u.addWidget(self.ust_cs)
        u.addWidget(self.ust_app)
        self.ust_app.hide()
        self.zbuduj_ustawienia_cs2(cu)
        self.zbuduj_ustawienia_aplikacji(au)

    def przelacz_ustawienia(self, klucz):
        self.zakladka_ust = klucz
        self.przelacznik_ust.wybierz(klucz)
        self.ust_cs.setVisible(klucz == "cs")
        self.ust_app.setVisible(klucz == "app")

    def pokaz_ustawienia_cs2(self):
        self.zakladki.select("set")
        self.przelacz_ustawienia("cs")

    def sekcja(self, u, tytul, podtytul="", prawa=None):
        """A card with a header bar (AKCENT and a grey description). Returns the layout for rows."""
        k, w = karta(20, 6)
        u.addWidget(k)
        el = [etykieta(tytul.upper(), "akcent_tekst", 9, True)]
        if podtytul:
            el.append(etykieta(podtytul, "szary", 9))
        g = rzad(*el, None, *([prawa] if prawa else []), odstep=12)
        g.layout().setContentsMargins(0, 8, 0, 8)
        w.addWidget(g)
        w.addWidget(linia())
        return w

    def wiersz_formularza(self, u, tytul, opis="", znak=None):
        """A row: title and description on the left, controls on the right. Returns (frame, left layout, right layout, badge)."""
        f, fu = ramka("wiersz", True, (0, 14, 0, 14), 16)
        if u.count() <= 2:  # first row under the card header, without a line
            f.setProperty("pierwszy", True)
        lewa = QWidget()
        lu = uklad(lewa, odstep=2)
        z = znacznik(*znak) if znak else None
        lu.addWidget(rzad(etykieta(tytul, "mocny", gruba=True), *([z] if z else []), None))
        if opis:
            lu.addWidget(etykieta(opis, "szary", 9, zawin=True))
        fu.addWidget(lewa, 1)
        prawa = QHBoxLayout()
        prawa.setSpacing(8)
        fu.addLayout(prawa)
        u.addWidget(f)
        return f, lu, prawa, z

    def zbuduj_ustawienia_cs2(self, u):
        s = self.sekcja(u, t("Parametry czułości i obrazu", "Sensitivity and picture"),
                        t("Mysz, czułość i rozdzielczość w grze", "Mouse, sensitivity and in-game resolution"),
                        etykieta("cs2_user_convars.vcfg", "szary", 8, mono=True))
        _f, _l, p, _z = self.wiersz_formularza(s, t("DPI myszki", "Mouse DPI"),
                                               t("Z programu producenta myszki (G Hub, Synapse, SteelSeries GG…). "
                                                 "Program nie odczyta go sam.",
                                                 "From the mouse software (G Hub, Synapse, SteelSeries GG…). "
                                                 "The app cannot read it by itself."))
        self.pole_dpi = QLineEdit()
        self.pole_dpi.setFixedWidth(130)
        self.pole_dpi.setFont(czcionka(10, True, True))
        self.pole_dpi.setAlignment(Qt.AlignRight)
        p.addWidget(etykieta("DPI", "szary", 8, mono=True))
        p.addWidget(self.pole_dpi)

        _f, _l, p, _z = self.wiersz_formularza(s, t("Czułość w CS2", "CS2 sensitivity"),
                                               t("Wartość sensitivity z plików CS2 albo z konsoli gry.",
                                                 "The sensitivity value from the CS2 files or the game console."))
        self.pole_sens = QLineEdit()
        self.pole_sens.setFixedWidth(100)
        self.pole_sens.setFont(czcionka(10, True, True))
        self.pole_sens.setAlignment(Qt.AlignRight)
        p.addWidget(etykieta("sens", "szary", 8, mono=True))
        p.addWidget(self.pole_sens)
        p.addWidget(przycisk(t("↻ Odczytaj z CS2", "↻ Read from CS2"), self.odczytaj_sens))

        _f, _l, p, _z = self.wiersz_formularza(s, t("Proporcje ekranu", "Aspect ratio"),
                                               t("Format obrazu w grze (ustawienie wideo CS2).",
                                                 "The game picture format (CS2 video setting)."))
        self.pole_proporcje = QComboBox()
        self.pole_proporcje.addItems(rozdz.PROPORCJE)
        self.pole_proporcje.setFixedWidth(120)
        self.pole_proporcje.activated.connect(lambda _i: self.po_zmianie_proporcji())
        p.addWidget(self.pole_proporcje)

        self.wiersz_skalowania, _l, p, _z = self.wiersz_formularza(
            s, t("Skalowanie obrazu", "Picture scaling"),
            t("Gdy proporcje gry różnią się od monitora.", "When the game aspect ratio differs from the monitor."))
        self.pole_skalowanie = Przelacznik([("rozciagniete", t("Rozciągnięty", "Stretched")),
                                            ("paski", t("Czarne paski", "Black bars"))],
                                           "paski" if self.ust.get("skalowanie") == "paski" else "rozciagniete")
        p.addWidget(self.pole_skalowanie)

        _f, _l, p, _z = self.wiersz_formularza(s, t("Rozdzielczość w CS2", "CS2 resolution"),
                                               t("Wykryty monitor: ", "Detected monitor: ")
                                               + (self.ust.get("monitor") or "?").replace("x", "×")
                                               + t(" (z Windows)", " (from Windows)"))
        self.pole_wlasna = QLineEdit()
        self.pole_wlasna.setFixedWidth(120)
        self.pole_wlasna.hide()
        self.pole_rozdz = QComboBox()
        self.pole_rozdz.setFixedWidth(140)
        self.pole_rozdz.activated.connect(lambda _i: self.po_zmianie_rozdz(True))
        p.addWidget(self.pole_wlasna)
        p.addWidget(self.pole_rozdz)
        p.addWidget(przycisk(t("↻ Odczytaj z CS2", "↻ Read from CS2"), self.odczytaj_rozdz))
        for pole, klucz in ((self.pole_dpi, "dpi"), (self.pole_sens, "sens")):
            if self.ust.get(klucz):
                pole.setText(str(self.ust[klucz]))
        self.wypelnij_obraz()
        self.info_obrazu = etykieta("", "szary", 9, mono=True, zawin=True)
        s.addWidget(self.info_obrazu)
        s.addSpacing(10)
        self.odswiez_ocene_obrazu()

        self.znacznik_gsi = znacznik("")
        g = self.sekcja(u, t("Integracja GSI i ścieżka gry", "GSI integration and game path"), "Game State Integration",
                        self.znacznik_gsi)
        _f, lu, p, _z = self.wiersz_formularza(g, t("Folder gry CS2 (cfg)", "CS2 game folder (cfg)"))
        self.etykieta_folder = etykieta("", "szary", 9, mono=True, zawin=True)
        lu.addWidget(self.etykieta_folder)
        p.addWidget(przycisk(t("Wybierz folder CS2…", "Choose CS2 folder…"), self.wybierz_folder))
        _f, lu, p, _z = self.wiersz_formularza(g, "gamestate_integration_sensfit.cfg",
                                               t("Dzięki niemu CS2 przesyła informacje o śmierciach, rundach i używanej broni.",
                                                 "With it, CS2 sends information about deaths, rounds and the weapon in use."))
        self.etykieta_plik_gsi = etykieta("", "szary", 9, mono=True, zawin=True)
        self.etykieta_wartosci_cs2 = etykieta("", "szary", 9, mono=True, zawin=True)
        lu.addWidget(self.etykieta_plik_gsi)
        lu.addWidget(self.etykieta_wartosci_cs2)
        self.przycisk_gsi = przycisk("", self.instaluj_gsi)
        p.addWidget(self.przycisk_gsi)

        k, d = karta(20, 12, poziomy=True, odstep=16)
        self.info_ustawien = etykieta("ⓘ  " + t("Zmiany ustawień CS2 wymagają zapisania.",
                                                "CS2 setting changes need to be saved."), "szary", 9, zawin=True)
        d.addWidget(self.info_ustawien, 1)
        d.addWidget(przycisk(t("Zapisz ustawienia", "Save settings"), self.zapisz_ustawienia, akcent=True))
        u.addWidget(k)
        self.odswiez_folder()

    def wypelnij_obraz(self):
        if not hasattr(self, "pole_proporcje"):
            return
        prop = self.ust.get("proporcje") if self.ust.get("proporcje") in rozdz.PROPORCJE else "16:9"
        self.pole_proporcje.setCurrentText(prop)
        self.ustaw_liste_rozdz(prop, self.ust.get("rozdzielczosc"))
        self.pokaz_skalowanie()

    def ustaw_liste_rozdz(self, prop, wybrana=None):
        lista = rozdz.rozdzielczosci_dla(prop)
        self.pole_rozdz.clear()
        self.pole_rozdz.addItems(lista + [t("Niestandardowa", "Custom")])
        self.pole_wlasna.clear()
        if wybrana in lista:
            self.pole_rozdz.setCurrentText(wybrana)
        elif wybrana:
            self.pole_rozdz.setCurrentText(t("Niestandardowa", "Custom"))
            self.pole_wlasna.setText(wybrana)
        else:
            domyslna = next((r for r in lista if r.startswith("1920x")), None) or \
                next((r for r in lista if r.endswith("x1080")), None) or lista[0]
            self.pole_rozdz.setCurrentText(domyslna)
        self.po_zmianie_rozdz()

    def po_zmianie_proporcji(self):
        self.ustaw_liste_rozdz(self.pole_proporcje.currentText())
        self.pokaz_skalowanie()

    def po_zmianie_rozdz(self, fokus=False):
        wlasna = self.pole_rozdz.currentText() == t("Niestandardowa", "Custom")
        self.pole_wlasna.setVisible(wlasna)
        if wlasna and fokus:
            self.pole_wlasna.setFocus()

    def pokaz_skalowanie(self):
        self.wiersz_skalowania.setVisible(self.pole_proporcje.currentText() != self.proporcje_monitora())

    def wybrana_rozdz(self):
        if self.pole_rozdz.currentText() == t("Niestandardowa", "Custom"):
            return rozdz.parsuj(self.pole_wlasna.text())
        return rozdz.parsuj(self.pole_rozdz.currentText())

    def zbuduj_ustawienia_aplikacji(self, u):
        s = self.sekcja(u, t("Preferencje programu", "App preferences"), t("Wygląd, aktualizacje i dane", "Look, updates and data"),
                        etykieta("ustawienia.json", "szary", 8, mono=True))
        _f, _l, p, _z = self.wiersz_formularza(s, t("Język interfejsu", "Interface language"),
                                               t("Język programu i raportów. Przy pierwszym uruchomieniu wybierany z języka "
                                                 "systemu: polski → PL, każdy inny → EN.",
                                                 "Language of the app and reports. On first launch it follows the system "
                                                 "language: Polish → PL, anything else → EN."))
        p.addWidget(Przelacznik([("pl", "PL"), ("en", "EN")], jezyk.JEZYK, self.zmien_jezyk))
        _f, _l, p, _z = self.wiersz_formularza(s, t("Motyw graficzny", "Theme"),
                                               t("Ciemny jak HUD w grze albo jasny. Zmienia się od razu, bez restartu.",
                                                 "Dark like the in-game HUD, or light. Changes at once, no restart."))
        self.przelacznik_motywu = Przelacznik([("ciemny", "☾ " + t("Ciemny", "Dark")), ("jasny", "☀ " + t("Jasny", "Light"))],
                                              MOTYW, self.zmien_motyw)
        p.addWidget(self.przelacznik_motywu)
        _f, _l, p, self.znacznik_akt = self.wiersz_formularza(
            s, t("Aktualizacje", "Updates"),
            t("Sprawdzane przy starcie. Pobranie zawsze wymaga Twojej zgody, a przed instalacją SensFit zamyka się "
              "na chwilę.", "Checked at start-up. Downloading always needs your consent, and SensFit closes briefly "
              "before installing."), (t("Wersja aktualna", "Up to date"), "ok"))
        self.przycisk_akt_ust = przycisk("", self.klik_aktualizuj)
        p.addWidget(self.przycisk_akt_ust)
        _f, lu, p, _z = self.wiersz_formularza(s, t("Dane programu", "Program data"),
                                               t("Ustawienia, nagrane sesje (pliki JSON), dziennik zmian i logi.",
                                                 "Settings, recorded sessions (JSON files), the change log and logs."))
        chip = etykieta(wsp.folder_danych_opis(), "mocny", 9, mono=True)
        chip.setObjectName("chip")
        lu.addSpacing(4)
        lu.addWidget(rzad(chip, None))
        p.addWidget(przycisk(t("Otwórz folder", "Open folder"), self.otworz_folder))
        p.addWidget(przycisk(t("Zapisz dane diagnostyczne…", "Save diagnostic data…"), self.zapisz_diagnostyke))
        _f, lu, p, self.znacznik_skrotu = self.wiersz_formularza(s, t("Globalny skrót nagrywania", "Global recording shortcut"),
                                                                 "", ("", "ok"))
        self.etykieta_skrotu_ust = etykieta("", "szary", 9, zawin=True)
        lu.addWidget(self.etykieta_skrotu_ust)
        self.przycisk_skrotu = przycisk(t("Zmień klawisz", "Change key"), self.zmien_skrot)
        p.addWidget(self.przycisk_skrotu)
        p.addWidget(przycisk(t("Wyłącz", "Turn off"), self.wylacz_skrot))
        if self.uzytkownik.get("nazwa"):
            _f, _l, p, _z = self.wiersz_formularza(
                s, t("Konto Discord", "Discord account"),
                t(f"Zalogowane konto: {self.uzytkownik['nazwa']} (dostęp do testów SensFit).",
                  f"Logged-in account: {self.uzytkownik['nazwa']} (access to SensFit testing)."),
                (t("Połączono", "Connected"), "ok"))
            p.addWidget(przycisk(t("Wyloguj", "Log out"), self.wyloguj))
        k, d = karta(20, 12)
        d.addWidget(etykieta("✓  " + t("Zmiany w ustawieniach programu zapisują się od razu.",
                                       "Changes to the app settings are saved at once."), "szary", 9))
        u.addWidget(k)
        self.odswiez_skrot()

    # ------------------------------------------------------------------ hotkey
    def odswiez_skrot(self):
        for nazwa in ("etykieta_skrotu", "etykieta_skrotu_ust"):
            lbl = getattr(self, nazwa, None)
            if lbl is not None:
                lbl.setText(self.opis_skrotu())
                ustaw(lbl, kolor="zle" if self.skrot.blad else "tekst" if nazwa == "etykieta_skrotu" else "szary")
        ust = self.ust.get("skrot")
        if hasattr(self, "chip_skrotu"):
            self.chip_skrotu.setText(t("SKRÓT GLOBALNY: ", "GLOBAL SHORTCUT: ") + (ust["nazwa"] if ust else t("wyłączony", "off")))
            ustaw(self.chip_skrotu, kolor="akcent_tekst" if ust else "szary")
        if getattr(self, "znacznik_skrotu", None) is not None:
            stan, kolor = self.stan_skrotu()
            self.znacznik_skrotu.setText(stan)
            ustaw(self.znacznik_skrotu, znacznik=kolor)

    def klik_skrotu(self):
        przed = self.nagrywanie
        if przed or self.mozna_startowac():
            self.start_stop()
        if self.nagrywanie != przed:
            wsp.dzwiek(1000 if self.nagrywanie else 600, 2 if not self.nagrywanie else 1)
        else:
            wsp.dzwiek(None)

    def _filtr_klawiszy(self):
        """Event filter: after "Change key" the first key press in the window becomes the hotkey."""
        from PySide6.QtCore import QEvent, QObject
        app = self

        class Filtr(QObject):
            def eventFilter(self, _obiekt, e):
                if app.wybieram_skrot and e.type() == QEvent.KeyPress and not e.isAutoRepeat():
                    app.wybrano_skrot(e)
                    return True
                return False
        self._filtr = Filtr()
        return self._filtr

    def zmien_skrot(self):
        self.skrot.zatrzymaj()  # otherwise the current hotkey would not reach the window
        self.wybieram_skrot = True
        self.przycisk_skrotu.setText(t("Naciśnij klawisz… (Esc = anuluj)", "Press a key… (Esc = cancel)"))
        self.okno.activateWindow()

    def wybrano_skrot(self, e):
        from PySide6.QtGui import QKeySequence
        self.wybieram_skrot = False
        vk = skrot.kod_z_zdarzenia(e)  # Windows: VK, Linux: evdev code
        if e.key() != Qt.Key_Escape and vk and vk not in skrot.ZAKAZANE:
            nazwa = e.text().upper() if len(e.text()) == 1 and e.text().isprintable() else \
                QKeySequence(e.key()).toString() or f"VK {vk}"
            self.ustaw_skrot(nazwa, vk)
        else:
            self.skrot.ustaw((self.ust["skrot"] or {}).get("vk"))
        self.przycisk_skrotu.setText(t("Zmień klawisz", "Change key"))
        self.odswiez_skrot()

    def wylacz_skrot(self):
        self.ustaw_skrot()
        self.odswiez_skrot()

    def zapisz_diagnostyke(self):
        sciezka, _ = QFileDialog.getSaveFileName(self.okno, "SensFit", f"SensFit_diagnostyka_{datetime.now():%Y%m%d_%H%M}.zip",
                                                 "ZIP (*.zip)")
        if not sciezka:
            return
        try:
            ile = eksport.zapisz_diagnostyke(sciezka)
        except OSError as e:
            self.komunikat(t("Nie udało się zapisać: ", "Could not save: ") + str(e), "blad")
            return
        self.komunikat(wsp.zapisano_diagnostyke(ile, sciezka), "ok")

    def zmien_jezyk(self, kod):
        if kod == jezyk.JEZYK:
            return
        jezyk.ustaw(kod)
        self.ust["jezyk"] = kod
        self.zapisz_cicho()
        if self.akt_stan == "dostepna":
            self.sprawdz_aktualizacje()
        self.przebuduj()

    def zmien_motyw(self, nazwa):
        if nazwa == MOTYW:
            return
        ustaw_motyw(nazwa)
        self.ust["motyw"] = nazwa
        self.zapisz_cicho()
        QApplication.instance().setStyleSheet(arkusz())  # drawings (ring, chart) take their colours when painted
        self.przycisk_motywu.setText("☀" if MOTYW == "ciemny" else "☾")
        self.przelacznik_motywu.wybierz(MOTYW)
        for okno in QApplication.topLevelWidgets():
            if okno.isWindow() and okno.isVisible():
                ciemny_pasek(okno)

    # ------------------------------------------------------------------ Help tab
    def zbuduj_pomoc(self, u):
        self.przelacznik_pomocy = Przelacznik([("help", t("Pomoc", "Help")),
                                               ("contact", t("Kontakt i wsparcie", "Contact and support"))], "help",
                                              self.przelacz_pomoc)
        u.addWidget(self.przelacznik_pomocy)
        self.pomoc = QWidget()
        self.kontakt = QWidget()
        u.addWidget(self.pomoc)
        u.addWidget(self.kontakt)
        self.kontakt.hide()
        self.zbuduj_pomoc_tekst(uklad(self.pomoc, odstep=10))
        self.zbuduj_kontakt(uklad(self.kontakt, odstep=14))

    def przelacz_pomoc(self, klucz):
        self.pomoc.setVisible(klucz == "help")
        self.kontakt.setVisible(klucz == "contact")

    def zbuduj_pomoc_tekst(self, u):
        k, g = karta(16, 10, poziomy=True, odstep=8)
        self.szukaj = QLineEdit()
        self.szukaj.setPlaceholderText(t("Szukaj w pomocy (np. GSI, flicki, F10)…", "Search help (e.g. GSI, flicks, F10)…"))
        self.szukaj.textChanged.connect(lambda _t: self.filtruj_pomoc())
        g.addWidget(self.szukaj, 1)
        g.addSpacing(8)
        g.addWidget(przycisk(t("⇣ Rozwiń wszystkie", "⇣ Expand all"), lambda: [r.przelacz(True) for r in self.tematy]))
        g.addWidget(przycisk(t("⇡ Zwiń wszystkie", "⇡ Collapse all"), lambda: [r.przelacz(False) for r in self.tematy]))
        u.addWidget(k)
        u.addSpacing(2)
        self.tematy = []
        for i, (tytul, podtytul, akapit) in enumerate(wsp.tematy_pomocy()):
            r = Rozwijana(tytul, podtytul, otwarta=i == 0)
            r.uklad.addWidget(etykieta(akapit, zawin=True))
            r.tekst = (tytul + podtytul + akapit).lower()
            u.addWidget(r)
            self.tematy.append(r)
        self.brak_wynikow = etykieta(t("Nic nie znaleziono. Zapytaj na Discordzie.", "Nothing found. Ask on Discord."), "szary")
        self.brak_wynikow.hide()
        u.addWidget(self.brak_wynikow)
        u.addWidget(etykieta(f"SensFit {WERSJA}", "szary", 9))

    def filtruj_pomoc(self):
        fraza = self.szukaj.text().strip().lower()
        widoczne = 0
        for r in self.tematy:
            pasuje = not fraza or fraza in r.tekst
            r.setVisible(pasuje)
            if pasuje:
                r.przelacz(bool(fraza) or r is self.tematy[0])
                widoczne += 1
        self.brak_wynikow.setVisible(not widoczne)

    def zbuduj_kontakt(self, u):
        k, c = karta(22, 16, odstep=2)
        u.addWidget(k)
        c.addWidget(etykieta(t("Pytania i zgłaszanie problemów", "Questions and problem reports"), "mocny", 15, True))
        c.addWidget(etykieta(t("Masz pytanie albo coś nie działa? Napisz na serwerze Discord SensFit. Odpowiada autor "
                               "programu i inni testerzy.",
                               "Have a question or something doesn't work? Write on the SensFit Discord server. The "
                               "author and other testers answer."), "szary", zawin=True))
        c.addSpacing(10)
        c.addWidget(rzad(przycisk(t("Dołącz do serwera Discord ↗", "Join the Discord server ↗"),
                                  lambda: webbrowser.open(DISCORD), akcent=True), None))
        c.addSpacing(8)
        c.addWidget(etykieta(DISCORD.replace("https://", ""), rozmiar=9, mono=True))
        c.addWidget(etykieta(t("Po wejściu wybierz język (Polski albo English), żeby zobaczyć kanały.",
                               "After joining, pick your language (Polski or English) to see the channels."),
                             "szary", 9, zawin=True))
        kafle = QHBoxLayout()
        kafle.setSpacing(12)
        for tytul, opis in wsp.kafle_kontaktu():
            k, w = karta(14, 12, odstep=4)
            w.addWidget(etykieta(tytul, gruba=True))
            w.addWidget(etykieta(opis, "szary", 9, zawin=True))
            w.addStretch(1)
            kafle.addWidget(k, 1)
        u.addLayout(kafle)
        k, a = karta(22, 14, odstep=4)
        u.addWidget(k)
        a.addWidget(nadtytul(t("Przy zgłoszeniu dołącz", "Attach to your report")))
        for punkt in (t("plik z danymi diagnostycznymi (przycisk poniżej)", "the diagnostic data file (button below)"),
                      t(f"wersję programu: {WERSJA}", f"app version: {WERSJA}"),
                      t("wersję Windows i opis, co się stało", "Windows version and what happened")):
            a.addWidget(etykieta("•  " + punkt))
        a.addSpacing(8)
        self.przycisk_dane = przycisk(t("Kopiuj dane do zgłoszenia", "Copy details for the report"), self.kopiuj_dane_zgloszenia)
        a.addWidget(rzad(przycisk(t("Zapisz dane diagnostyczne…", "Save diagnostic data…"), self.zapisz_diagnostyke, True),
                         self.przycisk_dane, None))

    def kopiuj_dane_zgloszenia(self):
        kopiuj_do_schowka(f"SensFit {WERSJA}, {wsp.opis_windows()}, " + t("język", "language") + f": {jezyk.JEZYK.upper()}")
        b = self.przycisk_dane
        b.setText(t("Skopiowano dane do zgłoszenia.", "Report details copied."))
        QTimer.singleShot(3000, b, lambda: b.setText(t("Kopiuj dane do zgłoszenia", "Copy details for the report")))

    # ------------------------------------------------------------------ refreshing views
    def odswiez_naglowek(self):
        self.naglowek.setText(Rdzen.naglowek(self))

    def odswiez_statusy(self):
        s = self.widok_statusow()
        for wiersz, klucz in ((self.status_mysz, "mysz"), (self.status_gsi, "gsi"), (self.status_cs2, "cs2")):
            self.ustaw_status(wiersz, *s[klucz])
        for lbl, (tekst, kolor) in ((self.kontrola_suma, s["suma"]), (self.chip_stanu, s["chip"]),
                                    (self.etykieta_stan, s["stan"][:2]), (self.licznik_flickow, s["flicki"]),
                                    (self.tekst_menu, (s["menu"][1], "tekst")), (self.kropka_menu, ("●", s["menu"][0]))):
            if lbl.text() != tekst or lbl.property("kolor") != kolor:
                lbl.setText(tekst)
                ustaw(lbl, kolor=kolor)
        for lbl, tekst in ((self.etykieta_powod, s["stan"][2]), (self.licznik_czas, s["czas"]),
                           (self.licznik_strzaly, s["strzaly"]), (self.licznik_zabojstw, s["zabojstwa"])):
            if lbl.text() != tekst:
                lbl.setText(tekst)

    def odswiez_folder(self):
        f = self.widok_folderu()
        self.etykieta_folder.setText(f["folder"])
        self.etykieta_plik_gsi.setText(f["plik"])
        self.etykieta_wartosci_cs2.setText(f["cs2"])
        self.przycisk_gsi.setText(f["przycisk"])
        tekst, kolor = f["znacznik"]
        self.znacznik_gsi.setText(tekst)
        ustaw(self.znacznik_gsi, znacznik=kolor)

    def pokaz_info_ustawien(self, tekst, rodzaj="ok"):
        self.info_ustawien.setText("ⓘ  " + tekst)
        ustaw(self.info_ustawien, kolor=rodzaj)

    def odswiez_ocene_obrazu(self):
        if not hasattr(self, "info_obrazu"):
            return
        o = self.ocena_obrazu() if self.ust.get("sens") and self.ust.get("dpi") else None
        self.info_obrazu.setText("\n".join(rozdz.opis(o)) if o else "")
        self.info_obrazu.setVisible(bool(o))

    # ------------------------------------------------------------------ updates
    def odswiez_aktualizacje_widok(self):
        if not hasattr(self, "przycisk_akt"):
            return
        if self.akt_stan == "dostepna":
            tekst, akcent = t("Aktualizuj", "Update") + f" · {self.akt_info['wersja']}", True
        elif self.akt_stan == "sprawdzam":
            tekst, akcent = t("Sprawdzam…", "Checking…"), False
        else:
            tekst, akcent = t("Sprawdź aktualizacje", "Check for updates"), False
        for b in (self.przycisk_akt, getattr(self, "przycisk_akt_ust", None)):
            if b is not None:
                b.setText(tekst)
                b.setEnabled(self.akt_stan != "sprawdzam")
                ustaw(b, akcent=akcent)
        if getattr(self, "znacznik_akt", None) is not None:
            self.znacznik_akt.setVisible(self.akt_stan == "aktualna")
        if self.akt_stan == "dostepna" and not self.baner_ukryty:
            self.baner_tekst.setText(t("Dostępna nowa wersja ", "A new version is available: ") + self.akt_info["wersja"])
            self.baner.show()
        else:
            self.baner.hide()

    def ukryj_baner(self):
        self.baner_ukryty = True
        self.odswiez_aktualizacje_widok()

    def otworz_aktualizacje(self):
        if self.akt_info:
            OknoAktualizacji(self, self.akt_info).exec()

    def otworz_eksport(self):
        if self.ostatni and self.ostatni[0] and "r_mediana" in self.ostatni[0]:
            OknoEksportu(self).exec()

    # ------------------------------------------------------------------ button actions
    def zapisz_ustawienia(self):
        ok, tekst = self.zapisz_ustawienia_cs2(self.pole_dpi.text(), self.pole_sens.text(), self.wybrana_rozdz(),
                                               self.pole_proporcje.currentText(), self.pole_skalowanie.wybrana)
        self.pokaz_info_ustawien(tekst, "ok" if ok else "zle")
        if not ok and not self.wybrana_rozdz():
            self.pole_wlasna.setFocus()

    def odczytaj_rozdz(self):
        gra = rozdz.odczytaj_z_cs2(kfg.folder_steam())
        if gra is None:
            self.pokaz_info_ustawien(t("Nie znaleziono ustawień wideo CS2 - wybierz rozdzielczość z listy "
                                       "albo wpisz własną (Niestandardowa).",
                                       "CS2 video settings not found - pick a resolution from the list "
                                       "or enter your own (Custom)."), "uwaga")
            return
        nazwa = rozdz.proporcje_nazwa(*gra)
        if nazwa in rozdz.PROPORCJE:
            self.pole_proporcje.setCurrentText(nazwa)
        self.ustaw_liste_rozdz(self.pole_proporcje.currentText(), f"{gra[0]}x{gra[1]}")
        self.pokaz_skalowanie()
        self.pokaz_info_ustawien(t(f"Odczytano z CS2: {gra[0]}x{gra[1]}. Kliknij Zapisz.",
                                   f"Read from CS2: {gra[0]}x{gra[1]}. Click Save."), "ok")

    def odczytaj_sens(self):
        sens = kfg.odczytaj_sens_z_cs2()
        if sens is None:
            self.pokaz_info_ustawien(t("Nie znaleziono ustawień CS2 - wpisz czułość ręcznie.",
                                       "CS2 settings not found - enter your sensitivity manually."), "uwaga")
            return
        self.pole_sens.setText(str(sens))
        self.pokaz_info_ustawien(t(f"Odczytano z CS2: {sens}. Kliknij Zapisz.", f"Read from CS2: {sens}. Click Save."), "ok")

    def instaluj_gsi(self):
        ok, komunikat = kfg.zainstaluj_gsi(self.ust["folder_cfg"])
        self.pokaz_info_ustawien(komunikat, "ok" if ok else "zle")
        self.odswiez_folder()

    def wybierz_folder(self):
        wybrany = QFileDialog.getExistingDirectory(self.okno, t("Wskaż folder Counter-Strike Global Offensive",
                                                                "Choose the Counter-Strike Global Offensive folder"))
        if not wybrany:
            return
        ok, tekst = self.wybierz_folder_cs2(wybrany)
        self.pokaz_info_ustawien(tekst, "ok" if ok else "zle")
        self.odswiez_folder()

    def otworz_folder(self):
        os.makedirs(kfg.FOLDER, exist_ok=True)
        try:
            os.startfile(kfg.FOLDER)
        except AttributeError:  # Linux
            from PySide6.QtCore import QUrl
            from PySide6.QtGui import QDesktopServices
            QDesktopServices.openUrl(QUrl.fromLocalFile(kfg.FOLDER))
        except OSError:
            pass

    def wyloguj(self):
        if self.pytaj(t("Wylogować? Program się zamknie, a przy następnym uruchomieniu trzeba będzie zalogować się "
                        "przez Discord.", "Log out? The app will close, and next time you will need to log in with Discord.")):
            if self.pozwol_zamknac():
                dostep.usun_bilet()
                self.zakoncz()

    def kopiuj_tekst(self, tekst):
        kopiuj_do_schowka(tekst)
        self.komunikat(t(f"Skopiowano: {tekst}\nWklej w konsoli CS2 (~).", f"Copied: {tekst}\nPaste it into the CS2 console (~)."), "ok")

    def kopiuj_komende(self):
        if self.komenda:
            kopiuj_do_schowka(self.komenda)
            b = self.przycisk_kopiuj
            b.setText(t("Skopiowano - wklej w konsoli CS2 (~)", "Copied - paste it into the CS2 console (~)"))
            QTimer.singleShot(3000, b, lambda: b.setText(t("Kopiuj komendę do konsoli CS2", "Copy command for the CS2 console")))


# ---------------------------------------------------------------------- dialogs
class Okno(QDialog):
    """The program dialog (modal). self.tresc is the content layout, stopka() the bar at the bottom."""

    def __init__(self, app, tytul, szer=560, rodzic=None):
        super().__init__(rodzic or app.okno)
        self.app = app
        self.setWindowTitle(tytul)
        self.setModal(True)
        self.setMinimumWidth(szer)
        zew = uklad(self)
        cialo = QWidget()
        self.tresc = uklad(cialo, marg=(24, 20, 24, 20), odstep=0)
        zew.addWidget(cialo, 1)
        self.pasek_stopki = None
        self.zew = zew

    def showEvent(self, e):
        super().showEvent(e)
        ciemny_pasek(self)

    def stopka(self, lewa, prawa="", kolor_lewej="szary", kolor_prawej="szary"):
        if self.pasek_stopki is not None:
            self.pasek_stopki.setParent(None)
            self.pasek_stopki.deleteLater()
        self.pasek_stopki, u = ramka("stopka", True, (14, 8, 14, 8))
        self.stopka_lewa = etykieta(lewa, kolor_lewej, 8, mono=True)
        self.stopka_prawa = etykieta(prawa, kolor_prawej, 8, mono=True)
        u.addWidget(self.stopka_lewa)
        u.addStretch(1)
        u.addWidget(self.stopka_prawa)
        self.zew.addWidget(self.pasek_stopki)


class Komunikat(Okno):
    """A message in the program theme. `wynik` is the value of the clicked button (Esc gives None)."""

    def __init__(self, app, tekst, rodzaj="info", przyciski=None, rodzic=None):
        super().__init__(app, "SensFit", szer=460, rodzic=rodzic)
        self.setMaximumWidth(560)
        self.wynik = None
        znak, kolor = {"info": ("i", "akcent_tekst"), "ok": ("✓", "ok"), "uwaga": ("!", "uwaga"),
                       "blad": ("✕", "zle")}[rodzaj]
        g = QHBoxLayout()
        g.setSpacing(12)
        g.addWidget(etykieta(znak, kolor, 18, True), 0, Qt.AlignTop)
        tekst_lbl = etykieta(tekst, zawin=True)
        tekst_lbl.setTextInteractionFlags(Qt.TextSelectableByMouse)
        g.addWidget(tekst_lbl, 1)
        self.tresc.addLayout(g)
        self.tresc.addSpacing(18)
        przyciski = przyciski or [("OK", True)]
        dol = [None]
        for i, (napis, wartosc) in enumerate(przyciski):
            b = przycisk(napis, lambda w=wartosc: self.wybierz(w), akcent=i == 0)
            b.setDefault(i == 0)
            dol.append(b)
        self.tresc.addWidget(rzad(*dol))
        self.exec()

    def wybierz(self, wartosc):
        self.wynik = wartosc
        self.accept()


class OknoNajnowszej(Okno):
    def __init__(self, app):
        super().__init__(app, "SensFit", szer=400)
        c = self.tresc
        kolo = QLabel("✓")
        kolo.setObjectName("kolo")
        kolo.setFixedSize(60, 60)
        kolo.setAlignment(Qt.AlignCenter)
        kolo.setFont(czcionka(22, True))
        c.addWidget(kolo, 0, Qt.AlignHCenter)
        c.addSpacing(12)
        c.addWidget(etykieta(t("Masz najnowszą wersję", "You have the latest version"), "mocny", 15, True, srodek=True))
        c.addWidget(etykieta(t("SensFit jest w pełni zaktualizowany.", "SensFit is fully up to date."), "szary", srodek=True))
        c.addSpacing(12)
        chip = etykieta(t("Bieżąca wersja: ", "Current version: ") + f"v{WERSJA}", "akcent_tekst", 9, True, True)
        chip.setObjectName("chip")
        c.addWidget(chip, 0, Qt.AlignHCenter)
        c.addSpacing(20)
        ok = przycisk("OK", self.accept, akcent=True)
        ok.setDefault(True)
        c.addWidget(ok)
        self.stopka("● " + t("Serwer aktualizacji online", "Update server online"),
                    t("sprawdzono przed chwilą", "checked just now"), "ok")


class OknoAktualizacji(Okno):
    """New version (change list, Later / Download and install), then the download with a progress bar and done."""

    def __init__(self, app, info):
        super().__init__(app, t("Aktualizacja SensFit", "SensFit update"), szer=460)
        self.setMaximumWidth(520)
        self.info = info
        self.przerwano = False
        self.kolejka = queue.Queue()
        self.gora = QWidget()
        gu = uklad(self.gora, odstep=0)
        ikona = QLabel("⤓")
        ikona.setObjectName("ikona_akt")
        ikona.setFixedSize(36, 36)
        ikona.setAlignment(Qt.AlignCenter)
        ikona.setFont(czcionka(16, True))
        prawa = QWidget()
        pu = uklad(prawa, odstep=2)
        pu.addWidget(rzad(etykieta(t("Dostępna nowa wersja", "A new version is available"), "mocny", 14, True),
                          znacznik(t("NOWA", "NEW"), "akcent_tekst"), None, odstep=10))
        pu.addWidget(etykieta(t(f"Wersja v{info['wersja']} (obecna: v{wersja.NUMER})",
                                f"Version v{info['wersja']} (current: v{wersja.NUMER})"), "szary", 9, mono=True))
        g = QHBoxLayout()
        g.setSpacing(14)
        g.addWidget(ikona, 0, Qt.AlignTop)
        g.addWidget(prawa, 1)
        gu.addLayout(g)
        if info["zmiany"]:
            gu.addSpacing(16)
            f, fu = ramka("pole", marg=(14, 10, 14, 10), odstep=4)
            fu.addWidget(etykieta(t("CO NOWEGO W TEJ WERSJI:", "WHAT'S NEW IN THIS VERSION:"), "szary", 8, True, True))
            for punkt in info["zmiany"]:
                r = QHBoxLayout()
                r.setSpacing(8)
                r.addWidget(etykieta("•", "akcent_tekst", gruba=True), 0, Qt.AlignTop)
                r.addWidget(etykieta(punkt, zawin=True), 1)
                fu.addLayout(r)
            gu.addWidget(f)
        self.tresc.addWidget(self.gora)
        self.tresc.addSpacing(14)
        self.cialo_w = QWidget()
        self.cialo = uklad(self.cialo_w, odstep=0)
        self.tresc.addWidget(self.cialo_w)
        self.zegar = QTimer(self)
        self.zegar.timeout.connect(self.odbierz)
        if self.app.pobrany_instalator and os.path.exists(self.app.pobrany_instalator):
            self.gotowe(self.app.pobrany_instalator)
        elif info["reczna"] or not info["gotowa"]:
            self.recznie()
        else:
            self.start()

    def wyczysc(self):
        wyczysc(self.cialo)

    def przyciski(self, *b):
        self.cialo.addSpacing(14)
        self.cialo.addWidget(rzad(*b))

    def recznie(self):
        self.wyczysc()
        tekst = (t("Tej wersji nie da się zaktualizować w programie. Pobierz instalator ręcznie.",
                   "This version cannot be updated from inside the app. Download the installer manually.")
                 if self.info["reczna"] else
                 t("Nowa wersja nie jest jeszcze gotowa do pobrania w programie (brak sumy SHA-256, adresu "
                   "instalatora albo podpisu). Spróbuj później albo pobierz ją ręcznie.",
                   "The new version is not ready to download in the app yet (missing SHA-256 hash, installer "
                   "address or signature). Try later or download it manually."))
        self.cialo.addWidget(etykieta(tekst, "uwaga", zawin=True))
        self.przyciski(przycisk(t("Pobierz ręcznie ↗", "Download manually ↗"), lambda: webbrowser.open(self.info["strona"])),
                       przycisk(t("Zamknij", "Close"), self.reject), None)
        self.stopka(t("Podpis cyfrowy: brak", "Digital signature: missing") if not self.info["gotowa"] else "")

    def start(self):
        self.wyczysc()
        r = QHBoxLayout()
        r.setSpacing(8)
        r.addWidget(etykieta("⛉", "ok", gruba=True), 0, Qt.AlignTop)
        r.addWidget(etykieta(t("Pobieranie działa w tle. Przed instalacją SensFit zamknie się na chwilę.",
                               "The download runs in the background. SensFit closes briefly before installing."),
                             "szary", 9, zawin=True), 1)
        self.cialo.addLayout(r)
        pozniej = przycisk(t("Później", "Later"), self.reject)
        pobierz = przycisk("⤓ " + t("Pobierz i zainstaluj", "Download and install"), self.pobierz, akcent=True)
        pobierz.setDefault(True)
        for b in (pozniej, pobierz):
            b.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.przyciski(pozniej, pobierz)
        self.stopka(os.path.basename(self.info["url"]), t("Podpis cyfrowy: OK", "Digital signature: OK"))

    def postep(self, tytul, procent, linia_, status, kolor_statusu="akcent"):
        self.wyczysc()
        self.procent = etykieta(f"{procent}%", "akcent_tekst", gruba=True, mono=True)
        self.cialo.addWidget(rzad(etykieta(tytul, "mocny", 13, True), None, self.procent))
        self.cialo.addSpacing(6)
        self.linia = etykieta(linia_, "szary", 9, mono=True)
        self.cialo.addWidget(self.linia)
        self.cialo.addSpacing(12)
        self.pasek = QProgressBar()
        self.pasek.setRange(0, 100)
        self.pasek.setValue(procent)
        self.pasek.setTextVisible(False)
        self.cialo.addWidget(self.pasek)
        self.cialo.addSpacing(14)
        f, fu = ramka("pole", True, (14, 10, 14, 10), 8)
        fu.addWidget(etykieta("●", kolor_statusu))
        self.status = etykieta(status, "szary", 9, mono=True, zawin=True)
        fu.addWidget(self.status, 1)
        self.cialo.addWidget(f)

    def pobierz(self):
        self.gora.hide()
        nazwa = os.path.basename(self.info["url"])
        self.postep(t(f"Pobieranie aktualizacji v{self.info['wersja']}…", f"Downloading update v{self.info['wersja']}…"),
                    0, t("Łączę z serwerem aktualizacji…", "Connecting to the update server…"),
                    t(f"Zapisuję plik {nazwa}", f"Saving file {nazwa}"))
        self.przyciski(None, przycisk(t("Anuluj pobieranie", "Cancel download"), self.reject))
        self.stopka(t("Szacowany czas: …", "Estimated time: …"), t("Weryfikacja SHA-256", "SHA-256 check"))
        self.start_pobierania = time.monotonic()
        self.przerwano = False

        def praca():
            try:
                plik = aktualizacja.pobierz(self.info, lambda p, r: self.kolejka.put(("postep", p, r)),
                                            lambda: self.przerwano)
                self.kolejka.put(("gotowe", plik))
            except Exception as e:
                self.kolejka.put(("blad", str(e)))
        threading.Thread(target=praca, daemon=True).start()
        self.zegar.start(100)

    def odbierz(self):
        ostatni = None
        while not self.kolejka.empty():
            ostatni = self.kolejka.get()
            if ostatni[0] != "postep":
                break
        if not ostatni:
            return
        if ostatni[0] == "postep":
            _, pobrane, rozmiar = ostatni
            czas = max(0.1, time.monotonic() - self.start_pobierania)
            predkosc = pobrane / czas / 1048576
            linia_ = t(f"Pobrano: {pobrane / 1048576:.1f} MB", f"Downloaded: {pobrane / 1048576:.1f} MB")
            if rozmiar:
                procent = min(100, pobrane * 100 // rozmiar)
                self.pasek.setValue(procent)
                self.procent.setText(f"{procent}%")
                linia_ += t(f" z {rozmiar / 1048576:.1f} MB", f" of {rozmiar / 1048576:.1f} MB")
                if predkosc > 0:
                    pozostalo = (rozmiar - pobrane) / 1048576 / predkosc
                    self.stopka_lewa.setText(t(f"Szacowany czas: ~{pozostalo:.0f} s", f"Estimated time: ~{pozostalo:.0f} s"))
            self.linia.setText(linia_ + f" ({predkosc:.1f} MB/s)")
        elif ostatni[0] == "gotowe":
            self.zegar.stop()
            self.gotowe(ostatni[1])
        else:
            self.zegar.stop()
            self.blad(ostatni[1])

    def gotowe(self, plik):
        self.app.pobrany_instalator = plik
        self.gora.hide()
        rozmiar = os.path.getsize(plik) / 1048576 if os.path.exists(plik) else 0
        self.postep(t(f"Pobrano aktualizację v{self.info['wersja']}", f"Update v{self.info['wersja']} downloaded"), 100,
                    t(f"Pobrano: {rozmiar:.1f} MB", f"Downloaded: {rozmiar:.1f} MB"),
                    t("Suma SHA-256 zgadza się z plikiem wersja.json.", "The SHA-256 hash matches wersja.json."), "ok")
        for uwaga in (t(r"Program się zamknie, a instalator uruchomi się chwilę później. Ustawienia i sesje "
                        r"w %APPDATA%\SensFit zostają.",
                        r"The app will close and the installer starts a moment later. Your settings and sessions "
                        r"in %APPDATA%\SensFit are kept."),
                      t("Windows może pokazać ostrzeżenie SmartScreen, bo instalator nie ma płatnego podpisu. "
                        "Kliknij „Więcej informacji” → „Uruchom mimo to”.",
                        "Windows may show a SmartScreen warning because the installer has no paid signature. "
                        "Click “More info” → “Run anyway”.")):
            self.cialo.addSpacing(8)
            self.cialo.addWidget(etykieta(uwaga, "szary", 9, zawin=True))
        instaluj = przycisk(t("Zamknij SensFit i zainstaluj", "Close SensFit and install"), lambda: self.instaluj(plik), True)
        instaluj.setDefault(True)
        self.przyciski(None, instaluj, przycisk(t("Później", "Later"), self.reject))
        self.stopka(t("Szacowany czas: 0 s", "Estimated time: 0 s"), t("SHA-256 zgodna", "SHA-256 OK"), "ok", "ok")

    def blad(self, tekst):
        self.wyczysc()
        self.cialo.addWidget(etykieta(tekst, "zle", zawin=True))
        self.przyciski(przycisk(t("Spróbuj ponownie", "Try again"), self.pobierz),
                       przycisk(t("Zamknij", "Close"), self.reject), None)

    def instaluj(self, plik):
        if not self.app.pozwol_zamknac(self):
            return
        try:
            aktualizacja.uruchom_instalator(plik)
        except aktualizacja.BladAktualizacji as e:
            return self.blad(str(e))
        self.accept()
        self.app.zakoncz()

    def done(self, r):
        self.przerwano = True
        self.zegar.stop()
        super().done(r)


class OknoEksportu(Okno):
    def __init__(self, app):
        super().__init__(app, t("Eksport raportu", "Export report"), szer=640)
        w, info, sens, dpi = app.ostatni
        self.tekst_raportu = eksport.tekst(w, info, sens, dpi, app.ocena_obrazu(sens))
        self.dane = eksport.dane_raportu(w, info, sens, dpi, [p[1] for p in app.porady_klucze])
        c = self.tresc
        c.addWidget(etykieta(t("Eksport raportu", "Export report"), "mocny", 15, True))
        c.addSpacing(2)
        c.addWidget(etykieta(t("Wyślij wynik trenerowi albo znajomym bez zrzutów ekranu. Raport nie zawiera nazwy "
                               "użytkownika Windows ani folderów.",
                               "Send your result to a coach or friends without screenshots. The report contains no "
                               "Windows user name or folders."), "szary", zawin=True))
        c.addSpacing(12)
        self.pillow = eksport.pillow_dostepny()
        opcje = ([("img", t("Obrazek", "Image"))] if self.pillow else []) + [("txt", t("Plik tekstowy", "Text file"))]
        c.addWidget(Przelacznik(opcje, opcje[0][0], self.pokaz_widok))
        c.addSpacing(12)
        self.obszar_w = QWidget()
        self.obszar = uklad(self.obszar_w, odstep=12)
        c.addWidget(self.obszar_w)
        c.addSpacing(8)
        self.info = etykieta("", "ok", 9)
        c.addWidget(self.info)
        self.pokaz_widok(opcje[0][0])

    def pokaz_widok(self, klucz):
        wyczysc(self.obszar)
        self.info.setText("")
        if klucz == "img":
            import io
            obraz = eksport.obrazek(self.dane, sciezka_zasobu("ikona_48.png")).resize((600, 315))
            bufor = io.BytesIO()
            obraz.save(bufor, "PNG")
            pix = QPixmap()
            pix.loadFromData(bufor.getvalue(), "PNG")
            podglad = QLabel()
            podglad.setPixmap(pix)
            self.obszar.addWidget(podglad)
            self.obszar.addWidget(rzad(przycisk(t("Zapisz jako PNG…", "Save as PNG…"), self.zapisz_png, True),
                                       przycisk(t("Zamknij", "Close"), self.reject), None))
        else:
            pole = QPlainTextEdit(self.tekst_raportu.strip("\n"))
            pole.setReadOnly(True)
            pole.setFont(czcionka(9, mono=True))
            pole.setMinimumHeight(300)
            self.obszar.addWidget(pole)
            self.obszar.addWidget(rzad(przycisk(t("Zapisz jako TXT…", "Save as TXT…"), self.zapisz_txt, True),
                                       przycisk(t("Kopiuj tekst", "Copy text"), self.kopiuj),
                                       przycisk(t("Zamknij", "Close"), self.reject), None))

    def nazwa_pliku(self, rozszerzenie):
        return f"SensFit_{t('raport', 'report')}_{datetime.now():%Y%m%d}.{rozszerzenie}"

    def pokaz_info(self, tekst, kolor="ok"):
        self.info.setText(tekst)
        ustaw(self.info, kolor=kolor)

    def zapisz_png(self):
        sciezka, _ = QFileDialog.getSaveFileName(self, "SensFit", self.nazwa_pliku("png"), "PNG (*.png)")
        if sciezka:
            try:
                eksport.zapisz_obrazek(sciezka, self.dane, sciezka_zasobu("ikona_48.png"))
                self.pokaz_info(t("Zapisano obrazek.", "Image saved."))
            except OSError as e:
                self.pokaz_info(t("Nie udało się zapisać: ", "Could not save: ") + str(e), "zle")

    def zapisz_txt(self):
        sciezka, _ = QFileDialog.getSaveFileName(self, "SensFit", self.nazwa_pliku("txt"),
                                                 t("Plik tekstowy", "Text file") + " (*.txt)")
        if sciezka:
            try:
                eksport.zapisz_tekst(sciezka, self.tekst_raportu)
                self.pokaz_info(t("Zapisano plik.", "File saved."))
            except OSError as e:
                self.pokaz_info(t("Nie udało się zapisać: ", "Could not save: ") + str(e), "zle")

    def kopiuj(self):
        kopiuj_do_schowka(self.tekst_raportu)
        self.pokaz_info(t("Skopiowano.", "Copied."))


class OknoSesji(Okno):
    """All recorded sessions; the selected one can be deleted, then the analysis is computed again."""

    def __init__(self, app):
        super().__init__(app, t("Sesje", "Sessions"), szer=680)
        c = self.tresc
        c.addWidget(etykieta(t("Nagrane sesje", "Recorded sessions"), "mocny", 15, True))
        c.addSpacing(2)
        c.addWidget(etykieta(t("Usuń sesję, która psuje wynik (np. rozgrzewka, gra na innym sprzęcie). Plik znika z dysku.",
                               "Delete a session that spoils the result (e.g. a warm-up, play on other gear). The file is "
                               "removed from disk."), "szary", zawin=True))
        c.addSpacing(10)
        self.tabela = QTableWidget(0, 6)
        self.tabela.setHorizontalHeaderLabels([t("Data", "Date"), "Sens", "DPI", "eDPI", t("Min", "Min"), t("Obraz", "Picture")])
        self.tabela.verticalHeader().hide()
        self.tabela.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.tabela.setSelectionMode(QAbstractItemView.SingleSelection)
        self.tabela.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.tabela.setShowGrid(False)
        self.tabela.setMinimumHeight(300)
        naglowek = self.tabela.horizontalHeader()
        for i, szer in enumerate((150, 70, 60, 70, 60)):
            self.tabela.setColumnWidth(i, szer)
        naglowek.setSectionResizeMode(5, QHeaderView.Stretch)
        c.addWidget(self.tabela)
        c.addSpacing(8)
        self.info = etykieta("", "szary", 9)
        c.addWidget(self.info)
        c.addSpacing(10)
        c.addWidget(rzad(przycisk(t("Usuń zaznaczoną", "Delete selected"), self.usun),
                         przycisk(t("Zamknij", "Close"), self.reject), None))
        self.pliki = []
        self.wypelnij()

    def keyPressEvent(self, e):
        if e.key() == Qt.Key_Delete:
            self.usun()
        else:
            super().keyPressEvent(e)

    def wypelnij(self):
        lista = list(reversed(sesje.wszystkie()))  # newest at the top
        self.tabela.setRowCount(len(lista))
        self.pliki = []
        for r, (plik, d) in enumerate(lista):
            czas = dziennik._czas_sesji(plik)
            e = (d.get("sens") or 0) * (d.get("dpi") or 0)
            wartosci = (f"{czas:%Y-%m-%d %H:%M}" if czas else os.path.basename(plik), d.get("sens"), d.get("dpi"),
                        f"{e:.0f}", f"{d.get('minuty') or 0:.0f}", d.get("obraz") or "?")
            for k, w in enumerate(wartosci):
                el = QTableWidgetItem(str(w))
                el.setTextAlignment((Qt.AlignLeft if k in (0, 5) else Qt.AlignRight) | Qt.AlignVCenter)
                self.tabela.setItem(r, k, el)
            self.pliki.append(plik)
        self.info.setText(dziennik.liczba_sesji_tekst(len(lista)))

    def usun(self):
        wiersz = self.tabela.currentRow()
        if wiersz < 0 or not self.tabela.selectedItems():
            self.info.setText(t("Najpierw zaznacz sesję na liście.", "Select a session in the list first."))
            return
        plik = self.pliki[wiersz]
        data = self.tabela.item(wiersz, 0).text()
        if not self.app.pytaj(t(f"Usunąć sesję z {data}? Tego nie da się cofnąć.",
                                f"Delete the session from {data}? This cannot be undone."), rodzic=self):
            return
        if not sesje.usun_plik(plik):
            self.info.setText(t("Nie udało się usunąć pliku - może jest otwarty w innym programie.",
                                "Could not delete the file - it may be open in another program."))
            return
        self.wypelnij()
        self.app.ostatni = None
        self.app.uruchom_analize()


# ---------------------------------------------------------------------- start
def main():
    if "--pomiar" not in sys.argv and wsp.druga_kopia():  # a benchmark may run next to a running SensFit
        return
    pomiar_tryb = "--pomiar" in sys.argv
    if pomiar_tryb:
        pomiar.dane_testowe()
    ustaw_motyw(wsp.przygotuj_jezyk())
    qapp = QApplication(sys.argv)
    qapp.setFont(czcionka(10))  # fonts through setFont, not QSS, because QSS would override sizes set in code
    qapp.setStyleSheet(arkusz())
    okno = OknoGlowne()
    if pomiar_tryb:  # no login: only a benchmark on test data
        a = Aplikacja(okno, {"nazwa": "Pomiar"})
        okno.show()
        ciemny_pasek(okno)
        QTimer.singleShot(0, lambda: uruchom_pomiar(a, qapp))
    else:
        EkranDostepu(okno, lambda uzytkownik: Aplikacja(okno, uzytkownik))
        okno.show()
        ciemny_pasek(okno)
    qapp.exec()


def uruchom_pomiar(a, qapp):
    """--pomiar: the benchmark steps from pomiar.py, result in pomiar_pyside6.json."""
    def czekaj():  # until Qt has handled all events and painted the changes
        qapp.processEvents()
        a.okno.repaint()
        qapp.processEvents()

    def czekaj_na_wynik():
        while a.analizuje:
            a.tik()
            qapp.processEvents()
            time.sleep(0.002)
        czekaj()

    czekaj()
    st = pomiar.Stoper("pyside6")
    st.dodaj("start_okna", pomiar.ms_od_startu_procesu())
    czekaj_na_wynik()
    st.dodaj("start_do_wyniku", pomiar.ms_od_startu_procesu())
    st.dodatkowe["skala_dpi"] = round(a.okno.devicePixelRatioF(), 2)
    for _ in range(5):
        for klucz in ("rec", "res", "maps", "log", "set", "help"):
            st.zmierz("zakladka_" + klucz, lambda k=klucz: a.zakladki.select(k), czekaj)
    a.zakladki.select("res")
    czekaj()
    for kierunek in (3, -3):
        for _ in range(15):
            def przewin(k=kierunek):
                pasek = a.zakladki.strona().verticalScrollBar()
                pasek.setValue(pasek.value() + k * 20)
            st.zmierz("przewiniecie", przewin, czekaj)
    for nazwa in ("jasny", "ciemny", "jasny", "ciemny"):
        st.zmierz("motyw", lambda n=nazwa: a.zmien_motyw(n), czekaj)
    for _ in range(3):
        st.zmierz("analiza_z_wynikiem", a.uruchom_analize, czekaj_na_wynik)
    for kod in ("en", "pl"):
        st.zmierz("jezyk", lambda k=kod: a.zmien_jezyk(k), czekaj)
    st.zapisz()  # no print: the .exe has no console
    a.zakoncz()


if __name__ == "__main__":
    main()
