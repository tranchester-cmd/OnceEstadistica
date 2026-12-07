"""
ONCE Estadística para Android (Kivy)
Autor: Luis Tranche Casado

Pantallas:
  inicio   frecuencias por posición, número «probable», más atrasado, propuesta de la IA y prueba de azar
  pegar    añadir resultados pegados a mano
  bombo    bombo de bolas animado (al azar o el número que elijas)
  valor    valor esperado del cupón
Los cálculos están en nucleo_once.py, aprendizaje_once.py y valor_calc.py (los mismos del escritorio).
"""

import json
import math
import os
import random
import secrets
import threading
from pathlib import Path

try:
    import certifi
    os.environ.setdefault("SSL_CERT_FILE", certifi.where())
except Exception:
    pass

from kivy.app import App
from kivy.clock import Clock
from kivy.core.text import Label as CoreLabel
from kivy.core.window import Window
from kivy.graphics import Color, Ellipse, Line, Rectangle, RoundedRectangle
from kivy.metrics import dp, sp
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.button import Button
from kivy.uix.checkbox import CheckBox
from kivy.uix.gridlayout import GridLayout
from kivy.uix.label import Label
from kivy.uix.screenmanager import Screen, ScreenManager, SlideTransition
from kivy.uix.scrollview import ScrollView
from kivy.uix.textinput import TextInput
from kivy.uix.togglebutton import ToggleButton
from kivy.uix.widget import Widget
from kivy.utils import get_color_from_hex as hexc

import aprendizaje_once as ia
import nucleo_once as N
import valor_calc as V

BG, CARD, LINE = "#0e1217", "#141a22", "#2a3544"
TEXT, MUTED, DIM, BLUE, PURPLE, GREEN = "#d5dde8", "#8fa0b5", "#6d7b8c", "#4aa8ff", "#b48cff", "#2ecc71"
Window.clearcolor = hexc(BG)


def col(text, hex_):
    return f"[color={hex_}]{text}[/color]"


def fmt(iso):
    y, m, d = iso.split("-")
    return f"{d}/{m}/{y}"


def eur(v, dec=2):
    return f"{v:,.{dec}f}".replace(",", "X").replace(".", ",").replace("X", ".")


class Txt(Label):
    """Texto que se parte en líneas y ocupa su altura."""

    def __init__(self, text="", size=13, color=TEXT, halign="left", bold=False, **kw):
        super().__init__(text=text, markup=True, font_size=sp(size), color=hexc(color), halign=halign,
                         valign="middle", bold=bold, size_hint_y=None, **kw)
        self.bind(width=lambda *a: setattr(self, "text_size", (self.width, None)),
                  texture_size=lambda *a: setattr(self, "height", self.texture_size[1] + dp(4)))


class Btn(Button):
    def __init__(self, text, **kw):
        kw.setdefault("size_hint_y", None)
        kw.setdefault("height", dp(42))
        super().__init__(text=text, font_size=sp(13), background_normal="", background_down="",
                         background_color=hexc("#1a2330"), color=hexc(TEXT), **kw)


class Tog(ToggleButton):
    def __init__(self, text, group, **kw):
        super().__init__(text=text, group=group, font_size=sp(13), size_hint_y=None, height=dp(40),
                         background_normal="", background_down="", allow_no_selection=False, **kw)
        self.bind(state=self._paint)
        self._paint()

    def _paint(self, *a):
        on = self.state == "down"
        self.background_color = hexc("#2d5f8f" if on else "#141a22")
        self.color = hexc("#ffffff" if on else MUTED)


class Panel(BoxLayout):
    def __init__(self, bg=CARD, border=LINE, **kw):
        kw.setdefault("orientation", "vertical")
        kw.setdefault("padding", dp(10))
        kw.setdefault("spacing", dp(4))
        super().__init__(size_hint_y=None, **kw)
        self.bind(minimum_height=self.setter("height"))
        with self.canvas.before:
            Color(*hexc(border))
            self._b = RoundedRectangle(radius=[dp(7)])
            Color(*hexc(bg))
            self._r = RoundedRectangle(radius=[dp(6)])
        self.bind(pos=self._upd, size=self._upd)

    def _upd(self, *a):
        self._b.pos, self._b.size = self.pos, self.size
        self._r.pos, self._r.size = (self.x + 1, self.y + 1), (self.width - 2, self.height - 2)


def entry(text="", hint="", numeric=False, **kw):
    return TextInput(text=text, hint_text=hint, multiline=False, font_size=sp(14), size_hint_y=None,
                     height=dp(40), background_normal="", background_active="",
                     background_color=hexc("#141a22"), foreground_color=hexc(TEXT),
                     hint_text_color=hexc(DIM), cursor_color=hexc(BLUE),
                     input_filter="int" if numeric else None, **kw)


def scroller():
    sv = ScrollView(do_scroll_x=False, bar_width=dp(4))
    box = BoxLayout(orientation="vertical", size_hint_y=None, padding=dp(10), spacing=dp(8))
    box.bind(minimum_height=box.setter("height"))
    sv.add_widget(box)
    return sv, box


def top_bar(title, back=None):
    bar = BoxLayout(size_hint_y=None, height=dp(48), padding=(dp(8), dp(4)), spacing=dp(6))
    with bar.canvas.before:
        Color(*hexc("#0b0f14"))
        rr = Rectangle()
    bar.bind(pos=lambda w, v: setattr(rr, "pos", v), size=lambda w, v: setattr(rr, "size", v))
    if back:
        b = Btn("‹ Volver", size_hint_x=None, width=dp(90), height=dp(40))
        b.bind(on_release=lambda *a: back())
        bar.add_widget(b)
    bar.add_widget(Label(text=f"[b]{title}[/b]", markup=True, font_size=sp(16), color=hexc(TEXT),
                         halign="left", valign="middle", text_size=(None, None)))
    return bar


# ─────────────────────────── INICIO ───────────────────────────

class HomeScreen(Screen):
    def __init__(self, app, **kw):
        super().__init__(name="home", **kw)
        self.app = app
        root = BoxLayout(orientation="vertical")
        root.add_widget(top_bar("ONCE Estadística"))
        sv, box = scroller()
        root.add_widget(sv)
        self.add_widget(root)

        games = BoxLayout(size_hint_y=None, height=dp(40), spacing=dp(6))
        self.tog = {}
        for k, label in N.GAMES:
            t = Tog("Cuponazo" if k == "cuponazo" else "Sueldazo finde", "juego",
                    state="down" if k == app.game else "normal")
            t.bind(on_release=lambda w, k=k: self.set_game(k))
            self.tog[k] = t
            games.add_widget(t)
        box.add_widget(games)

        g = GridLayout(cols=2, spacing=dp(6), size_hint_y=None, height=dp(90))
        self.dl = Btn("Descargar histórico")
        self.dl.bind(on_release=lambda *a: app.download())
        g.add_widget(self.dl)
        b = Btn("Pegar resultados")
        b.bind(on_release=lambda *a: app.go("paste"))
        g.add_widget(b)
        b = Btn("Bombo de bolas")
        b.bind(on_release=lambda *a: app.go("bombo"))
        g.add_widget(b)
        b = Btn("Valor esperado")
        b.bind(on_release=lambda *a: app.go("valor"))
        g.add_widget(b)
        box.add_widget(g)

        self.info = Txt("", 12, MUTED)
        box.add_widget(self.info)

        nums = Panel()
        self.hot = Txt("-----", 28, BLUE, "center", True)
        self.cold = Txt("-----", 22, PURPLE, "center", True)
        self.ai = Txt("-----", 28, GREEN, "center", True)
        for title, w in (("Número «probable» (cifra más salida en cada posición)", self.hot),
                         ("Más atrasado (menos salido)", self.cold),
                         ("Propuesta de la IA (aprende sorteo a sorteo)", self.ai)):
            nums.add_widget(Txt(title, 11, MUTED, "center"))
            nums.add_widget(w)
        box.add_widget(nums)

        aip = Panel(bg="#101b16", border="#1f5a3a")
        self.ai_info = Txt("", 12)
        aip.add_widget(self.ai_info)
        box.add_widget(aip)

        tp = Panel(padding=dp(6))
        tp.add_widget(Txt("Veces que ha salido cada cifra en cada posición (toca una celda)", 11, MUTED))
        self.grid = GridLayout(cols=6, size_hint_y=None, spacing=1)
        self.grid.bind(minimum_height=self.grid.setter("height"))
        self.cells = {}
        for txt in [""] + [f"{i}ª" for i in range(1, 6)]:
            self.grid.add_widget(Label(text=txt, font_size=sp(11), color=hexc(MUTED), size_hint_y=None,
                                       height=dp(24), size_hint_x=0.45 if txt == "" else 1))
        for d in range(10):
            self.grid.add_widget(Label(text=str(d), font_size=sp(13), bold=True, color=hexc(MUTED),
                                       size_hint_y=None, height=dp(34), size_hint_x=0.45))
            for p in range(5):
                c = Button(text="", markup=True, font_size=sp(11), halign="center", size_hint_y=None,
                           height=dp(34), background_normal="", background_down="",
                           background_color=hexc("#10161d"), color=hexc(TEXT))
                c.bind(size=lambda w, v: setattr(w, "text_size", v))
                c.valign = "middle"
                c.bind(on_release=lambda w, d=d, p=p: self.cell_info(d, p))
                self.cells[(d, p)] = c
                self.grid.add_widget(c)
        tp.add_widget(self.grid)
        self.cell_msg = Txt("", 11, MUTED)
        tp.add_widget(self.cell_msg)
        box.add_widget(tp)

        self.test = Txt("", 11, MUTED)
        box.add_widget(self.test)
        box.add_widget(Txt("Cada sorteo es independiente: todos los números tienen la misma probabilidad "
                           "(1 entre 100.000). Las frecuencias pasadas no hacen más probable ningún número.",
                           10, DIM))
        clear = Btn("Borrar datos de este juego", height=dp(36))
        clear.background_color = hexc("#2a1416")
        clear.bind(on_release=lambda *a: self.ask_clear(clear))
        box.add_widget(clear)
        box.add_widget(Txt("Autor: Luis Tranche Casado", 11, MUTED, "right"))
        self.stats = None

    def ask_clear(self, btn):
        if btn.text.startswith("¿"):
            self.app.store.clear()
            btn.text = "Borrar datos de este juego"
            self.app.refresh("Datos borrados. ")
        else:
            btn.text = "¿Seguro? Toca otra vez para borrar"
            Clock.schedule_once(lambda dt: setattr(btn, "text", "Borrar datos de este juego"), 4)

    def set_game(self, k):
        if k != self.app.game:
            self.app.set_game(k)

    def cell_info(self, d, p):
        if not self.stats:
            return
        x = self.stats[p]
        ago = x["ago"][d]
        when = "nunca ha salido" if ago is None else f"última vez hace {ago} sorteo{'s' if ago != 1 else ''}"
        self.cell_msg.text = f"Cifra [b]{d}[/b] en la {p + 1}ª posición: {x['counts'][d]} veces · {when}"


# ─────────────────────────── PEGAR ───────────────────────────

class PasteScreen(Screen):
    def __init__(self, app, **kw):
        super().__init__(name="paste", **kw)
        self.app = app
        root = BoxLayout(orientation="vertical")
        root.add_widget(top_bar("Pegar resultados", back=lambda: app.go("home")))
        box = BoxLayout(orientation="vertical", padding=dp(10), spacing=dp(8))
        box.add_widget(Txt("Pega resultados copiados del histórico de juegosonce.es, de un periódico o de "
                           "una hoja de cálculo. Cada línea con su fecha y el número de 5 cifras, por ejemplo:\n"
                           "14/11/2026  24842  serie 130", 12, MUTED))
        self.txt = TextInput(font_size=sp(13), background_normal="", background_active="",
                             background_color=hexc("#141a22"), foreground_color=hexc(TEXT),
                             cursor_color=hexc(BLUE))
        box.add_widget(self.txt)
        b = Btn("Añadir resultados pegados")
        b.bind(on_release=lambda *a: self.add())
        box.add_widget(b)
        self.msg = Txt("", 12, MUTED)
        box.add_widget(self.msg)
        root.add_widget(box)
        self.add_widget(root)

    def add(self):
        found = N.parse_results(self.txt.text)
        added = self.app.store.add(found)
        self.txt.text = ""
        msg = f"{len(found)} resultados leídos, {added} nuevos añadidos. "
        self.msg.text = msg
        self.app.refresh(msg)


# ─────────────────────────── BOMBO ───────────────────────────

N_DRUMS = 5
SPIN_BEFORE, BETWEEN, DROP = 2.2, 1.7, 1.1
BALL_COLORS = ["#f4f4f4", "#ffd23f", "#4aa8ff", "#ff6b6b", "#7ed957",
               "#ff9f43", "#b48cff", "#2ee6c9", "#ff7ac6", "#c8d6e5"]


class Ball:
    __slots__ = ("digit", "x", "y", "vx", "vy", "out")

    def __init__(self, digit):
        self.digit = digit
        a, r = random.uniform(0, 2 * math.pi), random.uniform(0, 0.55)
        self.x, self.y = r * math.cos(a), r * math.sin(a)
        self.vx, self.vy = random.uniform(-0.5, 0.5), random.uniform(-0.5, 0.5)
        self.out = False


class Drum:
    def __init__(self):
        self.balls = [Ball(d) for d in range(10)]
        self.angle = self.omega = 0.0
        self.result, self.drop = None, None

    def reset(self):
        for b in self.balls:
            b.__init__(b.digit)
        self.result, self.drop = None, None


class DrumsView(Widget):
    """Los cinco bombos con física sencilla (la misma que en el ordenador). +y de la física hacia abajo."""
    BALL_R = 0.17

    def __init__(self, **kw):
        super().__init__(**kw)
        self.drums = [Drum() for _ in range(N_DRUMS)]
        self.t = self.t_start = 0.0
        self.plan, self.running, self.on_finished = [], False, None
        self.tex = {}
        self.ev = None

    def start_anim(self):
        if not self.ev:
            self.ev = Clock.schedule_interval(self.step, 1 / 50)

    def stop_anim(self):
        if self.ev:
            self.ev.cancel()
            self.ev = None

    def start(self, digits):
        for d in self.drums:
            d.reset()
            d.omega = 0.0
        self.running, self.t_start = True, self.t
        self.plan = [(SPIN_BEFORE + i * BETWEEN, i, digits[i]) for i in range(N_DRUMS)]

    def step(self, dt):
        dt = min(dt, 0.05)
        self.t += dt
        el = self.t - self.t_start
        for i, d in enumerate(self.drums):
            target = (5.5 + 0.4 * i) if (self.running and d.result is None and d.drop is None) else \
                (0.6 if not self.running else 0.0)
            d.omega += (target - d.omega) * min(1.0, dt * 2.5)
            d.angle += d.omega * dt
            self.move_balls(d, dt)
        if self.running:
            for item in list(self.plan):
                when, i, digit = item
                if el >= when:
                    self.plan.remove(item)
                    d = self.drums[i]
                    ball = next(b for b in d.balls if b.digit == digit)
                    ball.out = True
                    d.drop = (ball, self.t, (ball.x, ball.y))
            for d in self.drums:
                if d.drop and self.t - d.drop[1] >= DROP:
                    d.result, d.drop = d.drop[0].digit, None
            if not self.plan and all(d.result is not None for d in self.drums):
                self.running = False
                if self.on_finished:
                    self.on_finished([d.result for d in self.drums])
        self.draw()

    def move_balls(self, d, dt):
        g, R = 2.6, 1.0 - self.BALL_R
        inside = [b for b in d.balls if not b.out]
        for b in inside:
            b.vy += g * dt
            b.x += b.vx * dt
            b.y += b.vy * dt
            r = math.hypot(b.x, b.y)
            if r > R:
                nx, ny = b.x / r, b.y / r
                b.x, b.y = nx * R, ny * R
                vn = b.vx * nx + b.vy * ny
                if vn > 0:
                    b.vx -= 1.75 * vn * nx
                    b.vy -= 1.75 * vn * ny
                tx, ty = -ny, nx
                vt = b.vx * tx + b.vy * ty
                b.vx += (d.omega - vt) * 0.35 * tx
                b.vy += (d.omega - vt) * 0.35 * ty
                if d.omega > 2 and random.random() < 0.08:
                    b.vx += random.uniform(-1.2, 1.2)
                    b.vy -= random.uniform(1.0, 2.4)
        m = 2 * self.BALL_R
        for i in range(len(inside)):
            a = inside[i]
            for j in range(i + 1, len(inside)):
                c = inside[j]
                dx, dy = c.x - a.x, c.y - a.y
                dist = math.hypot(dx, dy)
                if 0 < dist < m:
                    nx, ny = dx / dist, dy / dist
                    over = (m - dist) / 2
                    a.x -= nx * over; a.y -= ny * over
                    c.x += nx * over; c.y += ny * over
                    rv = (c.vx - a.vx) * nx + (c.vy - a.vy) * ny
                    if rv < 0:
                        a.vx += rv * nx * 0.9; a.vy += rv * ny * 0.9
                        c.vx -= rv * nx * 0.9; c.vy -= rv * ny * 0.9
        for b in inside:
            b.vx *= 0.995
            b.vy *= 0.995

    def digit_tex(self, digit, px):
        key = (digit, int(px))
        if key not in self.tex:
            lb = CoreLabel(text=str(digit), font_size=max(8, int(px)), bold=True, color=(0.08, 0.08, 0.08, 1))
            lb.refresh()
            self.tex[key] = lb.texture
        return self.tex[key]

    def ball(self, x, y, r, digit):
        Color(0, 0, 0, 0.45)
        Ellipse(pos=(x - r - 0.5, y - r - 1), size=(2 * r + 1, 2 * r + 1))
        Color(*hexc(BALL_COLORS[digit]))
        Ellipse(pos=(x - r, y - r), size=(2 * r, 2 * r))
        Color(1, 1, 1, 0.55)
        Ellipse(pos=(x - r * 0.6, y + r * 0.1), size=(r * 0.6, r * 0.45))
        tex = self.digit_tex(digit, r * 1.2)
        Color(1, 1, 1, 1)
        Rectangle(texture=tex, size=tex.size, pos=(x - tex.width / 2, y - tex.height / 2))

    def draw(self):
        self.canvas.clear()
        W, H = self.width, self.height
        if W < 20:
            return
        gap = W / N_DRUMS
        rad = min(gap * 0.44, H * 0.30)
        cy = self.top - rad - dp(18)
        br = rad * self.BALL_R
        tray_h = br * 3.8
        tray_y = self.y + dp(14)
        tray_c = tray_y + tray_h / 2
        with self.canvas:
            Color(*hexc("#0f151e"))
            RoundedRectangle(pos=(self.x + gap * 0.1, tray_y), size=(W - gap * 0.2, tray_h), radius=[dp(10)])
            Color(*hexc("#3a4a5e"))
            Line(rounded_rectangle=(self.x + gap * 0.1, tray_y, W - gap * 0.2, tray_h, dp(10)), width=1.2)
            for i, d in enumerate(self.drums):
                cx = self.x + gap * (i + 0.5)
                Color(*hexc("#3a4a5e"))
                Line(points=[cx - br * 1.3, cy - rad, cx - br * 1.3, tray_y + tray_h], width=1)
                Line(points=[cx + br * 1.3, cy - rad, cx + br * 1.3, tray_y + tray_h], width=1)
                Color(120 / 255, 170 / 255, 230 / 255, 0.10)
                Ellipse(pos=(cx - rad, cy - rad), size=(2 * rad, 2 * rad))
                Color(*hexc("#8fb4d9"))
                Line(circle=(cx, cy, rad), width=1.3)
                Color(143 / 255, 180 / 255, 217 / 255, 0.35)
                for k in range(6):
                    a = d.angle + k * math.pi / 3
                    Line(points=[cx + math.cos(a) * rad * 0.2, cy - math.sin(a) * rad * 0.2,
                                 cx + math.cos(a) * rad, cy - math.sin(a) * rad], width=1)
                for b in d.balls:
                    if not b.out:
                        self.ball(cx + b.x * rad, cy - b.y * rad, br, b.digit)
                if d.drop:
                    ball, t0, (x0, y0) = d.drop
                    k = min(1.0, (self.t - t0) / DROP)
                    sx, sy = cx + x0 * rad, cy - y0 * rad
                    ex, ey = cx, cy - rad - br
                    if k < 0.35:
                        q = k / 0.35
                        x, y = sx + (ex - sx) * q, sy + (ey - sy) * q
                    else:
                        q = ((k - 0.35) / 0.65) ** 2
                        x, y = ex, ey + (tray_c - ey) * q
                    self.ball(x, y, br * (1 + 0.5 * max(0.0, (k - 0.35) / 0.65)), ball.digit)
                if d.result is not None:
                    self.ball(cx, tray_c, br * 1.5, d.result)
                lb = self.digit_tex_label(f"{i + 1}ª")
                Color(*hexc(DIM))
                Rectangle(texture=lb, size=lb.size, pos=(cx - lb.width / 2, cy + rad + dp(3)))

    def digit_tex_label(self, txt):
        key = ("l", txt)
        if key not in self.tex:
            lb = CoreLabel(text=txt, font_size=sp(11))
            lb.refresh()
            self.tex[key] = lb.texture
        return self.tex[key]


class BomboScreen(Screen):
    def __init__(self, app, **kw):
        super().__init__(name="bombo", **kw)
        self.app = app
        root = BoxLayout(orientation="vertical")
        root.add_widget(top_bar("Bombo de bolas", back=lambda: app.go("home")))
        body = BoxLayout(orientation="vertical", padding=dp(8), spacing=dp(8))
        self.view = DrumsView()
        self.view.on_finished = self.finished
        body.add_widget(self.view)
        row = BoxLayout(size_hint_y=None, height=dp(40), spacing=dp(6))
        self.rnd = Tog("Al azar", "bombo", state="down")
        self.fix = Tog("Que salga:", "bombo")
        self.num = entry(hint="5 cifras", numeric=True)
        self.num.bind(focus=lambda w, f: f and setattr(self.fix, "state", "down") or
                      (f and setattr(self.rnd, "state", "normal")))
        for w in (self.rnd, self.fix, self.num):
            row.add_widget(w)
        body.add_widget(row)
        self.btn = Btn("Sortear", height=dp(46))
        self.btn.background_color = hexc("#1d3a5a")
        self.btn.bind(on_release=lambda *a: self.go())
        body.add_widget(self.btn)
        self.msg = Txt("Elige «Al azar» o escribe el número que quieres que salga y pulsa Sortear.", 13, MUTED,
                       "center")
        body.add_widget(self.msg)
        body.add_widget(Txt("Simulación para entretenerse: no tiene relación con los sorteos reales.", 10, DIM,
                            "center"))
        root.add_widget(body)
        self.add_widget(root)

    def on_enter(self, *a):
        self.view.start_anim()

    def on_leave(self, *a):
        self.view.stop_anim()

    def go(self):
        if self.view.running:
            return
        if self.fix.state == "down":
            t = "".join(ch for ch in self.num.text if ch.isdigit())
            if len(t) != 5:
                self.msg.text = "Escribe exactamente 5 cifras (por ejemplo 07315)."
                return
            digits = [int(c) for c in t]
        else:
            digits = [secrets.randbelow(10) for _ in range(N_DRUMS)]
        self.btn.disabled = True
        self.msg.text = "Girando los bombos…"
        self.view.start(digits)

    def finished(self, digits):
        self.btn.disabled = False
        self.msg.text = "Ha salido el número [size=24sp][b]" + "".join(map(str, digits)) + "[/b][/size]"


# ─────────────────────────── VALOR ESPERADO ───────────────────────────

class ValorScreen(Screen):
    def __init__(self, app, **kw):
        super().__init__(name="valor", **kw)
        self.app = app
        self.game = app.game
        root = BoxLayout(orientation="vertical")
        root.add_widget(top_bar("Valor esperado", back=lambda: app.go("home")))
        sv, box = scroller()
        root.add_widget(sv)
        self.add_widget(root)
        games = BoxLayout(size_hint_y=None, height=dp(40), spacing=dp(6))
        self.tog = {}
        for k in ("cuponazo", "finde"):
            t = Tog("Cuponazo" if k == "cuponazo" else "Sueldazo finde", "valor")
            t.bind(on_release=lambda w, k=k: self.load(k))
            self.tog[k] = t
            games.add_widget(t)
        box.add_widget(games)
        row = GridLayout(cols=4, spacing=dp(6), size_hint_y=None, height=dp(40))
        row.add_widget(Txt("Precio (€)", 12, MUTED, "right"))
        self.price = entry()
        row.add_widget(self.price)
        row.add_widget(Txt("Series", 12, MUTED, "right"))
        self.series = entry(numeric=True)
        row.add_widget(self.series)
        box.add_widget(row)
        accr = BoxLayout(size_hint_y=None, height=dp(36))
        self.acc = CheckBox(size_hint_x=None, width=dp(40), color=hexc(BLUE))
        accr.add_widget(self.acc)
        accr.add_widget(Txt("Premios acumulables (si no, cobra solo el mayor)", 12))
        box.add_widget(accr)
        tab = Panel(padding=dp(6))
        g = GridLayout(cols=3, spacing=dp(4), size_hint_y=None)
        g.bind(minimum_height=g.setter("height"))
        for h in ("Categoría", "Premio (€)", "Aporta"):
            g.add_widget(Txt(f"[b]{h}[/b]", 11, MUTED))
        self.inputs, self.contrib = {}, {}
        for k, name in V.CATS:
            g.add_widget(Txt(name, 12))
            self.inputs[k] = entry()
            g.add_widget(self.inputs[k])
            self.contrib[k] = Txt("", 11, MUTED, "right")
            g.add_widget(self.contrib[k])
        tab.add_widget(g)
        box.add_widget(tab)
        bt = GridLayout(cols=2, spacing=dp(6), size_hint_y=None, height=dp(44))
        rs = Btn("Valores orientativos")
        rs.bind(on_release=lambda *a: self.load(self.game, preset=True))
        bt.add_widget(rs)
        self.calc_btn = Btn("Calcular")
        self.calc_btn.background_color = hexc("#1d3a5a")
        self.calc_btn.bind(on_release=lambda *a: self.calc())
        bt.add_widget(self.calc_btn)
        box.add_widget(bt)
        out = Panel(bg="#101b16", border="#1f5a3a")
        self.out = Txt("", 13)
        out.add_widget(self.out)
        box.add_widget(out)
        box.add_widget(Txt("Los importes son orientativos y se pueden cambiar: compruébalos con las bases "
                           "vigentes en juegosonce.es. Los premios en forma de sueldo se cuentan por su importe "
                           "total, sin impuestos.", 10, DIM))
        self.file = Path(app.data_dir) / "valor.json"

    def saved(self):
        try:
            return json.loads(self.file.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}

    def on_pre_enter(self, *a):
        self.load(self.app.game)

    def load(self, game, preset=False):
        self.game = game
        for k, t in self.tog.items():
            t.state = "down" if k == game else "normal"
        cfg = V.PRESETS[game]
        s = None if preset else self.saved().get(game)
        if s:
            cfg = {"price": float(s.get("price", cfg["price"])), "series": int(s.get("series", cfg["series"])),
                   "prizes": {k: float(v) for k, v in (s.get("prizes") or {}).items()} or cfg["prizes"],
                   "acc": bool(s.get("acc"))}
        self.price.text = eur(cfg["price"])
        self.series.text = str(cfg["series"])
        self.acc.active = bool(cfg.get("acc"))
        for k, _ in V.CATS:
            self.inputs[k].text = eur(cfg["prizes"].get(k, 0), 0)
            self.contrib[k].text = ""
        self.calc()

    @staticmethod
    def num(t):
        t = (t or "").replace("€", "").replace(" ", "").replace(".", "").replace(",", ".")
        try:
            return max(0.0, float(t or 0))
        except ValueError:
            return 0.0

    def calc(self):
        prizes = {k: self.num(w.text) for k, w in self.inputs.items()}
        series = max(1, int(self.num(self.series.text) or 1))
        price = self.num(self.price.text) or 1.0
        acc = self.acc.active
        data = self.saved()
        data[self.game] = {"price": price, "series": series, "prizes": prizes, "acc": acc}
        try:
            self.file.write_text(json.dumps(data), encoding="utf-8")
        except OSError:
            pass
        self.calc_btn.disabled = True
        self.out.text = "Calculando (recorre los 100.000 números)…"

        def work():
            ev, p_any, detail = V.expected_value(prizes, series, acc)
            Clock.schedule_once(lambda dt: self.show(ev, p_any, detail, prizes, series, price))
        threading.Thread(target=work, daemon=True).start()

    def show(self, ev, p_any, detail, prizes, series, price):
        self.calc_btn.disabled = False
        for k, _ in V.CATS:
            self.contrib[k].text = f"{detail[k]:.4f} €".replace(".", ",")
        if not p_any:
            self.out.text = "Sin premios."
            return
        ret = ev / price if price else 0
        txt = (f"[b]De cada euro jugado se recuperan de media {ret * 100:.1f} céntimos[/b]".replace(".", ",") +
               f" (premio medio {eur(ev, 3)} € por un cupón de {eur(price)} €; se pierden de media "
               f"{eur(price - ev, 3)} € por cupón).\nProbabilidad de cobrar algo: 1 de cada "
               f"{eur(1 / p_any, 1)} cupones.")
        top = prizes.get("5s", 0)
        p_top = 1 / (100_000 * series)
        if top:
            txt += (f"\nPremio mayor ({eur(top, 0)} €): 1 entre {eur(1 / p_top, 0)} — jugando un cupón a la "
                    f"semana, de media una vez cada {eur(1 / p_top / 52, 0)} años.")
        self.out.text = txt


# ─────────────────────────── APP ───────────────────────────

class OnceApp(App):
    title = "ONCE Estadística"

    def build(self):
        try:
            return self._build()
        except Exception:
            import traceback
            err = traceback.format_exc()
            try:
                (Path(self.user_data_dir) / "error.txt").write_text(err, encoding="utf-8")
            except OSError:
                pass
            sv, box = scroller()
            box.add_widget(Txt("[b]ONCE Estadística no ha podido arrancar[/b]\nManda una foto de esta pantalla:", 15,
                               "#ff6b6b"))
            box.add_widget(Txt(err.replace("[", "(").replace("]", ")"), 11))
            return sv

    def _build(self):
        self.data_dir = self.user_data_dir
        self.cfg_file = Path(self.data_dir) / "ajustes.json"
        try:
            self.game = json.loads(self.cfg_file.read_text(encoding="utf-8")).get("game", "cuponazo")
        except (OSError, ValueError):
            self.game = "cuponazo"
        self.store = N.Store(self.data_dir, self.game)
        self.busy = False
        self.sm = ScreenManager(transition=SlideTransition(duration=0.18))
        self.home = HomeScreen(self)
        self.sm.add_widget(self.home)
        self.sm.add_widget(PasteScreen(self))
        self.sm.add_widget(BomboScreen(self))
        self.sm.add_widget(ValorScreen(self))
        Window.bind(on_keyboard=self.on_key)
        Clock.schedule_once(lambda dt: (self.refresh(), self.download()), 0.3)
        return self.sm

    def on_key(self, win, key, *a):
        if key == 27 and self.sm.current != "home":   # botón «atrás» de Android
            self.go("home")
            return True
        return False

    def go(self, name):
        self.sm.transition.direction = "left" if name != "home" else "right"
        self.sm.current = name

    def set_game(self, k):
        self.game = k
        try:
            self.cfg_file.write_text(json.dumps({"game": k}), encoding="utf-8")
        except OSError:
            pass
        self.store = N.Store(self.data_dir, k)
        self.refresh()

    def download(self):
        if self.busy:
            return
        self.busy = True
        self.home.dl.disabled = True

        def prog(msg):
            Clock.schedule_once(lambda dt: setattr(self.home.info, "text", msg))

        def work():
            added, err = N.download(self.data_dir, prog)
            Clock.schedule_once(lambda dt: self.downloaded(added, err))
        threading.Thread(target=work, daemon=True).start()

    def downloaded(self, added, err):
        self.busy = False
        self.home.dl.disabled = False
        self.store = N.Store(self.data_dir, self.game)
        self.refresh((err + " ") if err else f"{added} sorteos nuevos descargados. ")

    def refresh(self, prefix=""):
        h = self.home
        draws = self.store.draws
        total, pos = N.analyze(draws)
        h.stats = pos if total else None
        dated = [d for d, _ in draws if d]
        span = f" · del {fmt(dated[0])} al {fmt(dated[-1])}" if dated else ""
        h.info.text = f"{prefix}{total} sorteos guardados{span}"
        h.cell_msg.text = ""
        if not total:
            h.hot.text = h.cold.text = h.ai.text = "-----"
            h.ai_info.text = "La IA necesita sorteos para aprender."
            h.test.text = "Pulsa «Descargar histórico» o pega resultados para empezar."
            for c in h.cells.values():
                c.text = ""
            return
        h.hot.text = "".join(str(x["hot"]) for x in pos)
        h.cold.text = "".join(str(x["cold"]) for x in pos)
        for p, x in enumerate(pos):
            for d in range(10):
                c = x["counts"][d]
                t = f"{c}\n[size=9sp]{100 * c / total:.1f}%[/size]".replace(".", ",")
                if d == x["hot"]:
                    t = f"[b][color={BLUE}]{t}[/color][/b]"
                elif d == x["cold"]:
                    t = f"[color={PURPLE}]{t}[/color]"
                h.cells[(d, p)].text = t
        odd = [str(i + 1) for i, x in enumerate(pos) if x["p"] is not None and x["p"] < 0.05]
        if total < 100:
            verdict = "Con menos de 100 sorteos las diferencias entre cifras no significan nada."
        elif odd:
            verdict = (f"En la posición {', '.join(odd)} la diferencia sale «significativa» (p < 0,05), algo "
                       "que por puro azar ocurre a menudo cuando se prueban 5 posiciones a la vez.")
        else:
            verdict = ("Las 5 posiciones se comportan como un sorteo perfectamente aleatorio "
                       "(ninguna diferencia es significativa).")
        ps = " · ".join(f"{i + 1}ª p={x['p']:.2f}".replace(".", ",") for i, x in enumerate(pos))
        h.test.text = f"Prueba de azar (chi-cuadrado): {ps}\n{verdict}"
        self.refresh_ai(draws)

    def refresh_ai(self, draws):
        h = self.home
        if len(draws) < 30:
            h.ai.text = "-----"
            h.ai_info.text = "La IA necesita al menos 30 sorteos para empezar a aprender."
            return
        h.ai_info.text = "La IA está aprendiendo con el histórico…"
        game = self.game

        def work():
            r = ia.run(draws)
            Clock.schedule_once(lambda dt: self.show_ai(r, draws, game))
        threading.Thread(target=work, daemon=True).start()

    def show_ai(self, r, draws, game):
        if game != self.game:
            return
        h = self.home
        h.ai.text = r["number"]
        journal = ia.Journal(self.data_dir, game)
        journal.check(draws)
        dated = [d for d, _ in draws if d]
        if dated:
            journal.record(dated[-1], r["number"])
        js = journal.summary()

        def pc(x, dec=1):
            return f"{100 * x:.{dec}f} %".replace(".", ",")
        n, t1 = r["n_eval"], r["tail"][1]
        lo, hi = ia.wilson(t1, n)
        if lo > 0.10:
            verdict = col("[b]por encima del azar[/b]", "#f0a030") + ": o el sorteo tiene algún sesgo o es casualidad"
        elif hi < 0.10:
            verdict = "por debajo del azar (casualidad)"
        else:
            verdict = "[b]igual que el azar[/b]: no hay ningún patrón que aprender, como corresponde a un sorteo limpio"
        top = sorted(range(ia.E), key=lambda e: -r["avg_w"][e])[:2]
        strat = ", ".join(f"{ia.NAMES[e]} ({pc(r['avg_w'][e], 0)})" for e in top)
        conf = " · ".join(pc(c) for c in r["conf"])
        lines = [
            f"{col('[b]IA[/b]', GREEN)} · aprendida con {r['n_draws']} sorteos. Estrategias con más peso: {strat}.",
            f"Probabilidad que da a cada cifra propuesta: {conf} (el azar da 10 % a cada una).",
            f"Probándose sorteo a sorteo en todo el histórico acertó la terminación [b]{t1} de {n}[/b] veces "
            f"({pc(t1 / n)}; el azar da 10 %) y las dos últimas cifras {r['tail'][2]} veces "
            f"(azar ≈ {n / 100:.0f}). Resultado: {verdict}.",
        ]
        if js["n"]:
            lines.append(f"Sus propuestas reales ya comprobadas: [b]{js['n']}[/b] · terminación acertada "
                         f"{js['t1']} (azar ≈ {js['n'] / 10:.1f}) · dos últimas {js['t2']}.".replace(".", ",", 0))
            for x in js["last"][:3]:
                ok = "✓" if x["tail"] else "✗"
                lines.append(f"   {fmt(x['draw'])}: propuso {x['pred']}, salió {x['actual']} {ok}")
        if js["pending"]:
            lines.append(f"Propuesta [b]{js['pending']['pred']}[/b] apuntada para el sorteo siguiente al "
                         f"{fmt(js['pending']['after'])}: se comprobará cuando salga.")
        h.ai_info.text = "\n".join(lines)


if __name__ == "__main__":
    OnceApp().run()
