# -*- coding: utf-8 -*-
# =====================================================================
#  BLOCK CRUSH  -  Block Blast tarzı, tek dosyalık Kivy oyunu  (v2.416)
# =====================================================================
#  PYDROID 3'TE ÇALIŞTIRMA:
#    1) Pydroid 3 > Pip bölümünden "kivy" kurulu olsun (genelde hazır gelir).
#    2) Bu dosyayı aç, sağ alttaki sarı ▶ butonuna bas. Hepsi bu.
#
#  APK'YA ÇEVİRME (Buildozer, Linux/WSL/Colab'da):
#    1) Bu dosyanın adını  main.py  yap, boş bir klasöre koy.
#    2) Terminalde:  pip install buildozer cython  ve  buildozer init
#    3) buildozer.spec içinde şunları ayarla:
#         title = Block Crush
#         package.name = blockcrush
#         package.domain = org.katliamcxn
#         source.include_exts = py
#         version = 2.416
#         requirements = python3,kivy
#         orientation = portrait
#         fullscreen = 1
#         android.permissions = VIBRATE
#         android.archs = arm64-v8a, armeabi-v7a
#    4) buildozer -v android debug   -> APK, bin/ klasöründe çıkar.
#
#  Not: Ses dosyası yoktur; sesler kod ile üretilir (wav olarak uygulamanın
#  kendi veri klasörüne yazılır). Ses üretilemezse oyun sessiz çalışır.
# =====================================================================
import kivy
import random
import json
import math
import os
import wave
import array
import threading
import time
import datetime

from kivy.app import App
from kivy.clock import Clock
from kivy.core.window import Window
from kivy.core.text import Label as CoreLabel
from kivy.core.audio import SoundLoader
from kivy.graphics import (Color, Rectangle, RoundedRectangle, Ellipse, Line,
                           Triangle, PushMatrix, PopMatrix, Translate, Scale, Canvas)
from kivy.graphics.texture import Texture
from kivy.uix.widget import Widget
from kivy.utils import platform

if platform not in ('android', 'ios'):
    Window.size = (450, 800)          # masaüstünde dikey test boyutu

VERSION = 'v2.416'
GRID = 8
CLASSIC_TIME = 20 * 60
LEVEL_STEP = 1000
FREE_UNDO = 3
UNDO_PRICE = 100
TAG = 'v2416'

PALETTE = [
    (0.96, 0.27, 0.31), (1.00, 0.60, 0.12), (1.00, 0.84, 0.12),
    (0.30, 0.85, 0.36), (0.12, 0.75, 0.96), (0.30, 0.45, 1.00),
    (0.70, 0.36, 0.95), (1.00, 0.42, 0.72),
]
GRAY = (0.47, 0.49, 0.57)
GOLD = (1.0, 0.82, 0.2)

THEMES = {
    'night': {'bg1': (0.02, 0.03, 0.14), 'bg2': (0.11, 0.16, 0.42),
              'board': (0.05, 0.07, 0.22), 'cell': (0.13, 0.18, 0.40),
              'text': (1, 1, 1), 'sub': (0.62, 0.70, 0.95),
              'panel': (0.10, 0.14, 0.36)},
    'day': {'bg1': (0.30, 0.60, 0.95), 'bg2': (0.80, 0.93, 1.0),
            'board': (0.22, 0.38, 0.68), 'cell': (0.36, 0.54, 0.82),
            'text': (0.05, 0.10, 0.30), 'sub': (0.18, 0.28, 0.55),
            'panel': (1.0, 1.0, 1.0)},
}

# ---------------------------------------------------------------- şekiller
DEFS = [
    (0, [["#"]]),
    (0, [["##"], ["#", "#"]]),
    (1, [["###"], ["#", "#", "#"]]),
    (1, [["####"], ["#", "#", "#", "#"]]),
    (2, [["#####"], ["#", "#", "#", "#", "#"]]),
    (1, [["##", "##"]]),
    (2, [["###", "###", "###"]]),
    (1, [["###", "###"], ["##", "##", "##"]]),
    (1, [["#.", "##"], [".#", "##"], ["##", "#."], ["##", ".#"]]),
    (1, [["#.", "#.", "##"], [".#", ".#", "##"], ["##", "#.", "#."], ["##", ".#", ".#"]]),
    (1, [["###", "#.."], ["###", "..#"], ["#..", "###"], ["..#", "###"]]),
    (1, [["###", ".#."], [".#.", "###"], ["#.", "##", "#."], [".#", "##", ".#"]]),
    (2, [["##.", ".##"], [".##", "##."], [".#", "##", "#."], ["#.", "##", ".#"]]),
    (2, [["#..", "#..", "###"], ["..#", "..#", "###"], ["###", "#..", "#.."], ["###", "..#", "..#"]]),
    (2, [[".#.", "###", ".#."]]),
]
SHAPES = []
for _tier, _vars in DEFS:
    for _v in _vars:
        _cells = [(r, c) for r, row in enumerate(_v) for c, ch in enumerate(row) if ch == '#']
        SHAPES.append((_cells, len(_v[0]), len(_v), _tier))


# ---------------------------------------------------------------- yardımcılar
def today():
    return datetime.date.today().isoformat()


def short_date(iso):
    try:
        return iso[8:10] + '.' + iso[5:7] + '.' + iso[2:4]
    except Exception:
        return iso


def fmt_time(s):
    s = max(0, int(s))
    return '%02d:%02d' % (s // 60, s % 60)


def mix(a, b, t):
    return tuple(a[i] + (b[i] - a[i]) * t for i in range(3))


def darken(c, f):
    return (c[0] * f, c[1] * f, c[2] * f)


def lighten(c, f):
    return tuple(min(1.0, v + (1 - v) * f) for v in c[:3])


def setc(c, a=1.0):
    Color(c[0], c[1], c[2], a)


# ---------------------------------------------------------------- kayıt
class Store(object):
    DEFAULT = {
        'settings': {'sfx': True, 'music': True, 'vib': True,
                     'volume': 0.7, 'theme': 'night'},
        'leaderboard': [],
        'best': {'classic': 0, 'adventure': 0},
        'coins': 0,
        'last_daily': '',
        'bonus': 0,
        'undo_inv': 0,
        'undo_day': '',
        'undo_used': 0,
        'save': None,
    }

    def __init__(self):
        self.path = None
        self.d = json.loads(json.dumps(self.DEFAULT))

    def open(self, folder):
        try:
            os.makedirs(folder, exist_ok=True)
        except Exception:
            folder = os.getcwd()
        self.path = os.path.join(folder, 'blockcrush_data.json')
        try:
            if os.path.exists(self.path):
                with open(self.path, 'r', encoding='utf-8') as f:
                    loaded = json.load(f)
                for k, v in loaded.items():
                    if k in ('settings', 'best') and isinstance(v, dict):
                        self.d[k].update(v)
                    else:
                        self.d[k] = v
        except Exception:
            pass

    def save(self):
        if not self.path:
            return
        try:
            tmp = self.path + '.tmp'
            with open(tmp, 'w', encoding='utf-8') as f:
                json.dump(self.d, f)
            os.replace(tmp, self.path)
        except Exception:
            try:
                with open(self.path, 'w', encoding='utf-8') as f:
                    json.dump(self.d, f)
            except Exception:
                pass


# ---------------------------------------------------------------- ses
def write_wav(path, notes, rate=22050):
    """notes: (f0, f1, sure, ses, sönüm)"""
    data = array.array('h')
    for f0, f1, dur, vol, decay in notes:
        n = int(rate * dur)
        ph = 0.0
        for i in range(n):
            if i % 1500 == 0:
                time.sleep(0.002)
            f = f0 + (f1 - f0) * i / max(1, n)
            ph += 2 * math.pi * f / rate
            env = math.exp(-decay * i / rate) * min(1.0, i / (rate * 0.004))
            data.append(int(math.sin(ph) * env * vol * 30000) if f0 > 0 else 0)
    w = wave.open(path, 'wb')
    w.setnchannels(1)
    w.setsampwidth(2)
    w.setframerate(rate)
    w.writeframes(data.tobytes())
    w.close()


def write_music(path, rate=16000):
    chords = [
        (110.0, [220.0, 261.63, 329.63]),
        (87.31, [174.61, 220.0, 261.63]),
        (130.81, [261.63, 329.63, 392.0]),
        (98.0, [196.0, 246.94, 293.66]),
    ]
    pattern = [0, 1, 2, 1, 2, 1, 0, 1]
    note_len = 0.3
    total = int(rate * note_len * 8 * len(chords))
    buf = [0.0] * total
    pos = 0
    for root, notes in chords:
        for k in range(8):
            f = notes[pattern[k]] * 2
            n = int(rate * note_len)
            for i in range(n):
                if i % 1500 == 0:
                    time.sleep(0.002)
                t = i / rate
                buf[pos + i] += math.sin(2 * math.pi * f * t) * math.exp(-5 * t) * 0.16
            pos += n
        base = pos - int(rate * note_len * 8)
        n = int(rate * note_len * 8)
        for i in range(n):
            if i % 1500 == 0:
                time.sleep(0.002)
            t = i / rate
            buf[base + i] += math.sin(2 * math.pi * root * t) * math.exp(-0.6 * t) * 0.18
    fade = int(rate * 0.03)
    for i in range(fade):
        g = i / fade
        buf[i] *= g
        buf[total - 1 - i] *= g
    data = array.array('h', [int(max(-1.0, min(1.0, v)) * 30000) for v in buf])
    w = wave.open(path, 'wb')
    w.setnchannels(1)
    w.setsampwidth(2)
    w.setframerate(rate)
    w.writeframes(data.tobytes())
    w.close()


class Audio(object):
    SFX = {
        'click': [(700, 950, 0.06, 0.5, 25)],
        'place': [(260, 110, 0.11, 0.9, 18)],
        'invalid': [(190, 150, 0.14, 0.6, 12)],
        'clear': [(523, 523, 0.07, 0.6, 9), (659, 659, 0.07, 0.6, 9),
                  (784, 784, 0.07, 0.6, 9), (1047, 1047, 0.16, 0.6, 7)],
        'combo': [(659, 659, 0.06, 0.6, 8), (784, 784, 0.06, 0.6, 8),
                  (988, 988, 0.06, 0.6, 8), (1319, 1319, 0.06, 0.6, 8),
                  (1568, 1568, 0.2, 0.6, 6)],
        'level': [(523, 523, 0.09, 0.6, 7), (659, 659, 0.09, 0.6, 7),
                  (784, 784, 0.09, 0.6, 7), (1047, 1047, 0.09, 0.6, 7),
                  (784, 784, 0.07, 0.6, 7), (1047, 1047, 0.3, 0.6, 5)],
        'over': [(392, 392, 0.2, 0.6, 5), (330, 330, 0.2, 0.6, 5),
                 (262, 262, 0.2, 0.6, 5), (196, 196, 0.45, 0.6, 4)],
        'record': [(523, 523, 0.1, 0.6, 6), (659, 659, 0.1, 0.6, 6),
                   (784, 784, 0.1, 0.6, 6), (1047, 1047, 0.12, 0.6, 6),
                   (1319, 1319, 0.35, 0.6, 4)],
    }

    def __init__(self, store, folder):
        self.store = store
        self.folder = folder
        self.paths = {}
        self.music_path = None
        self.sfx = {}
        self.music = None
        self.ready = False
        self.loaded = False
        self._queue = None

    def start(self):
        try:
            threading.Thread(target=self._gen, daemon=True).start()
        except Exception:
            pass

    def _gen(self):
        try:
            os.makedirs(self.folder, exist_ok=True)
            for name, notes in self.SFX.items():
                p = os.path.join(self.folder, '%s_%s.wav' % (name, TAG))
                if not os.path.exists(p):
                    write_wav(p, notes)
                self.paths[name] = p
            mp = os.path.join(self.folder, 'music_%s.wav' % TAG)
            if not os.path.exists(mp):
                write_music(mp)
            self.music_path = mp
            self.ready = True
        except Exception:
            self.ready = False

    def load_step(self):
        """Her karede tek ses yükler (takılmayı önler). Bitince True döner."""
        if self._queue is None:
            self._queue = list(self.paths.items())
            if self.music_path:
                self._queue.insert(0, ('__music__', self.music_path))
        if not self._queue:
            self.loaded = True
            return True
        name, p = self._queue.pop()
        try:
            snd = SoundLoader.load(p)
            if snd:
                if name == '__music__':
                    snd.loop = True
                    self.music = snd
                else:
                    self.sfx[name] = snd
        except Exception:
            pass
        if not self._queue:
            self.loaded = True
            return True
        return False

    def play(self, name):
        st = self.store.d['settings']
        if not st['sfx']:
            return
        s = self.sfx.get(name)
        if s:
            try:
                s.volume = st['volume']
                if s.state == 'play':
                    s.stop()
                s.play()
            except Exception:
                pass

    def apply(self):
        st = self.store.d['settings']
        m = self.music
        if not m:
            return
        try:
            m.volume = st['volume'] * 0.35
            if st['music']:
                if m.state != 'play':
                    m.play()
            else:
                m.stop()
        except Exception:
            pass

    def pause(self):
        try:
            if self.music:
                self.music.stop()
        except Exception:
            pass


# ---------------------------------------------------------------- parça
class Piece(object):
    def __init__(self, idx, color, slot):
        cells, w, h, tier = SHAPES[idx]
        self.idx = idx
        self.cells = cells
        self.w = w
        self.h = h
        self.color = color
        self.slot = slot
        self.used = False
        self.dragging = False
        self.placeable = True
        self.cx = 0.0
        self.cy = 0.0
        self.sc = 0.0
        self.spawn = 0.0


# ---------------------------------------------------------------- oyun
class BlockCrush(Widget):
    def __init__(self, store, audio, **kw):
        super(BlockCrush, self).__init__(**kw)
        self.store = store
        self.audio = audio
        self.W = self.H = self.U = 100.0
        self.cell = 10.0
        self.bx = self.by = self.bs = 0.0
        self.t = 0.0
        self.screen = 'menu'
        self.overlay = None
        self.ov_t = 0.0
        self.actv = True
        self.pressed = None
        self.btns = []
        self.fade = 1.0
        self.toast = None
        self._tc = {}
        self._bg = {}
        self._ct = {}
        self.static = Canvas()
        self.dyn = Canvas()
        self.canvas.add(self.static)
        self.canvas.add(self.dyn)
        self.static_key = None
        self.st_tr = None
        self.sx = self.sy = 0.0
        self.slider_x = 0.0
        self.slider_w = 1.0
        self.touch_uid = None
        self._vib = None
        self.th = THEMES['night']
        self.deco = [[random.random(), random.random(), random.uniform(0.04, 0.10),
                      random.uniform(0.01, 0.03), random.randrange(8)] for _ in range(10)]
        self.reset_runtime()
        if self.store.d.get('last_daily') != today():
            self.overlay = 'daily'
            self.ov_t = 0.0
        Window.bind(on_keyboard=self.on_keyboard)
        Clock.schedule_interval(self.update, 1.0 / 60.0)

    @property
    def st(self):
        return self.store.d['settings']

    # ------------------------------------------------------------ durum
    def reset_runtime(self):
        self.mode = 'classic'
        self.grid = [[0] * GRID for _ in range(GRID)]
        self.score = 0
        self.dscore = 0
        self.combo = 0
        self.level = 1
        self.moves = 0
        self.pieces = []
        self.pop = {}
        self.clearing = []
        self.parts = []
        self.floats = []
        self.confetti = []
        self.shake = 0.0
        self.time_left = CLASSIC_TIME
        self.undo_snap = None
        self.snap_coins = 0
        self.drag = None
        self.tx = self.ty = 0.0
        self.locked = False
        self.pending_over = 0.0
        self.banner = None
        self.record_fired = False
        self.prev_best = 0
        self.result = None
        self.over_reason = ''

    def go(self, screen):
        self.screen = screen
        self.overlay = None
        self.fade = 1.0
        self.pressed = None

    def say(self, msg):
        self.toast = (msg, self.t)

    def vibrate(self, ms=30):
        if not self.st['vib'] or platform != 'android':
            return
        try:
            if self._vib is None:
                from jnius import autoclass
                act = autoclass('org.kivy.android.PythonActivity').mActivity
                ctx = autoclass('android.content.Context')
                self._vib = act.getSystemService(ctx.VIBRATOR_SERVICE)
            self._vib.vibrate(int(ms))
        except Exception:
            self._vib = False

    def sfx(self, name):
        self.audio.play(name)

    # ------------------------------------------------------------ oyun başlat
    def new_game(self, mode):
        self.reset_runtime()
        d = self.store.d
        self.mode = mode
        self.prev_best = d['best'].get(mode, 0)
        self.score = int(d.get('bonus', 0))
        self.dscore = self.score
        if self.score > 0:
            d['bonus'] = 0
            self.add_float('GÜNLÜK ÖDÜL +%d' % self.score, self.W / 2, self.H * 0.55, GOLD, self.U * 0.06, 2.0)
        self.level = 1 + self.score // LEVEL_STEP
        self.pieces = self.gen_set()
        self.refresh_placeable()
        self.go('game')
        self.save_game()

    def make_save(self):
        return {
            'mode': self.mode, 'grid': [r[:] for r in self.grid],
            'score': self.score, 'level': self.level, 'combo': self.combo,
            'moves': self.moves, 'time_left': self.time_left,
            'record_fired': self.record_fired,
            'pieces': [[p.idx, p.color, p.used] for p in self.pieces],
        }

    def save_game(self):
        if self.screen != 'game' or self.locked:
            return
        self.store.d['save'] = self.make_save()
        self.store.save()

    def resume_game(self):
        s = self.store.d.get('save')
        if not s:
            return
        try:
            self.reset_runtime()
            self.mode = s['mode']
            g = s['grid']
            assert len(g) == GRID and all(len(r) == GRID for r in g)
            self.grid = [[int(v) for v in r] for r in g]
            self.score = int(s['score'])
            self.dscore = self.score
            self.level = int(s['level'])
            self.combo = int(s['combo'])
            self.moves = int(s.get('moves', 0))
            self.time_left = float(s.get('time_left', CLASSIC_TIME))
            self.record_fired = bool(s.get('record_fired', False))
            self.prev_best = self.store.d['best'].get(self.mode, 0)
            self.pieces = []
            for k, (idx, col, used) in enumerate(s['pieces']):
                p = Piece(int(idx), int(col), k)
                p.used = bool(used)
                p.spawn = self.t + 0.1 * k
                p.cx, p.cy = self.slot_pos(k)
                p.sc = self.tray_cell()
                self.pieces.append(p)
            self.refresh_placeable()
            self.go('game')
            if not any(not p.used and p.placeable for p in self.pieces):
                self.finish('YER KALMADI')
        except Exception:
            self.store.d['save'] = None
            self.store.save()
            self.reset_runtime()
            self.say('Kayıt okunamadı')

    # ------------------------------------------------------------ parça üretimi
    def gen_set(self):
        lvl = self.level if self.mode == 'adventure' else 2
        weights = []
        for cells, w, h, tier in SHAPES:
            if tier == 0:
                wt = max(0.25, 1.4 - 0.13 * lvl)
            elif tier == 1:
                wt = 1.3
            else:
                wt = min(2.2, 0.45 + 0.14 * lvl)
            weights.append(wt)
        tries = max(3, 25 - 2 * lvl)
        best = None
        for _ in range(tries):
            idxs = random.choices(range(len(SHAPES)), weights=weights, k=3)
            ps = [Piece(i, random.randrange(8), k) for k, i in enumerate(idxs)]
            best = ps
            if any(self.fits_any(p) for p in ps):
                break
        for k, p in enumerate(best):
            p.spawn = self.t + 0.1 * k
            p.cx, p.cy = self.slot_pos(k)
            p.sc = self.tray_cell()
        return best

    def fits(self, p, r0, c0):
        if r0 < 0 or c0 < 0 or r0 + p.h > GRID or c0 + p.w > GRID:
            return False
        g = self.grid
        for r, c in p.cells:
            if g[r0 + p.h - 1 - r][c0 + c]:
                return False
        return True

    def fits_any(self, p):
        for r0 in range(GRID - p.h + 1):
            for c0 in range(GRID - p.w + 1):
                if self.fits(p, r0, c0):
                    return True
        return False

    def refresh_placeable(self):
        for p in self.pieces:
            if not p.used:
                p.placeable = self.fits_any(p)

    def snap(self, p, cx, cy):
        c = self.cell
        left = cx - p.w * c / 2.0
        bot = cy - p.h * c / 2.0
        c0 = int(round((left - self.bx) / c))
        r0 = int(round((bot - self.by) / c))
        if self.fits(p, r0, c0):
            return r0, c0
        return None

    # ------------------------------------------------------------ yerleştirme
    def place(self, i, r0, c0):
        p = self.pieces[i]
        self.undo_snap = self.snapshot()
        self.snap_coins = 0
        cs = self.cell
        for r, c in p.cells:
            rb = r0 + p.h - 1 - r
            cc = c0 + c
            self.grid[rb][cc] = p.color + 1
            self.pop[(rb, cc)] = self.t
        p.used = True
        p.dragging = False
        self.moves += 1
        gain = len(p.cells)
        g = self.grid
        rows = [r for r in range(GRID) if all(g[r])]
        cols = [c for c in range(GRID) if all(g[r][c] for r in range(GRID))]
        n = len(rows) + len(cols)
        mx = c0 + p.w / 2.0
        my = r0 + p.h / 2.0
        px = self.bx + mx * cs
        py = self.by + my * cs
        if n:
            self.combo += 1
            cleared = set()
            for r in rows:
                for c in range(GRID):
                    cleared.add((r, c))
            for c in cols:
                for r in range(GRID):
                    cleared.add((r, c))
            for (rb, cc) in cleared:
                col = g[rb][cc] - 1
                d = math.hypot(cc + 0.5 - mx, rb + 0.5 - my) * 0.035
                self.clearing.append([rb, cc, col, self.t + d])
                self.burst(rb, cc, col)
                g[rb][cc] = 0
                self.pop.pop((rb, cc), None)
            pts = 10 * n * n * self.combo
            gain += pts
            coins = n * self.combo
            self.store.d['coins'] += coins
            self.snap_coins = coins
            self.add_float('+%d' % pts, px, py + cs, GOLD, self.U * 0.075, 1.3)
            words = {1: '', 2: 'HARİKA!', 3: 'SÜPER!', 4: 'İNANILMAZ!'}
            wd = words.get(n, 'EFSANE!')
            if wd:
                self.add_float(wd, self.W / 2, self.by + self.bs * 0.72, (1, 1, 1), self.U * 0.085, 1.4)
            if self.combo >= 2:
                self.add_float('COMBO x%d' % self.combo, self.W / 2, self.by + self.bs * 0.55,
                               (1.0, 0.55, 0.2), self.U * 0.1, 1.5)
            if self.combo >= 2 or n >= 2:
                self.shake = max(self.shake, cs * min(0.32, 0.10 + 0.05 * min(self.combo, 4) + 0.03 * n))
                self.sfx('combo')
                self.vibrate(60)
            else:
                self.sfx('clear')
                self.vibrate(30)
            if not any(any(row) for row in g):
                gain += 300
                self.add_float('MÜKEMMEL! +300', self.W / 2, self.by + self.bs * 0.4,
                               (0.4, 1.0, 0.6), self.U * 0.08, 1.8)
                self.spawn_confetti(60)
        else:
            self.combo = 0
            self.add_float('+%d' % gain, px, py + cs * 0.6, (1, 1, 1), self.U * 0.05, 0.8)
            self.sfx('place')
            self.vibrate(12)
        self.score += gain
        self.check_level()
        self.check_record()
        if all(q.used for q in self.pieces):
            self.pieces = self.gen_set()
        self.refresh_placeable()
        self.save_game()
        if not any((not q.used) and q.placeable for q in self.pieces):
            self.finish('YER KALMADI')

    def check_level(self):
        if self.mode != 'adventure':
            return
        lv = 1 + self.score // LEVEL_STEP
        if lv > self.level:
            self.level = lv
            self.banner = (lv, self.t)
            self.sfx('level')
            self.vibrate(80)
            self.spawn_confetti(40)

    def check_record(self):
        if (not self.record_fired) and self.prev_best > 0 and self.score > self.prev_best:
            self.record_fired = True
            self.add_float('YENİ REKOR!', self.W / 2, self.by + self.bs * 0.3, GOLD, self.U * 0.1, 2.0)
            self.spawn_confetti(120)
            self.sfx('record')

    # ------------------------------------------------------------ geri al
    def snapshot(self):
        return {'grid': [r[:] for r in self.grid], 'score': self.score,
                'combo': self.combo, 'level': self.level, 'moves': self.moves,
                'pieces': [(p.idx, p.color, p.used) for p in self.pieces]}

    def undo_counts(self):
        d = self.store.d
        used = d['undo_used'] if d['undo_day'] == today() else 0
        return max(0, FREE_UNDO - used), d['undo_inv']

    def do_undo(self):
        if self.locked or self.undo_snap is None:
            self.say('Geri alınacak hamle yok')
            return
        free, inv = self.undo_counts()
        if free + inv <= 0:
            self.say('Hak bitti! Mağazadan satın alabilirsin')
            return
        d = self.store.d
        if free > 0:
            used = d['undo_used'] if d['undo_day'] == today() else 0
            d['undo_day'] = today()
            d['undo_used'] = used + 1
        else:
            d['undo_inv'] -= 1
        d['coins'] = max(0, d['coins'] - self.snap_coins)
        s = self.undo_snap
        self.undo_snap = None
        self.grid = [r[:] for r in s['grid']]
        self.score = s['score']
        self.dscore = self.score
        self.combo = s['combo']
        self.level = s['level']
        self.moves = s['moves']
        self.pieces = []
        for k, (idx, col, used) in enumerate(s['pieces']):
            p = Piece(idx, col, k)
            p.used = used
            p.spawn = self.t - 5
            p.cx, p.cy = self.slot_pos(k)
            p.sc = self.tray_cell()
            self.pieces.append(p)
        self.pop = {}
        self.clearing = []
        self.refresh_placeable()
        self.sfx('click')
        self.save_game()
        self.store.save()

    # ------------------------------------------------------------ bitiş
    def finish(self, reason):
        if self.locked:
            return
        self.locked = True
        self.over_reason = reason
        self.pending_over = 0.9 if reason == 'YER KALMADI' else 0.3
        for p in self.pieces:
            p.dragging = False
        self.drag = None
        d = self.store.d
        rec = self.score > self.prev_best and self.score > 0
        if self.score > 0:
            lb = d['leaderboard']
            lb.append({'score': self.score, 'mode': self.mode, 'date': today(),
                       'level': self.level if self.mode == 'adventure' else 0})
            lb.sort(key=lambda e: -e['score'])
            d['leaderboard'] = lb[:10]
        if rec:
            d['best'][self.mode] = self.score
            if not self.record_fired:
                self.spawn_confetti(140)
        coins = self.score // 40
        d['coins'] += coins
        self.result = {'rec': rec, 'coins': coins}
        d['save'] = None
        self.store.save()
        self.sfx('record' if rec else 'over')
        self.vibrate(150)

    # ------------------------------------------------------------ efektler
    def add_float(self, text, x, y, color, size, life=1.2):
        self.floats.append([text, x, y, self.t, color, int(size), life])

    def burst(self, rb, cc, col):
        if len(self.parts) > 220:
            return
        cs = self.cell
        x = self.bx + (cc + 0.5) * cs
        y = self.by + (rb + 0.5) * cs
        base = PALETTE[col % 8]
        for _ in range(4):
            a = random.uniform(0, 6.283)
            sp = random.uniform(0.6, 3.2) * cs
            life = random.uniform(0.5, 1.0)
            c = base if random.random() < 0.7 else (1, 1, 1)
            self.parts.append([x, y, math.cos(a) * sp, math.sin(a) * sp + cs,
                               life, life, cs * random.uniform(0.06, 0.18), c])

    def spawn_confetti(self, n):
        W, H = self.W, self.H
        for _ in range(n):
            self.confetti.append([random.uniform(0, W), H * random.uniform(1.0, 1.35),
                                  random.uniform(-30, 30), -random.uniform(0.18, 0.45) * H,
                                  random.uniform(0.012, 0.024) * self.U,
                                  PALETTE[random.randrange(8)], random.uniform(0, 6.28),
                                  random.uniform(3, 9), random.uniform(2.5, 4.0)])

    # ------------------------------------------------------------ yerleşim
    def slot_pos(self, i):
        return self.W * (i + 0.5) / 3.0, self.by * 0.5

    def tray_cell(self):
        return min(self.cell * 0.6, (self.W / 3.0) * 0.9 / 5.0)

    def layout(self):
        W, H = float(self.width), float(self.height)
        if W < 10 or H < 10:
            return
        self.W, self.H = W, H
        self.U = min(W, H * 0.56)
        bs = min(W * 0.94, H * 0.52)
        self.bs = bs
        self.cell = bs / GRID
        self.bx = (W - bs) / 2.0
        self.by = H * 0.26

    # ------------------------------------------------------------ dokunma
    def on_touch_down(self, touch):
        if self.touch_uid is not None:
            return True
        self.touch_uid = touch.uid
        x, y = touch.x, touch.y
        self.pressed = None
        for b in reversed(self.btns):
            if b[1] <= x <= b[1] + b[3] and b[2] <= y <= b[2] + b[4]:
                self.pressed = b[0]
                if b[0] == 'slider':
                    self.set_slider(x)
                return True
        if self.screen == 'game' and self.overlay is None and not self.locked:
            self.start_drag(x, y)
        return True

    def on_touch_move(self, touch):
        if touch.uid != self.touch_uid:
            return True
        if self.pressed == 'slider':
            self.set_slider(touch.x)
        elif self.drag is not None:
            self.tx, self.ty = touch.x, touch.y
        return True

    def on_touch_up(self, touch):
        if touch.uid != self.touch_uid:
            return True
        self.touch_uid = None
        pid = self.pressed
        self.pressed = None
        if pid:
            if pid == 'slider':
                self.store.save()
            else:
                for b in self.btns:
                    if b[0] == pid and b[1] <= touch.x <= b[1] + b[3] and b[2] <= touch.y <= b[2] + b[4]:
                        self.on_button(pid)
                        break
        if self.drag is not None:
            i = self.drag
            self.drag = None
            p = self.pieces[i]
            p.dragging = False
            if self.overlay is None and not self.locked:
                pos = self.snap(p, self.tx, self.ty + self.cell * 2.3)
                if pos:
                    self.place(i, pos[0], pos[1])
                elif self.ty > self.by * 0.9:
                    self.sfx('invalid')
        return True

    def start_drag(self, x, y):
        if y > self.by:
            return
        i = max(0, min(2, int(x / (self.W / 3.0))))
        if i < len(self.pieces) and not self.pieces[i].used:
            self.drag = i
            self.pieces[i].dragging = True
            self.tx, self.ty = x, y

    def set_slider(self, x):
        v = (x - self.slider_x) / max(1.0, self.slider_w)
        self.st['volume'] = max(0.0, min(1.0, v))
        self.audio.apply()

    def on_keyboard(self, win, key, *args):
        if key != 27:
            return False
        if self.overlay == 'daily':
            return True
        if self.screen == 'game':
            if self.overlay == 'pause':
                self.overlay = None
            elif self.overlay is None and not self.locked:
                self.overlay = 'pause'
                self.ov_t = self.t
            elif self.overlay == 'over':
                self.go('menu')
            return True
        if self.screen != 'menu':
            self.go('menu')
            return True
        return False

    def on_app_pause(self):
        if self.screen == 'game' and self.overlay is None and not self.locked:
            self.overlay = 'pause'
            self.ov_t = self.t
        self.save_game()
        self.store.save()
        self.audio.pause()

    def on_app_resume(self):
        self.audio.apply()

    # ------------------------------------------------------------ butonlar
    def on_button(self, b):
        d = self.store.d
        st = self.st
        self.sfx('click')
        if b == 'classic':
            self.new_game('classic')
        elif b == 'adventure':
            self.new_game('adventure')
        elif b == 'continue':
            self.resume_game()
        elif b in ('board', 'settings', 'info', 'shop'):
            self.go(b)
        elif b == 'back':
            self.go('menu')
        elif b == 'tg_sfx':
            st['sfx'] = not st['sfx']
            self.store.save()
        elif b == 'tg_music':
            st['music'] = not st['music']
            self.audio.apply()
            self.store.save()
        elif b == 'tg_vib':
            st['vib'] = not st['vib']
            self.store.save()
            self.vibrate(40)
        elif b == 'tg_theme':
            st['theme'] = 'day' if st['theme'] == 'night' else 'night'
            self.store.save()
        elif b == 'pause':
            self.overlay = 'pause'
            self.ov_t = self.t
        elif b == 'resume':
            self.overlay = None
        elif b == 'tomenu':
            self.save_game()
            self.go('menu')
        elif b == 'again':
            self.new_game(self.mode)
        elif b == 'undo':
            self.do_undo()
        elif b == 'buy_undo':
            if d['coins'] >= UNDO_PRICE:
                d['coins'] -= UNDO_PRICE
                d['undo_inv'] += 1
                self.store.save()
                self.say('Geri Al hakkı satın alındı!')
            else:
                self.say('Yeterli coin yok')
        elif b == 'claim':
            d['last_daily'] = today()
            d['bonus'] = int(d.get('bonus', 0)) + 500
            d['coins'] += 100
            self.store.save()
            self.overlay = None
            self.spawn_confetti(70)
            self.sfx('record')
            self.say('+500 puan ve +100 coin kazandın!')

    # ------------------------------------------------------------ güncelle
    def update(self, dt):
        dt = min(dt, 0.05)
        self.t += dt
        self.layout()
        self.th = THEMES.get(self.st['theme'], THEMES['night'])
        if self.audio.ready and not self.audio.loaded:
            if self.audio.load_step():
                self.audio.apply()
        if self.fade > 0:
            self.fade = max(0.0, self.fade - dt * 4.0)
        if self.screen == 'game':
            self.update_game(dt)
        if self.overlay != 'pause':
            self.update_fx(dt)
        self.draw()

    def update_game(self, dt):
        if self.overlay is None and not self.locked and self.mode == 'classic':
            self.time_left -= dt
            if self.time_left <= 0:
                self.time_left = 0
                self.finish('SÜRE DOLDU')
        if self.pending_over > 0:
            self.pending_over -= dt
            if self.pending_over <= 0:
                self.overlay = 'over'
                self.ov_t = self.t
        for i, p in enumerate(self.pieces):
            if p.used:
                continue
            if p.dragging:
                tx, ty = self.tx, self.ty + self.cell * 2.3
                tsc = self.cell
                k = 1 - math.exp(-dt * 30)
                ks = 1 - math.exp(-dt * 18)
            else:
                tx, ty = self.slot_pos(i)
                tsc = self.tray_cell()
                k = ks = 1 - math.exp(-dt * 14)
            p.cx += (tx - p.cx) * k
            p.cy += (ty - p.cy) * k
            p.sc += (tsc - p.sc) * ks
        if self.dscore < self.score:
            self.dscore = min(self.score, self.dscore + max(1, int((self.score - self.dscore) * 0.25)))
        elif self.dscore > self.score:
            self.dscore = self.score

    def update_fx(self, dt):
        if self.shake > 0.3:
            self.sx = self.shake * math.sin(self.t * 70)
            self.sy = self.shake * math.cos(self.t * 83) * 0.7
            self.shake *= math.exp(-dt * 8)
        else:
            self.shake = 0.0
            self.sx = self.sy = 0.0
        g = self.cell * 7
        for p in self.parts:
            p[0] += p[2] * dt
            p[1] += p[3] * dt
            p[3] -= g * dt
            p[4] -= dt
        self.parts = [p for p in self.parts if p[4] > 0]
        for c in self.confetti:
            c[0] += (c[2] + math.sin(self.t * 3 + c[6]) * 40) * dt
            c[1] += c[3] * dt
            c[6] += c[7] * dt
            c[8] -= dt
        self.confetti = [c for c in self.confetti if c[8] > 0 and c[1] > -30]
        self.clearing = [c for c in self.clearing if self.t - c[3] < 0.5]
        self.floats = [f for f in self.floats if self.t - f[3] < f[6]]
        if self.banner and self.t - self.banner[1] > 1.8:
            self.banner = None
        if self.toast and self.t - self.toast[1] > 2.2:
            self.toast = None

    # ------------------------------------------------------------ çizim araçları
    def tex(self, txt, size, bold=True):
        key = (txt, int(size), bold)
        t = self._tc.get(key)
        if t is None:
            if len(self._tc) > 400:
                self._tc.clear()
            lb = CoreLabel(text=txt, font_size=max(6, int(size)), bold=bold)
            lb.refresh()
            t = lb.texture
            self._tc[key] = t
        return t

    def text(self, txt, x, y, size, color=(1, 1, 1, 1), anchor='c', scale=1.0,
             shadow=False, maxw=None):
        if not txt:
            return
        t = self.tex(txt, size)
        w, h = t.size
        if maxw and w * scale > maxw:
            scale = maxw / float(w)
        w *= scale
        h *= scale
        if anchor == 'c':
            px = x - w / 2.0
        elif anchor == 'l':
            px = x
        else:
            px = x - w
        py = y - h / 2.0
        if shadow:
            Color(0, 0, 0, 0.35 * (color[3] if len(color) > 3 else 1))
            Rectangle(texture=t, pos=(px + size * 0.04, py - size * 0.05), size=(w, h))
        a = color[3] if len(color) > 3 else 1.0
        Color(color[0], color[1], color[2], a)
        Rectangle(texture=t, pos=(px, py), size=(w, h))

    def rrect(self, x, y, w, h, col, a=1.0, r=None):
        setc(col, a)
        RoundedRectangle(pos=(x, y), size=(w, h), radius=[r if r is not None else min(w, h) * 0.2])

    def cell_tex(self, ci):
        t = self._ct.get(ci)
        if t is None:
            N = 48
            base = PALETTE[ci] if ci < 8 else GRAY
            buf = bytearray()
            r = 0.2
            for py in range(N):
                v = (py + 0.5) / N
                for px in range(N):
                    u = (px + 0.5) / N
                    qx = abs(u - 0.5) - (0.5 - r)
                    qy = abs(v - 0.5) - (0.5 - r)
                    dist = math.hypot(max(qx, 0), max(qy, 0)) + min(max(qx, qy), 0) - r
                    al = max(0.0, min(1.0, 0.5 - dist * N))
                    if dist < -0.07:
                        k = 0.9 + 0.22 * (v - 0.5)
                        cr, cg, cb = base[0] * k, base[1] * k, base[2] * k
                        if 0.56 < v < 0.86 and 0.14 < u < 0.86:
                            e = min(v - 0.56, 0.86 - v, u - 0.14, 0.86 - u) * 12
                            h = 0.28 * max(0.0, min(1.0, e))
                            cr += (1 - cr) * h
                            cg += (1 - cg) * h
                            cb += (1 - cb) * h
                    else:
                        cr, cg, cb = base[0] * 0.55, base[1] * 0.55, base[2] * 0.62
                    buf.extend((int(min(1, cr) * 255), int(min(1, cg) * 255),
                                int(min(1, cb) * 255), int(al * 255)))
            t = Texture.create(size=(N, N), colorfmt='rgba')
            t.blit_buffer(bytes(buf), colorfmt='rgba', bufferfmt='ubyte')
            t.mag_filter = 'linear'
            t.min_filter = 'linear'
            self._ct[ci] = t
        return t

    def cell_draw(self, x, y, s, ci, a=1.0, scale=1.0, flash=0.0):
        if scale <= 0.02:
            return
        z = s * scale
        x += (s - z) / 2.0
        y += (s - z) / 2.0
        Color(1, 1, 1, a)
        Rectangle(texture=self.cell_tex(ci), pos=(x, y), size=(z, z))
        if flash > 0:
            Color(1, 1, 1, flash * a)
            RoundedRectangle(pos=(x, y), size=(z, z), radius=[z * 0.2])

    def numtext(self, txt, x, y, size, color, shadow=False):
        texs = [self.tex(ch, size) for ch in txt]
        total = sum(t.width for t in texs)
        for sh in ((True, False) if shadow else (False,)):
            px = x - total / 2.0
            if sh:
                Color(0, 0, 0, 0.35)
            else:
                Color(color[0], color[1], color[2], color[3] if len(color) > 3 else 1.0)
            for t in texs:
                w, h = t.size
                if sh:
                    Rectangle(texture=t, pos=(px + size * 0.04, y - h / 2.0 - size * 0.05), size=(w, h))
                else:
                    Rectangle(texture=t, pos=(px, y - h / 2.0), size=(w, h))
                px += w

    def button(self, bid, label, x, y, w, h, col, size=None, sub=None, enabled=True):
        pr = (self.pressed == bid)
        s = 0.94 if pr else 1.0
        cx, cy = x + w / 2.0, y + h / 2.0
        ww, hh = w * s, h * s
        bx, by = cx - ww / 2.0, cy - hh / 2.0
        r = hh * 0.3
        if not enabled:
            col = (0.42, 0.44, 0.52)
        self.rrect(bx, by - hh * 0.07, ww, hh, darken(col, 0.55), 1.0, r)
        self.rrect(bx, by, ww, hh, col, 1.0, r)
        self.rrect(bx + ww * 0.04, by + hh * 0.52, ww * 0.92, hh * 0.42, (1, 1, 1), 0.2, r * 0.8)
        if label:
            if sub:
                self.text(label, cx, cy + hh * 0.14, size or hh * 0.36, (1, 1, 1, 1), shadow=True, maxw=ww * 0.88)
                self.text(sub, cx, cy - hh * 0.23, hh * 0.2, (1, 1, 1, 0.85), maxw=ww * 0.88)
            else:
                self.text(label, cx, cy, size or hh * 0.4, (1, 1, 1, 1), shadow=True, maxw=ww * 0.88)
        if self.actv:
            self.btns.append((bid, x, y, w, h))

    def crown(self, cx, cy, s, col):
        setc(col)
        Rectangle(pos=(cx - s / 2, cy - s * 0.35), size=(s, s * 0.25))
        for k in (-1, 0, 1):
            Triangle(points=[cx + k * s / 3 - s / 6, cy - s * 0.1,
                             cx + k * s / 3 + s / 6, cy - s * 0.1,
                             cx + k * s / 3, cy + s * 0.4])
        Color(1, 1, 1, 0.9)
        for k in (-1, 0, 1):
            Ellipse(pos=(cx + k * s / 3 - s * 0.06, cy + s * 0.34), size=(s * 0.12, s * 0.12))

    def coin(self, cx, cy, r):
        setc((0.75, 0.5, 0.05))
        Ellipse(pos=(cx - r, cy - r), size=(2 * r, 2 * r))
        setc(GOLD)
        Ellipse(pos=(cx - r * 0.86, cy - r * 0.86), size=(r * 1.72, r * 1.72))
        setc((1.0, 0.95, 0.6))
        Ellipse(pos=(cx - r * 0.45, cy - r * 0.45), size=(r * 0.9, r * 0.9))

    def rainbow(self, word, cx, cy, size, off):
        widths = [self.tex(ch, size).width for ch in word]
        total = sum(widths) * 1.04
        x = cx - total / 2.0
        for i, ch in enumerate(word):
            w = widths[i]
            dy = math.sin(self.t * 3 + i * 0.7 + off) * size * 0.07
            col = PALETTE[(i + off) % 8]
            self.text(ch, x + w / 2 + size * 0.04, cy + dy - size * 0.06, size, (0, 0, 0, 0.35))
            self.text(ch, x + w / 2, cy + dy, size, (col[0], col[1], col[2], 1))
            x += w * 1.04

    def bg_tex(self):
        key = self.st['theme']
        t = self._bg.get(key)
        if t is None:
            th = THEMES.get(key, THEMES['night'])
            t = Texture.create(size=(1, 64), colorfmt='rgb')
            buf = bytearray()
            for i in range(64):
                c = mix(th['bg2'], th['bg1'], i / 63.0)
                buf.extend(bytes(int(max(0, min(255, v * 255))) for v in c))
            t.blit_buffer(bytes(buf), colorfmt='rgb', bufferfmt='ubyte')
            t.mag_filter = 'linear'
            t.min_filter = 'linear'
            self._bg[key] = t
        return t

    def wrap(self, txt, size, maxw):
        words = txt.split(' ')
        lines, cur = [], ''
        for w in words:
            test = (cur + ' ' + w).strip()
            if self.tex(test, size, False).width <= maxw:
                cur = test
            else:
                if cur:
                    lines.append(cur)
                cur = w
        if cur:
            lines.append(cur)
        return lines

    # ------------------------------------------------------------ ana çizim
    def build_static(self):
        W, H, c = self.W, self.H, self.cell
        th = self.th
        self.static.clear()
        with self.static:
            Color(1, 1, 1, 1)
            Rectangle(texture=self.bg_tex(), pos=(0, 0), size=(W, H))
            PushMatrix()
            self.st_tr = Translate(0, 0)
            if self.screen == 'game':
                bx, by, bs = self.bx, self.by, self.bs
                self.rrect(bx - c * 0.12, by - c * 0.12, bs + c * 0.24, bs + c * 0.24, th['board'], 1.0, c * 0.3)
                cc = th['cell']
                for r in range(GRID):
                    for k in range(GRID):
                        f = 1.0 if (r + k) % 2 == 0 else 1.12
                        setc((min(1, cc[0] * f), min(1, cc[1] * f), min(1, cc[2] * f)))
                        RoundedRectangle(pos=(bx + k * c + c * 0.04, by + r * c + c * 0.04),
                                         size=(c * 0.92, c * 0.92), radius=[c * 0.16])
            PopMatrix()

    def draw(self):
        W, H = self.W, self.H
        key = (int(W), int(H), self.st['theme'], self.screen == 'game')
        if key != self.static_key:
            self.static_key = key
            self.build_static()
        if self.st_tr is not None:
            self.st_tr.x = self.sx
            self.st_tr.y = self.sy
        self.dyn.clear()
        self.btns = []
        self.actv = self.overlay is None
        with self.dyn:
            self.draw_deco()
            PushMatrix()
            Translate(self.sx, self.sy)
            sc = self.screen
            if sc == 'menu':
                self.draw_menu()
            elif sc == 'game':
                self.draw_game()
            elif sc == 'settings':
                self.draw_settings()
            elif sc == 'board':
                self.draw_board()
            elif sc == 'info':
                self.draw_info()
            elif sc == 'shop':
                self.draw_shop()
            PopMatrix()
            self.draw_confetti()
            self.actv = True
            if self.overlay:
                self.draw_overlay()
            self.draw_toast()
            if self.fade > 0.01:
                Color(0.02, 0.03, 0.1, self.fade)
                Rectangle(pos=(0, 0), size=(W, H))

    def draw_deco(self):
        if self.screen == 'game':
            return
        W, H, U = self.W, self.H, self.U
        for fx, fy, fs, sp, ci in self.deco:
            y = ((H * fy + self.t * sp * H) % (H * 1.2)) - H * 0.1
            s = U * fs
            col = PALETTE[ci]
            setc(col, 0.16)
            RoundedRectangle(pos=(W * fx, y), size=(s, s), radius=[s * 0.2])

    def draw_confetti(self):
        for c in self.confetti:
            w = c[4] * (0.3 + abs(math.cos(c[6])))
            setc(c[5], min(1.0, c[8]))
            Rectangle(pos=(c[0], c[1]), size=(w, c[4] * 0.6))

    def draw_toast(self):
        if not self.toast:
            return
        msg, t0 = self.toast
        age = self.t - t0
        a = min(1.0, age * 6, (2.2 - age) * 3)
        W, H, U = self.W, self.H, self.U
        t = self.tex(msg, U * 0.04)
        w = t.width + U * 0.08
        h = U * 0.09
        self.rrect(W / 2 - w / 2, H * 0.2, w, h, (0.05, 0.05, 0.1), 0.85 * a, h / 2)
        self.text(msg, W / 2, H * 0.2 + h / 2, U * 0.04, (1, 1, 1, a))

    # ------------------------------------------------------------ menü
    def draw_menu(self):
        W, H, U, th = self.W, self.H, self.U, self.th
        d = self.store.d
        bw = min(W * 0.84, U * 0.95)
        bx = (W - bw) / 2.0
        # coin göstergesi
        self.coin(W * 0.07, H * 0.955, U * 0.03)
        self.text(str(d['coins']), W * 0.07 + U * 0.045, H * 0.955, U * 0.045, th['text'] + (1,), anchor='l')
        self.rainbow('BLOCK', W / 2, H * 0.855, U * 0.17, 0)
        self.rainbow('CRUSH', W / 2, H * 0.775, U * 0.17, 5)
        # rekor rozetleri
        gap = U * 0.02
        pw = (bw - gap) / 2.0
        ph = H * 0.062
        for k, (lab, key) in enumerate((('CLASSIC', 'classic'), ('ADVENTURE', 'adventure'))):
            x = bx + k * (pw + gap)
            y = H * 0.685
            self.rrect(x, y, pw, ph, th['panel'], 0.9, ph * 0.3)
            v = d['best'].get(key, 0)
            self.crown(x + ph * 0.55, y + ph * 0.5, ph * 0.5, GOLD if v > 0 else GRAY)
            self.text(lab, x + ph * 1.0, y + ph * 0.7, ph * 0.26, th['sub'] + (1,), anchor='l')
            self.text(str(v), x + ph * 1.0, y + ph * 0.34, ph * 0.38, th['text'] + (1,), anchor='l')
        # ana butonlar
        if d.get('save'):
            sv = d['save']
            self.button('continue', 'DEVAM ET (%s)' % sv['mode'].upper(), bx, H * 0.595, bw, H * 0.065,
                        (0.2, 0.75, 0.35))
        self.button('classic', 'CLASSIC', bx, H * 0.475, bw, H * 0.098, (0.15, 0.55, 1.0), sub='20 DAKİKA')
        self.button('adventure', 'ADVENTURE', bx, H * 0.36, bw, H * 0.098, (0.95, 0.45, 0.15), sub='SINIRSIZ - SEVİYELER')
        sw = (bw - gap) / 2.0
        sh = H * 0.065
        self.button('board', 'SIRALAMA', bx, H * 0.265, sw, sh, (0.6, 0.35, 0.95))
        self.button('shop', 'MAĞAZA', bx + sw + gap, H * 0.265, sw, sh, (0.9, 0.62, 0.05))
        self.button('settings', 'AYARLAR', bx, H * 0.18, sw, sh, (0.3, 0.42, 0.65))
        self.button('info', 'BİLGİ', bx + sw + gap, H * 0.18, sw, sh, (0.2, 0.62, 0.68))
        self.text(VERSION, W / 2, H * 0.09, U * 0.035, th['sub'] + (1,))

    def header(self, title):
        W, H, U, th = self.W, self.H, self.U, self.th
        self.text(title, W / 2, H * 0.93, U * 0.085, th['text'] + (1,), shadow=True)
        bw = min(W * 0.84, U * 0.95)
        self.button('back', 'GERİ', W / 2 - bw * 0.3, H * 0.035, bw * 0.6, H * 0.065, (0.9, 0.3, 0.35))

    # ------------------------------------------------------------ ayarlar
    def draw_settings(self):
        W, H, U, th, st = self.W, self.H, self.U, self.th, self.st
        self.header('AYARLAR')
        pw = min(W * 0.92, U * 0.98)
        px = (W - pw) / 2.0
        rh = min(H * 0.085, U * 0.17)
        gap = rh * 0.18
        y = H * 0.84
        rows = [('tg_sfx', 'SFX Ses', st['sfx']), ('tg_music', 'Müzik', st['music']),
                ('tg_vib', 'Titreşim', st['vib'])]
        for bid, lab, on in rows:
            y -= rh + gap
            self.rrect(px, y, pw, rh, th['panel'], 0.95, rh * 0.25)
            self.text(lab, px + pw * 0.06, y + rh / 2, rh * 0.38, th['text'] + (1,), anchor='l')
            sw, sh = rh * 1.35, rh * 0.56
            sx, sy = px + pw * 0.94 - sw, y + (rh - sh) / 2
            self.rrect(sx, sy, sw, sh, (0.25, 0.8, 0.4) if on else (0.5, 0.52, 0.6), 1.0, sh / 2)
            kx = sx + sw - sh * 0.92 if on else sx + sh * 0.08
            Color(1, 1, 1, 1)
            Ellipse(pos=(kx, sy + sh * 0.08), size=(sh * 0.84, sh * 0.84))
            self.text('AÇIK' if on else 'KAPALI', sx - rh * 0.15, y + rh / 2, rh * 0.28,
                      th['sub'] + (1,), anchor='r')
            if self.actv:
                self.btns.append((bid, px, y, pw, rh))
        # tema
        y -= rh + gap
        self.rrect(px, y, pw, rh, th['panel'], 0.95, rh * 0.25)
        self.text('Tema', px + pw * 0.06, y + rh / 2, rh * 0.38, th['text'] + (1,), anchor='l')
        night = st['theme'] == 'night'
        tw = pw * 0.34
        self.rrect(px + pw * 0.94 - tw, y + rh * 0.16, tw, rh * 0.68,
                   (0.18, 0.22, 0.5) if night else (1.0, 0.75, 0.2), 1.0, rh * 0.3)
        self.text('GECE' if night else 'GÜNDÜZ', px + pw * 0.94 - tw / 2, y + rh / 2, rh * 0.32,
                  (1, 1, 1, 1))
        if self.actv:
            self.btns.append(('tg_theme', px, y, pw, rh))
        # ses seviyesi
        rv = rh * 1.5
        y -= rv + gap
        self.rrect(px, y, pw, rv, th['panel'], 0.95, rh * 0.25)
        self.text('Ses Seviyesi', px + pw * 0.06, y + rv * 0.72, rh * 0.38, th['text'] + (1,), anchor='l')
        self.text('%%%d' % int(round(st['volume'] * 100)), px + pw * 0.94, y + rv * 0.72, rh * 0.38,
                  th['sub'] + (1,), anchor='r')
        self.slider_x = px + pw * 0.08
        self.slider_w = pw * 0.84
        ty = y + rv * 0.3
        self.rrect(self.slider_x, ty - rh * 0.07, self.slider_w, rh * 0.14, (0.5, 0.52, 0.65), 1.0, rh * 0.07)
        self.rrect(self.slider_x, ty - rh * 0.07, self.slider_w * st['volume'], rh * 0.14,
                   (0.25, 0.8, 0.4), 1.0, rh * 0.07)
        Color(1, 1, 1, 1)
        kr = rh * 0.27
        Ellipse(pos=(self.slider_x + self.slider_w * st['volume'] - kr, ty - kr), size=(2 * kr, 2 * kr))
        if self.actv:
            self.btns.append(('slider', px, y, pw, rv))

    # ------------------------------------------------------------ sıralama
    def draw_board(self):
        W, H, U, th = self.W, self.H, self.U, self.th
        self.header('SIRALAMA')
        pw = min(W * 0.94, U * 1.0)
        px = (W - pw) / 2.0
        rh = min(H * 0.058, U * 0.11)
        top = H * 0.86
        sub = th['sub'] + (1,)
        fs = rh * 0.38
        self.text('#', px + pw * 0.05, top, fs, sub, anchor='l')
        self.text('SKOR', px + pw * 0.2, top, fs, sub, anchor='l')
        self.text('MOD', px + pw * 0.45, top, fs, sub, anchor='l')
        self.text('SEV.', px + pw * 0.74, top, fs, sub, anchor='c')
        self.text('TARİH', px + pw * 0.97, top, fs, sub, anchor='r')
        lb = self.store.d['leaderboard']
        if not lb:
            self.text('Henüz skor yok. Hadi oyna!', W / 2, H * 0.5, U * 0.055, th['text'] + (1,))
        medal = [GOLD, (0.8, 0.82, 0.9), (0.85, 0.55, 0.3)]
        for i, e in enumerate(lb[:10]):
            y = top - (i + 1) * rh * 1.05 - rh * 0.1
            self.rrect(px, y - rh * 0.45, pw, rh * 0.92, th['panel'], 0.9 if i % 2 else 0.7, rh * 0.25)
            rc = medal[i] if i < 3 else th['text']
            self.text(str(i + 1), px + pw * 0.05, y, rh * 0.45, tuple(rc) + (1,), anchor='l')
            self.text(str(e['score']), px + pw * 0.2, y, rh * 0.45, th['text'] + (1,), anchor='l')
            md = 'Classic' if e['mode'] == 'classic' else 'Adventure'
            self.text(md, px + pw * 0.45, y, rh * 0.36, th['text'] + (1,), anchor='l')
            lv = '-' if e['mode'] == 'classic' else str(e.get('level', 1))
            self.text(lv, px + pw * 0.74, y, rh * 0.4, th['text'] + (1,))
            self.text(short_date(e['date']), px + pw * 0.97, y, rh * 0.34, sub, anchor='r')

    # ------------------------------------------------------------ bilgi
    def draw_info(self):
        W, H, U, th = self.W, self.H, self.U, self.th
        self.header('BİLGİ')
        pw = min(W * 0.92, U * 0.98)
        px = (W - pw) / 2.0
        top, bot = H * 0.87, H * 0.115
        self.rrect(px, bot, pw, top - bot, th['panel'], 0.95, U * 0.04)
        fs = U * 0.04
        y = top - fs * 1.6
        tx = px + pw * 0.06
        mw = pw * 0.88
        for lab, val in (('Yapımcı:', 'katliamcxn'), ('İletişim:', '1cansinn@proton.me'), ('Sürüm:', VERSION)):
            self.text(lab, tx, y, fs, th['sub'] + (1,), anchor='l')
            self.text(val, px + pw * 0.94, y, fs, th['text'] + (1,), anchor='r', maxw=pw * 0.62)
            y -= fs * 1.6
        y -= fs * 0.2
        self.text('NASIL OYNANIR?', W / 2, y, fs * 1.2, GOLD + (1,))
        y -= fs * 1.7
        paras = [
            'Alttaki 3 bloğu sürükleyip 8x8 tahtaya bırak.',
            'Bir satırı veya sütunu tamamen doldurursan patlar ve puan kazanırsın.',
            'Üst üste patlatırsan COMBO çarpanı artar: x2, x3...',
            'Classic: 20 dakikan var. Adventure: süre yok, her 1000 puanda seviye atlarsın ve zorluk artar.',
            'Hiçbir blok sığmazsa oyun biter. Sığabilen bloklar yeşil parlar, sığmayanlar gri olur.',
            'Geri Al son hamleni geri alır (günde 3 ücretsiz hak, fazlası Mağaza\'da).',
            'Her gün oyuna girince +500 puan bonus kazanırsın.',
        ]
        for ptxt in paras:
            for ln in self.wrap(ptxt, fs * 0.92, mw):
                self.text(ln, tx, y, fs * 0.92, th['text'] + (1,), anchor='l')
                y -= fs * 1.3
            y -= fs * 0.35

    # ------------------------------------------------------------ mağaza
    def draw_shop(self):
        W, H, U, th = self.W, self.H, self.U, self.th
        d = self.store.d
        self.header('MAĞAZA')
        self.coin(W / 2 - U * 0.09, H * 0.84, U * 0.035)
        self.text(str(d['coins']), W / 2 - U * 0.04, H * 0.84, U * 0.06, th['text'] + (1,), anchor='l')
        pw = min(W * 0.9, U * 0.95)
        px = (W - pw) / 2.0
        ph = U * 0.8
        y = H * 0.76 - ph
        self.rrect(px, y, pw, ph, th['panel'], 0.95, U * 0.05)
        free, inv = self.undo_counts()
        self.text('GERİ AL HAKKI', W / 2, y + ph * 0.86, ph * 0.09, th['text'] + (1,))
        self.text('Son hamleni geri alır.', W / 2, y + ph * 0.74, ph * 0.055, th['sub'] + (1,))
        self.text('Bugünkü ücretsiz hak: %d / %d' % (free, FREE_UNDO), W / 2, y + ph * 0.62, ph * 0.055,
                  th['text'] + (1,))
        self.text('Satın alınan hak: %d' % inv, W / 2, y + ph * 0.52, ph * 0.055, th['text'] + (1,))
        ok = d['coins'] >= UNDO_PRICE
        self.button('buy_undo', 'SATIN AL  -  %d COIN' % UNDO_PRICE, px + pw * 0.08, y + ph * 0.18,
                    pw * 0.84, ph * 0.2, (0.2, 0.75, 0.35), enabled=ok)
        self.text('Coin: satır patlatarak ve oyun sonunda kazanılır.', W / 2, y + ph * 0.07, ph * 0.04,
                  th['sub'] + (1,), maxw=pw * 0.9)

    # ------------------------------------------------------------ oyun ekranı
    def draw_game(self):
        W, H, U, c = self.W, self.H, self.U, self.cell
        th = self.th
        bx, by, bs = self.bx, self.by, self.bs
        txt = th['text'] + (1,)
        # ---- HUD
        sq = min(H * 0.058, W * 0.13)
        ty = H * 0.955
        self.button('pause', '', W * 0.04, ty - sq / 2, sq, sq, (0.25, 0.45, 0.95))
        Color(1, 1, 1, 1)
        Rectangle(pos=(W * 0.04 + sq * 0.3, ty - sq * 0.22), size=(sq * 0.14, sq * 0.44))
        Rectangle(pos=(W * 0.04 + sq * 0.56, ty - sq * 0.22), size=(sq * 0.14, sq * 0.44))
        free, inv = self.undo_counts()
        uw = sq * 2.1
        ux = W * 0.96 - uw
        can = self.undo_snap is not None and not self.locked
        self.button('undo', 'GERİ AL', ux, ty - sq / 2, uw, sq, (0.95, 0.55, 0.15), enabled=can and (free + inv) > 0,
                    size=sq * 0.3)
        setc((0.9, 0.15, 0.25) if (free + inv) > 0 else (0.45, 0.45, 0.5))
        Ellipse(pos=(ux + uw - sq * 0.33, ty + sq * 0.12), size=(sq * 0.5, sq * 0.5))
        self.text(str(free + inv), ux + uw - sq * 0.08, ty + sq * 0.37, sq * 0.3, (1, 1, 1, 1))
        if self.mode == 'classic':
            low = self.time_left < 60
            col = (1.0, 0.3 + 0.2 * math.sin(self.t * 8), 0.3, 1) if low else txt
            self.numtext(fmt_time(self.time_left), W / 2, ty, U * 0.085, col, shadow=True)
        else:
            self.text('SEVİYE %d' % self.level, W / 2, ty + sq * 0.12, U * 0.055, txt, shadow=True)
            bw = W * 0.3
            self.rrect(W / 2 - bw / 2, ty - sq * 0.32, bw, sq * 0.16, (0, 0, 0), 0.35, sq * 0.08)
            prog = (self.score % LEVEL_STEP) / float(LEVEL_STEP)
            if prog > 0.01:
                self.rrect(W / 2 - bw / 2, ty - sq * 0.32, bw * prog, sq * 0.16, (0.3, 0.9, 0.5), 1.0, sq * 0.08)
        # skor
        self.text('SKOR', W / 2, H * 0.905, U * 0.03, th['sub'] + (1,))
        self.numtext(str(self.dscore), W / 2, H * 0.865, U * 0.11, txt, shadow=True)
        best = max(self.prev_best, self.score)
        newrec = self.score > 0 and self.score >= self.prev_best
        pulse = 0.75 + 0.25 * math.sin(self.t * 6) if newrec else 1.0
        bt = 'YENİ REKOR  %d' % best if newrec else 'REKOR  %d' % best
        tw = self.tex(bt, U * 0.04).width
        self.crown(W / 2 - tw / 2 - U * 0.04, H * 0.815, U * 0.05, (GOLD if best > 0 else GRAY))
        self.text(bt, W / 2 + U * 0.02, H * 0.815, U * 0.04, (GOLD[0], GOLD[1], GOLD[2], pulse) if newrec else th['sub'] + (1,),
                  anchor='c')
        if self.combo >= 2:
            self.rrect(W * 0.70, H * 0.845, W * 0.26, H * 0.04, (1.0, 0.5, 0.15), 1.0, H * 0.02)
            self.text('COMBO x%d' % self.combo, W * 0.83, H * 0.865, U * 0.04, (1, 1, 1, 1))
        # ---- tahta
        ghost = None
        gcells = set()
        hl = set()
        if self.drag is not None and self.drag < len(self.pieces):
            gp = self.pieces[self.drag]
            gpos = self.snap(gp, self.tx, self.ty + c * 2.3)
            if gpos:
                ghost = (gp, gpos)
                for r, cc in gp.cells:
                    gcells.add((gpos[0] + gp.h - 1 - r, gpos[1] + cc))
                g = self.grid
                for r in range(GRID):
                    if all(g[r][k] or (r, k) in gcells for k in range(GRID)):
                        for k in range(GRID):
                            hl.add((r, k))
                for k in range(GRID):
                    if all(g[r][k] or (r, k) in gcells for r in range(GRID)):
                        for r in range(GRID):
                            hl.add((r, k))
        for r in range(GRID):
            for k in range(GRID):
                v = self.grid[r][k]
                if v:
                    t0 = self.pop.get((r, k))
                    s = 1.0
                    if t0 is not None:
                        a = self.t - t0
                        if a < 0.8:
                            s = 1 + 0.28 * math.exp(-6 * a) * math.sin(15 * a)
                    self.cell_draw(bx + k * c, by + r * c, c, (v - 1) % 8, 1.0, s)
        if ghost:
            gp = ghost[0]
            for (r, k) in gcells:
                self.cell_draw(bx + k * c, by + r * c, c, gp.color, 0.5)
            pl = 0.25 + 0.15 * math.sin(self.t * 10)
            for (r, k) in hl:
                setc((1, 1, 1), pl)
                RoundedRectangle(pos=(bx + k * c + c * 0.04, by + r * c + c * 0.04),
                                 size=(c * 0.92, c * 0.92), radius=[c * 0.16])
        # patlayan hücreler
        for rb, cc, col, t0 in self.clearing:
            a = self.t - t0
            if a < 0:
                self.cell_draw(bx + cc * c, by + rb * c, c, col % 8)
                continue
            s = max(0.0, 1 - a / 0.4)
            if s > 0:
                self.cell_draw(bx + cc * c, by + rb * c, c, col % 8, s, 1 + 0.15 * (1 - s),
                               flash=min(0.8, a * 6))
        # parçacıklar
        for p in self.parts:
            setc(p[7], max(0.0, p[4] / p[5]))
            Rectangle(pos=(p[0] - p[6], p[1] - p[6]), size=(p[6] * 2, p[6] * 2))
        # tepsi parçaları
        for p in self.pieces:
            if not p.used and not p.dragging:
                self.draw_piece(p)
        for p in self.pieces:
            if not p.used and p.dragging:
                self.draw_piece(p)
        # yüzen yazılar
        for text, x, y, t0, col, size, life in self.floats:
            age = self.t - t0
            a = min(1.0, (life - age) * 2.5)
            sc = 1 + 0.35 * math.exp(-8 * age) * math.cos(10 * age)
            yy = y + age * c * 0.9
            self.text(text, x, yy, size, (col[0], col[1], col[2], max(0, a)), scale=sc, shadow=True,
                      maxw=W * 0.95)
        if self.banner:
            age = self.t - self.banner[1]
            sc = 1 - math.exp(-8 * age) * math.cos(14 * age)
            a = min(1.0, (1.8 - age) * 2)
            self.text('SEVİYE %d!' % self.banner[0], W / 2, by + bs / 2, U * 0.14, (1, 0.9, 0.3, a),
                      scale=sc, shadow=True, maxw=W * 0.95)

    def spawn_f(self, p):
        a = self.t - p.spawn
        if a <= 0:
            return 0.0
        if a > 1.0:
            return 1.0
        return 1 - math.exp(-7 * a) * math.cos(13 * a)

    def draw_piece(self, p):
        f = self.spawn_f(p)
        if f <= 0.01:
            return
        sc = p.sc * f
        left = p.cx - p.w * sc / 2.0
        bot = p.cy - p.h * sc / 2.0
        if p.dragging:
            for r, k in p.cells:
                Color(0, 0, 0, 0.28)
                RoundedRectangle(pos=(left + k * sc + sc * 0.06, bot + (p.h - 1 - r) * sc - sc * 0.24),
                                 size=(sc * 0.94, sc * 0.94), radius=[sc * 0.2])
        elif p.placeable:
            pulse = 0.5 + 0.5 * math.sin(self.t * 4 + p.slot)
            pad = sc * 0.3
            setc((0.3, 1.0, 0.45), 0.10 + 0.14 * pulse)
            RoundedRectangle(pos=(left - pad, bot - pad), size=(p.w * sc + 2 * pad, p.h * sc + 2 * pad),
                             radius=[sc * 0.5])
            setc((0.4, 1.0, 0.5), 0.35 + 0.4 * pulse)
            Line(rounded_rectangle=(left - pad, bot - pad, p.w * sc + 2 * pad, p.h * sc + 2 * pad, sc * 0.5),
                 width=max(1.0, sc * 0.05))
        ok = p.placeable or p.dragging
        col = p.color if ok else 8
        a = 1.0 if ok else 0.7
        for r, k in p.cells:
            self.cell_draw(left + k * sc, bot + (p.h - 1 - r) * sc, sc, col, a)

    # ------------------------------------------------------------ katmanlar
    def draw_overlay(self):
        W, H, U, th = self.W, self.H, self.U, self.th
        a = self.t - self.ov_t
        Color(0, 0, 0, min(0.65, a * 3))
        Rectangle(pos=(0, 0), size=(W, H))
        pw = min(W * 0.86, U * 0.95)
        kind = self.overlay
        ph = {'pause': U * 0.8, 'over': U * 1.15, 'daily': U * 0.85}.get(kind, U * 0.8)
        ph = min(ph, H * 0.8)
        cx, cy = W / 2.0, H * 0.5
        x0, y0 = cx - pw / 2.0, cy - ph / 2.0
        s = max(0.01, 1 - math.exp(-9 * a) * math.cos(12 * a)) if a < 1.0 else 1.0
        PushMatrix()
        Translate(cx, cy)
        Scale(s, s, 1)
        Translate(-cx, -cy)
        self.rrect(x0, y0, pw, ph, th['panel'], 1.0, U * 0.05)
        txt = th['text'] + (1,)
        sub = th['sub'] + (1,)
        bwid = pw * 0.8
        bxx = cx - bwid / 2.0
        if kind == 'pause':
            self.text('DURAKLATILDI', cx, y0 + ph * 0.85, ph * 0.09, txt, shadow=True)
            self.text('Süre durduruldu' if self.mode == 'classic' else 'Oyun durduruldu',
                      cx, y0 + ph * 0.71, ph * 0.05, sub)
            self.button('resume', 'DEVAM', bxx, y0 + ph * 0.4, bwid, ph * 0.18, (0.2, 0.75, 0.35))
            self.button('tomenu', 'ANA MENÜ', bxx, y0 + ph * 0.12, bwid, ph * 0.18, (0.9, 0.3, 0.35))
        elif kind == 'daily':
            self.text('GÜNLÜK ÖDÜL', cx, y0 + ph * 0.86, ph * 0.09, GOLD + (1,), shadow=True)
            self.text('+500 PUAN', cx, y0 + ph * 0.65, ph * 0.13, txt, shadow=True)
            self.coin(cx - ph * 0.17, y0 + ph * 0.5, ph * 0.045)
            self.text('+100 COIN', cx + ph * 0.02, y0 + ph * 0.5, ph * 0.075, txt)
            self.text('Puan, sonraki oyunun başlangıcına eklenir', cx, y0 + ph * 0.37, ph * 0.04, sub,
                      maxw=pw * 0.9)
            self.button('claim', 'AL', bxx, y0 + ph * 0.08, bwid, ph * 0.2, (0.2, 0.75, 0.35))
        elif kind == 'over':
            r = self.result or {'rec': False, 'coins': 0}
            self.text('OYUN BİTTİ', cx, y0 + ph * 0.89, ph * 0.08, (1.0, 0.4, 0.4, 1), shadow=True)
            self.text(self.over_reason, cx, y0 + ph * 0.81, ph * 0.04, sub)
            self.text('SKOR', cx, y0 + ph * 0.72, ph * 0.04, sub)
            self.text(str(self.score), cx, y0 + ph * 0.62, ph * 0.12, txt, shadow=True)
            if r['rec']:
                pl = 0.8 + 0.2 * math.sin(self.t * 7)
                self.crown(cx - ph * 0.27, y0 + ph * 0.5, ph * 0.07, GOLD)
                self.text('YENİ REKOR!', cx + ph * 0.03, y0 + ph * 0.5, ph * 0.07, (GOLD[0], GOLD[1], GOLD[2], pl))
            else:
                best = self.store.d['best'].get(self.mode, 0)
                self.crown(cx - ph * 0.22, y0 + ph * 0.5, ph * 0.06, GOLD if best else GRAY)
                self.text('En iyi: %d' % best, cx + ph * 0.02, y0 + ph * 0.5, ph * 0.06, txt)
            info = ('Seviye: %d' % self.level) if self.mode == 'adventure' else ('Hamle: %d' % self.moves)
            self.text(info, cx, y0 + ph * 0.41, ph * 0.05, sub)
            self.coin(cx - ph * 0.12, y0 + ph * 0.33, ph * 0.027)
            self.text('+%d COIN' % r['coins'], cx - ph * 0.07, y0 + ph * 0.33, ph * 0.05, GOLD + (1,), anchor='l')
            self.button('again', 'TEKRAR OYNA', bxx, y0 + ph * 0.15, bwid, ph * 0.12, (0.2, 0.75, 0.35))
            self.button('tomenu', 'ANA MENÜ', bxx, y0 + ph * 0.02, bwid, ph * 0.1, (0.9, 0.3, 0.35))
        PopMatrix()


class BlockCrushApp(App):
    title = 'Block Crush'

    def build(self):
        folder = None
        try:
            folder = self.user_data_dir
        except Exception:
            folder = None
        if not folder:
            try:
                folder = os.path.dirname(os.path.abspath(__file__))
            except Exception:
                folder = os.getcwd()
        self.store = Store()
        self.store.open(folder)
        self.audio = Audio(self.store, os.path.join(folder, 'snd'))
        self.game = BlockCrush(self.store, self.audio)
        self.audio.start()
        return self.game

    def on_pause(self):
        try:
            self.game.on_app_pause()
        except Exception:
            pass
        return True

    def on_resume(self):
        try:
            self.game.on_app_resume()
        except Exception:
            pass

    def on_stop(self):
        try:
            self.game.on_app_pause()
        except Exception:
            pass


if __name__ == '__main__':
    BlockCrushApp().run()
