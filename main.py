#!/usr/bin/env python3
"""Manager de cheltuieli – versiune pentru telefon (Kivy).

Pe PC:      pip install kivy   apoi   python main.py
Pe Android: vezi buildozer.spec (se compilează în APK).
Datele se salvează în SQLite, în folderul privat al aplicației.
"""
import csv
import io
import math
import os
import sqlite3
from datetime import date, timedelta

from kivy.animation import Animation
from kivy.app import App
from kivy.clock import Clock
from kivy.core.window import Window
from kivy.graphics import Color, Ellipse, Line, RoundedRectangle
from kivy.metrics import dp, sp
from kivy.properties import ListProperty, NumericProperty
from kivy.uix.behaviors import ButtonBehavior
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.floatlayout import FloatLayout
from kivy.uix.gridlayout import GridLayout
from kivy.uix.label import Label
from kivy.uix.modalview import ModalView
from kivy.uix.scrollview import ScrollView
from kivy.uix.textinput import TextInput
from kivy.uix.widget import Widget
from kivy.utils import get_color_from_hex as hx, platform

# ---------- culori ----------
BG, CARD, CARD2 = "#0b0d17", "#151829", "#1e2238"
TEXT, MUTED = "#f1f2fb", "#8a8fb2"
VIOLET, ROZ, CYAN = "#7c5cff", "#ff5fa2", "#38d6f5"
VERDE, GALBEN, ROSU = "#34e0a1", "#ffc247", "#ff5c72"

LUNI = ["Ianuarie", "Februarie", "Martie", "Aprilie", "Mai", "Iunie", "Iulie",
        "August", "Septembrie", "Octombrie", "Noiembrie", "Decembrie"]
CATEGORII = {"mancare": "#ff8a5c", "transport": CYAN, "facturi": VIOLET,
             "distractie": ROZ, "sanatate": VERDE, "altele": GALBEN}

Window.clearcolor = hx(BG)
Window.softinput_mode = "pan"  # tastatura nu acoperă câmpul activ
if platform not in ("android", "ios"):
    Window.size = (400, 800)  # dimensiune de telefon, doar pentru test pe PC


# ---------- baza de date ----------
def conectare(cale):
    conn = sqlite3.connect(cale)
    conn.row_factory = sqlite3.Row
    conn.execute(
        """CREATE TABLE IF NOT EXISTS cheltuieli (
               id INTEGER PRIMARY KEY AUTOINCREMENT,
               data TEXT NOT NULL,
               suma REAL NOT NULL CHECK (suma > 0),
               categorie TEXT NOT NULL,
               descriere TEXT DEFAULT ''
           )"""
    )
    conn.execute(
        "CREATE TABLE IF NOT EXISTS setari (cheie TEXT PRIMARY KEY, valoare TEXT)"
    )
    return conn


def total_luna(conn, luna):
    rand = conn.execute(
        "SELECT COALESCE(SUM(suma), 0) AS t FROM cheltuieli WHERE data LIKE ?",
        (luna + "%",),
    ).fetchone()
    return rand["t"]


def citeste_buget(conn):
    rand = conn.execute("SELECT valoare FROM setari WHERE cheie='buget'").fetchone()
    return float(rand["valoare"]) if rand else None


# ---------- utilitare ----------
def amesteca(c1, c2, t):
    a = [int(c1[i:i + 2], 16) for i in (1, 3, 5)]
    b = [int(c2[i:i + 2], 16) for i in (1, 3, 5)]
    return "#%02x%02x%02x" % tuple(round(x + (y - x) * t) for x, y in zip(a, b))


def lei(v):
    return f"{v:,.2f}".replace(",", " ") + " lei"


def etichet(text="", size=14, color=TEXT, bold=False, halign="left", **kw):
    """Label cu text aliniat și împărțit pe rânduri în funcție de lățime."""
    lb = Label(text=text, font_size=sp(size), color=hx(color), bold=bold,
               halign=halign, valign="middle", **kw)
    lb.bind(size=lambda w, s: setattr(w, "text_size", s))
    return lb


# ---------- componente ----------
class Rounded(BoxLayout):
    """BoxLayout cu fundal rotunjit."""
    bg = ListProperty([0, 0, 0, 1])
    radius = NumericProperty(dp(18))

    def __init__(self, **kw):
        super().__init__(**kw)
        with self.canvas.before:
            self._c = Color(*self.bg)
            self._r = RoundedRectangle(pos=self.pos, size=self.size, radius=[self.radius])
        self.bind(pos=self._upd, size=self._upd, bg=self._upd, radius=self._upd)

    def _upd(self, *_):
        self._c.rgba = self.bg
        self._r.pos, self._r.size = self.pos, self.size
        self._r.radius = [self.radius]


class Card(Rounded):
    """Card vertical a cărui înălțime se potrivește conținutului."""

    def __init__(self, **kw):
        kw.setdefault("orientation", "vertical")
        kw.setdefault("size_hint_y", None)
        kw.setdefault("padding", dp(16))
        kw.setdefault("spacing", dp(8))
        kw.setdefault("bg", hx(CARD))
        super().__init__(**kw)
        self.bind(minimum_height=self.setter("height"))


class RBtn(ButtonBehavior, Label):
    """Buton rotunjit, se luminează când e apăsat."""
    bg = ListProperty([1, 1, 1, 1])
    radius = NumericProperty(dp(14))

    def __init__(self, **kw):
        kw.setdefault("bold", True)
        kw.setdefault("font_size", sp(14))
        kw.setdefault("color", hx("#ffffff"))
        super().__init__(**kw)
        with self.canvas.before:
            self._c = Color(*self.bg)
            self._r = RoundedRectangle(pos=self.pos, size=self.size, radius=[self.radius])
        self.bind(pos=self._upd, size=self._upd, bg=self._upd,
                  radius=self._upd, state=self._upd)

    def _upd(self, *_):
        k = .25 if self.state == "down" else 0
        r, g, b, a = self.bg
        self._c.rgba = (r + (1 - r) * k, g + (1 - g) * k, b + (1 - b) * k, a)
        self._r.pos, self._r.size = self.pos, self.size
        self._r.radius = [self.radius]


class DecInput(TextInput):
    """Acceptă doar cifre și o singură zecimală (virgula devine punct)."""

    def insert_text(self, s, from_undo=False):
        s = "".join("." if ch == "," else ch for ch in s if ch.isdigit() or ch in ".,")
        if "." in self.text:
            s = s.replace(".", "")
        s = s.replace(".", "", max(0, s.count(".") - 1))
        return super().insert_text(s, from_undo=from_undo)


class Field(Rounded):
    """Câmp de text cu fundal rotunjit."""

    def __init__(self, hint="", numeric=False, text="", **kw):
        super().__init__(bg=hx(CARD2), radius=dp(12), size_hint_y=None,
                         height=dp(48), padding=[dp(14), 0], **kw)
        cls = DecInput if numeric else TextInput
        self.input = cls(hint_text=hint, text=text, multiline=False,
                         background_normal="", background_active="",
                         background_color=(0, 0, 0, 0), foreground_color=hx(TEXT),
                         hint_text_color=hx(MUTED), cursor_color=hx(VIOLET),
                         font_size=sp(16), padding=[0, dp(13), 0, dp(13)])
        self.add_widget(self.input)


class Ring(FloatLayout):
    """Inel de progres față de buget."""
    frac = NumericProperty(0)

    def __init__(self, **kw):
        super().__init__(**kw)
        self.pct = etichet("—", 22, TEXT, True, "center")
        self.sub = etichet("din buget", 10, MUTED, False, "center")
        box = BoxLayout(orientation="vertical", size_hint=(.7, .4),
                        pos_hint={"center_x": .5, "center_y": .5})
        box.add_widget(self.pct)
        box.add_widget(self.sub)
        self.add_widget(box)
        self.bind(pos=self.draw, size=self.draw, frac=self.draw)

    def draw(self, *_):
        f = min(max(self.frac, 0), 1)
        col = (amesteca(VERDE, GALBEN, f / .8) if f < .8
               else amesteca(GALBEN, ROSU, (f - .8) / .2))
        cx, cy = self.center
        r = min(self.width, self.height) / 2 - dp(8)
        self.canvas.before.clear()
        with self.canvas.before:
            Color(*hx(CARD2))
            Line(circle=(cx, cy, r), width=dp(7))
            if f > 0:
                Color(*hx(col))
                Line(circle=(cx, cy, r, 0, 360 * f), width=dp(7), cap="round")


class HBar(Widget):
    """Bară orizontală animată pentru o categorie."""
    frac = NumericProperty(0)
    col = ListProperty([1, 1, 1, 1])

    def __init__(self, **kw):
        super().__init__(**kw)
        self.bind(pos=self.draw, size=self.draw, frac=self.draw, col=self.draw)

    def draw(self, *_):
        h = dp(12)
        y = self.center_y - h / 2
        self.canvas.clear()
        with self.canvas:
            Color(*hx(CARD2))
            RoundedRectangle(pos=(self.x, y), size=(self.width, h), radius=[h / 2])
            if self.frac > 0:
                Color(*self.col)
                RoundedRectangle(pos=(self.x, y),
                                 size=(max(self.width * self.frac, h), h), radius=[h / 2])


class Badge(Label):
    """Cerc colorat cu inițiala categoriei."""
    bg = ListProperty([1, 1, 1, 1])

    def __init__(self, **kw):
        super().__init__(**kw)
        with self.canvas.before:
            self._c = Color(*self.bg)
            self._e = Ellipse(pos=self.pos, size=(0, 0))
        self.bind(pos=self._upd, size=self._upd)

    def _upd(self, *_):
        d = min(self.width, self.height, dp(38))
        self._c.rgba = self.bg
        self._e.size = (d, d)
        self._e.pos = (self.center_x - d / 2, self.center_y - d / 2)


class TxRow(ButtonBehavior, Rounded):
    """Un rând din lista de tranzacții."""


class Toast(Rounded):
    """Notificare scurtă, în partea de sus."""

    def __init__(self, text, col, **kw):
        super().__init__(bg=hx(col), radius=dp(16), size_hint=(None, None),
                         padding=[dp(20), dp(12)], **kw)
        lb = Label(text=text, color=hx(BG), bold=True, font_size=sp(14),
                   halign="center", text_size=(Window.width - dp(80), None))
        lb.texture_update()
        w, h = lb.texture_size
        lb.size_hint = (None, None)
        lb.size = (w, h)
        self.add_widget(lb)
        self.size = (w + dp(40), h + dp(24))


# ---------- aplicația ----------
class CheltuieliApp(App):
    def build(self):
        self.title = "Manager de cheltuieli"
        self.icon = "icon.png"
        os.makedirs(self.user_data_dir, exist_ok=True)
        cale = os.environ.get("CHELTUIELI_DB") or os.path.join(
            self.user_data_dir, "cheltuieli.db")
        self.conn = conectare(cale)
        azi = date.today()
        self.an, self.luna = azi.year, azi.month
        self.cat = "mancare"
        self._toast = None

        radacina = BoxLayout(orientation="vertical", spacing=dp(10),
                             padding=[0, dp(10), 0, 0])

        # bara de sus
        sus = BoxLayout(size_hint_y=None, height=dp(44), spacing=dp(8),
                        padding=[dp(14), 0])
        sus.add_widget(etichet("Cheltuieli", 22, TEXT, True))
        sus.add_widget(RBtn(text="Buget", bg=hx(CARD2), size_hint_x=None, width=dp(76),
                            on_release=lambda *_: self.seteaza_buget()))
        sus.add_widget(RBtn(text="Export", bg=hx(CYAN), color=hx(BG), size_hint_x=None,
                            width=dp(76), on_release=lambda *_: self.exporta()))
        radacina.add_widget(sus)

        # navigare între luni
        nav = BoxLayout(size_hint_y=None, height=dp(44), spacing=dp(8),
                        padding=[dp(14), 0])
        nav.add_widget(RBtn(text="<", bg=hx(CARD2), font_size=sp(20), size_hint_x=None,
                            width=dp(48), on_release=lambda *_: self.schimba_luna(-1)))
        self.t_luna = etichet("", 17, TEXT, True, "center")
        nav.add_widget(self.t_luna)
        nav.add_widget(RBtn(text=">", bg=hx(CARD2), font_size=sp(20), size_hint_x=None,
                            width=dp(48), on_release=lambda *_: self.schimba_luna(1)))
        radacina.add_widget(nav)

        # zona derulabilă
        zona = FloatLayout()
        scroll = ScrollView(bar_width=dp(3), scroll_type=["bars", "content"])
        self.content = BoxLayout(orientation="vertical", size_hint_y=None,
                                 spacing=dp(12), padding=[dp(14), 0, dp(14), dp(96)])
        self.content.bind(minimum_height=self.content.setter("height"))
        scroll.add_widget(self.content)
        zona.add_widget(scroll)
        zona.add_widget(RBtn(text="+", font_size=sp(32), bg=hx(VIOLET), radius=dp(30),
                             size_hint=(None, None), size=(dp(60), dp(60)),
                             pos_hint={"right": .97, "y": .03},
                             on_release=lambda *_: self.formular()))
        radacina.add_widget(zona)

        self._card_sumar()
        self._card_categorii()
        antet = BoxLayout(size_hint_y=None, height=dp(30))
        antet.add_widget(etichet("Tranzacții", 16, TEXT, True))
        self.t_nr = etichet("", 12, MUTED, False, "right")
        antet.add_widget(self.t_nr)
        self.content.add_widget(antet)
        self.tx_box = BoxLayout(orientation="vertical", size_hint_y=None, spacing=dp(8))
        self.tx_box.bind(minimum_height=self.tx_box.setter("height"))
        self.content.add_widget(self.tx_box)

        self.reimprospateaza()
        return radacina

    def on_pause(self):
        return True  # nu închide aplicația când mergi în alt ecran

    def on_stop(self):
        self.conn.close()

    # ---------- construire carduri ----------
    def _card_sumar(self):
        card = Card()
        rand = BoxLayout(size_hint_y=None, height=dp(140), spacing=dp(8))
        self.ring = Ring(size_hint_x=None, width=dp(130))
        rand.add_widget(self.ring)
        dr = BoxLayout(orientation="vertical", spacing=dp(2))
        self.val = {}
        for cheie, titlu in [("total", "CHELTUIT"), ("buget", "BUGET"),
                             ("ramas", "RĂMAS")]:
            bloc = BoxLayout(orientation="vertical")
            bloc.add_widget(etichet(titlu, 10, MUTED, True, size_hint_y=.35))
            self.val[cheie] = etichet("", 18, TEXT, True, size_hint_y=.65)
            bloc.add_widget(self.val[cheie])
            dr.add_widget(bloc)
        rand.add_widget(dr)
        card.add_widget(rand)
        self.content.add_widget(card)

    def _card_categorii(self):
        card = Card()
        card.add_widget(etichet("Pe categorii", 16, TEXT, True,
                                size_hint_y=None, height=dp(28)))
        self.bare = {}
        for nume, culoare in CATEGORII.items():
            rand = BoxLayout(size_hint_y=None, height=dp(30), spacing=dp(8))
            rand.add_widget(etichet(nume.capitalize(), 12, MUTED, False,
                                    size_hint_x=None, width=dp(78)))
            bara = HBar(col=hx(culoare))
            rand.add_widget(bara)
            val = etichet("", 12, TEXT, True, "right", size_hint_x=None, width=dp(58))
            rand.add_widget(val)
            card.add_widget(rand)
            self.bare[nume] = (bara, val)
        self.content.add_widget(card)

    # ---------- logică ----------
    @property
    def luna_str(self):
        return f"{self.an:04d}-{self.luna:02d}"

    def schimba_luna(self, delta):
        total = self.an * 12 + self.luna - 1 + delta
        self.an, self.luna = total // 12, total % 12 + 1
        self.reimprospateaza()

    def reimprospateaza(self):
        self.t_luna.text = f"{LUNI[self.luna - 1]} {self.an}"
        like = self.luna_str + "%"

        total = total_luna(self.conn, self.luna_str)
        buget = citeste_buget(self.conn) or 0.0
        ramas = buget - total if buget else 0.0
        frac = total / buget if buget else 0.0
        self.val["total"].text = lei(total)
        self.val["buget"].text = lei(buget)
        self.val["buget"].color = hx(VIOLET)
        self.val["ramas"].text = lei(ramas)
        self.val["ramas"].color = hx(ROSU if ramas < 0 else VERDE)
        self.ring.pct.text = f"{frac * 100:.0f}%" if buget else "—"
        Animation.cancel_all(self.ring, "frac")
        Animation(frac=frac, d=.8, t="out_quart").start(self.ring)

        # categorii
        sume = {}
        for r in self.conn.execute(
                "SELECT categorie, SUM(suma) FROM cheltuieli WHERE data LIKE ? "
                "GROUP BY categorie", (like,)):
            cat = r[0] if r[0] in CATEGORII else "altele"
            sume[cat] = sume.get(cat, 0) + r[1]
        maxim = max(sume.values(), default=0) or 1
        for i, (nume, (bara, val)) in enumerate(self.bare.items()):
            v = sume.get(nume, 0)
            val.text = f"{v:.0f}" if v else ""
            Animation.cancel_all(bara, "frac")
            bara.frac = 0
            (Animation(d=i * .05) + Animation(frac=v / maxim, d=.6, t="out_cubic")).start(bara)

        # tranzactii
        randuri = self.conn.execute(
            "SELECT * FROM cheltuieli WHERE data LIKE ? ORDER BY data DESC, id DESC",
            (like,)).fetchall()
        self.t_nr.text = f"{len(randuri)} în această lună"
        self.tx_box.clear_widgets()
        if not randuri:
            gol = Card(bg=hx(CARD))
            gol.add_widget(etichet("Nicio cheltuială în această lună", 15, TEXT, True,
                                   "center", size_hint_y=None, height=dp(28)))
            gol.add_widget(etichet("Apasă + ca să o adaugi pe prima", 12, MUTED, False,
                                   "center", size_hint_y=None, height=dp(22)))
            self.tx_box.add_widget(gol)
            return
        for i, r in enumerate(randuri):
            rand = self._rand_tranzactie(r)
            if i < 12:  # rândurile apar pe rând
                rand.opacity = 0
                (Animation(d=i * .04) + Animation(opacity=1, d=.25)).start(rand)
            self.tx_box.add_widget(rand)

    def _rand_tranzactie(self, r):
        culoare = CATEGORII.get(r["categorie"], GALBEN)
        rand = TxRow(bg=hx(CARD), radius=dp(14), size_hint_y=None, height=dp(62),
                     padding=[dp(12), dp(6)], spacing=dp(10),
                     on_release=lambda *_: self.sterge(r["id"]))
        rand.add_widget(Badge(text=r["categorie"][:1].upper(), bold=True,
                              font_size=sp(14), color=hx(culoare), size_hint_x=None,
                              width=dp(40), bg=hx(amesteca(CARD, culoare, .25))))
        centru = BoxLayout(orientation="vertical")
        desc = r["descriere"] or r["categorie"].capitalize()
        centru.add_widget(etichet(desc[:40], 14, TEXT, True))
        centru.add_widget(etichet(f"{r['categorie'].capitalize()}  ·  {r['data']}",
                                  11, MUTED))
        rand.add_widget(centru)
        rand.add_widget(etichet("-" + lei(r["suma"]), 14, TEXT, True, "right",
                                size_hint_x=None, width=dp(105)))
        return rand

    # ---------- ferestre ----------
    def _modal(self, card):
        mv = ModalView(size_hint=(.92, None), background="", background_color=(0, 0, 0, 0),
                       overlay_color=(0, 0, 0, .65))
        mv.add_widget(card)
        mv.height = card.height
        card.bind(height=mv.setter("height"))
        return mv

    def _dialog(self, titlu, text=None, hint=None, ok="OK", ok_col=VIOLET,
                on_ok=None, numeric=False):
        card = Card()
        card.add_widget(etichet(titlu, 18, TEXT, True, size_hint_y=None, height=dp(30)))
        if text:
            card.add_widget(etichet(text, 14, MUTED, size_hint_y=None, height=dp(44)))
        camp = None
        if hint:
            camp = Field(hint, numeric=numeric)
            card.add_widget(camp)
        butoane = BoxLayout(size_hint_y=None, height=dp(46), spacing=dp(10))
        mv = self._modal(card)
        butoane.add_widget(RBtn(text="Anulează", bg=hx(CARD2),
                                on_release=lambda *_: mv.dismiss()))

        def confirma(*_):
            if on_ok(camp.input.text if camp else None) is not False:
                mv.dismiss()
        butoane.add_widget(RBtn(text=ok, bg=hx(ok_col), on_release=confirma))
        card.add_widget(butoane)
        mv.open()
        if camp:
            Clock.schedule_once(lambda dt: setattr(camp.input, "focus", True), .25)

    def formular(self):
        card = Card()
        card.add_widget(etichet("Cheltuială nouă", 18, TEXT, True,
                                size_hint_y=None, height=dp(30)))
        e_suma = Field("Sumă (lei)", numeric=True)
        card.add_widget(e_suma)

        grila = GridLayout(cols=3, size_hint_y=None, height=dp(84), spacing=dp(8))
        chips = {}

        def alege(nume):
            self.cat = nume
            for n, (b, c) in chips.items():
                b.bg = hx(c) if n == nume else hx(CARD2)
                b.color = hx(BG) if n == nume else hx(TEXT)
        for nume, culoare in CATEGORII.items():
            b = RBtn(text=nume.capitalize(), font_size=sp(12), radius=dp(12),
                     on_release=lambda _, n=nume: alege(n))
            chips[nume] = (b, culoare)
            grila.add_widget(b)
        alege(self.cat)
        card.add_widget(grila)

        rand_data = BoxLayout(size_hint_y=None, height=dp(48), spacing=dp(8))
        e_data = Field("AAAA-LL-ZZ", text=date.today().isoformat())
        rand_data.add_widget(e_data)
        rand_data.add_widget(RBtn(text="Azi", bg=hx(CARD2), size_hint_x=None, width=dp(54),
                                  on_release=lambda *_: setattr(
                                      e_data.input, "text", date.today().isoformat())))
        rand_data.add_widget(RBtn(text="Ieri", bg=hx(CARD2), size_hint_x=None, width=dp(54),
                                  on_release=lambda *_: setattr(
                                      e_data.input, "text",
                                      (date.today() - timedelta(days=1)).isoformat())))
        card.add_widget(rand_data)
        e_desc = Field("Descriere (opțional)")
        card.add_widget(e_desc)

        mv = self._modal(card)

        def adauga(*_):
            if self.adauga(e_suma.input.text, e_data.input.text, e_desc.input.text):
                mv.dismiss()
        e_suma.input.bind(on_text_validate=adauga)
        e_desc.input.bind(on_text_validate=adauga)
        card.add_widget(RBtn(text="Adaugă cheltuiala", bg=hx(VIOLET), size_hint_y=None,
                             height=dp(48), on_release=adauga))
        mv.open()
        Clock.schedule_once(lambda dt: setattr(e_suma.input, "focus", True), .25)

    def adauga(self, suma_txt, data_txt, desc):
        try:
            suma = round(float(suma_txt.replace(",", ".")), 2)
            if not 0 < suma < math.inf:
                raise ValueError
        except ValueError:
            self.toast("Introdu o sumă validă (număr pozitiv)", ROSU)
            return False
        try:
            data = date.fromisoformat(data_txt.strip())
        except ValueError:
            self.toast("Data trebuie să fie AAAA-LL-ZZ", ROSU)
            return False
        self.conn.execute(
            "INSERT INTO cheltuieli (data, suma, categorie, descriere) VALUES (?,?,?,?)",
            (data.isoformat(), suma, self.cat, desc.strip()))
        self.conn.commit()
        self.an, self.luna = data.year, data.month
        self.reimprospateaza()
        buget = citeste_buget(self.conn)
        total = total_luna(self.conn, self.luna_str)
        if buget and total > buget:
            self.toast("Buget depășit!", ROSU)
        elif buget and total >= .8 * buget:
            self.toast("Ai consumat peste 80% din buget", GALBEN)
        else:
            self.toast(f"Adăugat {lei(suma)}")
        return True

    def sterge(self, rid):
        def ok(_):
            self.conn.execute("DELETE FROM cheltuieli WHERE id = ?", (rid,))
            self.conn.commit()
            self.reimprospateaza()
            self.toast("Tranzacție ștearsă", CYAN)
        self._dialog("Ștergi tranzacția?", "Acțiunea nu poate fi anulată.",
                     ok="Șterge", ok_col=ROSU, on_ok=ok)

    def seteaza_buget(self):
        def ok(txt):
            try:
                val = float(txt.replace(",", "."))
                if val < 1:
                    raise ValueError
            except ValueError:
                self.toast("Introdu un buget valid (minim 1)", ROSU)
                return False
            self.conn.execute(
                "INSERT OR REPLACE INTO setari (cheie, valoare) VALUES ('buget', ?)",
                (str(val),))
            self.conn.commit()
            self.reimprospateaza()
            self.toast(f"Buget setat: {lei(val)}", VIOLET)
        self._dialog("Buget lunar", hint="Buget lunar (lei)", ok="Salvează",
                     on_ok=ok, numeric=True)

    def exporta(self):
        randuri = self.conn.execute("SELECT * FROM cheltuieli ORDER BY data").fetchall()
        buf = io.StringIO()
        w = csv.writer(buf)
        w.writerow(["id", "data", "suma", "categorie", "descriere"])
        for r in randuri:
            w.writerow([r["id"], r["data"], r["suma"], r["categorie"], r["descriere"]])
        try:
            if platform == "android":
                # meniul de partajare: Drive, e-mail, WhatsApp, Salvare etc.
                from jnius import autoclass
                Intent = autoclass("android.content.Intent")
                String = autoclass("java.lang.String")
                activitate = autoclass("org.kivy.android.PythonActivity").mActivity
                intent = Intent(Intent.ACTION_SEND)
                intent.setType("text/plain")
                intent.putExtra(Intent.EXTRA_SUBJECT, String("cheltuieli.csv"))
                intent.putExtra(Intent.EXTRA_TEXT, String(buf.getvalue()))
                activitate.startActivity(Intent.createChooser(intent, String("Exportă CSV")))
            else:
                cale = os.path.join(os.path.expanduser("~"), "cheltuieli.csv")
                with open(cale, "w", newline="", encoding="utf-8") as f:
                    f.write(buf.getvalue())
                self.toast(f"Salvat în {cale}", CYAN)
                return
        except Exception as e:  # noqa: BLE001
            self.toast(f"Export eșuat: {e}", ROSU)
            return
        self.toast(f"Exportate {len(randuri)} înregistrări", CYAN)

    # ---------- notificare ----------
    def toast(self, mesaj, culoare=VERDE):
        if self._toast is not None:
            Animation.cancel_all(self._toast)
            Window.remove_widget(self._toast)
        t = self._toast = Toast(mesaj, culoare)
        ascuns = Window.height + dp(10)
        t.x, t.y = (Window.width - t.width) / 2, ascuns
        Window.add_widget(t)

        def gata(*_):
            Window.remove_widget(t)
            if self._toast is t:
                self._toast = None
        anim = (Animation(y=Window.height - t.height - dp(44), d=.4, t="out_back")
                + Animation(d=1.8) + Animation(y=ascuns, d=.3))
        anim.bind(on_complete=gata)
        anim.start(t)


if __name__ == "__main__":
    CheltuieliApp().run()
