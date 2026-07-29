#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
===============================================================================
  GAME KING SUPER 20 IN 1 : FUN COLLECTION EXTREME
  A GAME KING exclusive   (c) 199X KINGDOMCOM LTD.  ALL RIGHT RESERVED
  "ALL GAME IS DIFFERENT. NO REPEAT. TRUST."
===============================================================================

Twenty games. One cartridge. Zero licences.

  01 TENNIS OF KING      11 AIR HOCKEY 2000
  02 CYCLE OF LIGHT      12 WHACK PANIC
  03 SNAKE BATTLE DX     13 RUN JUMP MAN
  04 TANK MAYHEM         14 CANNON DUEL
  05 INVADER STORM       15 MAZE MUNCHER
  06 BRICK RIVALS        16 FROG ROAD CROSS
  07 FLAP KING           17 TOWER OF STACK
  08 REMEMBER KING       18 SHOOT GALLERY
  09 MATH ATTACK         19 BOMB TAG PANIC
  10 FISH KING           20 PENALTY KING

All games: 1 PLAYER (vs CPU or solo) and 2 PLAYER couch versus/co-op.

NEEDS:   python3 -m pip install pygame
RUN:     python3 twenty_in_one.py               (fullscreen - console mode)
         python3 twenty_in_one.py --windowed    (bench testing)

PADS:    8BitDo pads in X-INPUT mode (power on with START+X).
           Left stick / d-pad ..... move / aim / steer
           A / B / R1 / R2 ........ FIRE (shoot, flap, whack, kick, drop)
           START .................. pause
           START + FIRE held ...... in game: back to cartridge menu
                                    on menu: exit to Game King launcher

KEYBOARD:  P1 = WASD + SPACE          P2 = arrows + RSHIFT

SELF-TEST:  GK_AUTOTEST=1 python3 twenty_in_one.py --windowed
            (plays every game with a chaotic robot, reports results)
===============================================================================
"""

import math, os, sys, random, array
from collections import deque

try:
    import pygame
except ImportError:
    sys.exit("pygame missing — run:  python3 -m pip install pygame")

SW, SH   = 800, 480
COL_P1   = (235, 122, 40)
COL_P2   = (72, 132, 235)
COL_GOLD = (222, 178, 44)
GREY     = (150, 150, 160)
WHITE    = (240, 240, 240)

AUTOTEST = bool(os.environ.get("GK_AUTOTEST"))
WINDOWED = "--windowed" in sys.argv or AUTOTEST
SHOWFPS  = "--fps" in sys.argv

pygame.mixer.pre_init(22050, -16, 1, 256)
pygame.init()
flags = 0 if WINDOWED else pygame.FULLSCREEN | pygame.SCALED
try:
    screen = pygame.display.set_mode((SW, SH), flags)
except pygame.error:
    screen = pygame.display.set_mode((SW, SH))
pygame.display.set_caption("SUPER 20 IN 1 — KINGDOMCOM")
if not WINDOWED:
    pygame.mouse.set_visible(False)
clock = pygame.time.Clock()

# ----------------------------------------------------------------- audio
AUDIO = False
SND = {}
try:
    if pygame.mixer.get_init():
        AUDIO = True
        pygame.mixer.set_num_channels(14)
except pygame.error:
    AUDIO = False

def _tone(f0, f1, dur, vol=0.45, shape="sq"):
    n = int(22050 * dur)
    buf = array.array("h")
    ph = 0.0
    for i in range(n):
        f = f0 + (f1 - f0) * i / n
        ph += f / 22050.0
        p = ph % 1.0
        s = (1.0 if p < 0.5 else -1.0) if shape == "sq" else (2.0 * p - 1.0)
        env = 1.0 - i / n
        buf.append(max(-32767, min(32767, int(32000 * vol * env * s))))
    return pygame.mixer.Sound(buffer=buf.tobytes())

def _noise(dur, vol=0.55):
    n = int(22050 * dur)
    buf = array.array("h")
    v = 0.0
    for i in range(n):
        v = 0.55 * v + 0.45 * random.uniform(-1, 1)
        env = (1.0 - i / n) ** 2
        buf.append(max(-32767, min(32767, int(30000 * vol * v * env))))
    return pygame.mixer.Sound(buffer=buf.tobytes())

if AUDIO:
    try:
        SND["ui"]    = _tone(600, 600, 0.05, 0.3)
        SND["pick"]  = _tone(500, 900, 0.1, 0.35)
        SND["point"] = _tone(523, 1046, 0.25, 0.45)
        SND["coin"]  = _tone(900, 1400, 0.08, 0.35)
        SND["boom"]  = _noise(0.3, 0.6)
        SND["hit"]   = _noise(0.12, 0.5)
        SND["ouch"]  = _tone(300, 90, 0.3, 0.45, "saw")
        SND["tick"]  = _tone(440, 440, 0.06, 0.3)
        SND["go"]    = _tone(880, 880, 0.25, 0.45)
        SND["jump"]  = _tone(300, 700, 0.1, 0.3)
        SND["win"]   = _tone(523, 784, 0.55, 0.5)
        SND["shame"] = _tone(220, 80, 0.5, 0.45, "saw")
    except pygame.error:
        AUDIO = False

def play(k):
    if AUDIO and k in SND:
        SND[k].play()

# ----------------------------------------------------------------- text
_FC = {}
def font(sz):
    if sz not in _FC:
        try:
            _FC[sz] = pygame.font.SysFont("dejavusansmono,dejavusans,freesans",
                                          sz, bold=True)
        except Exception:
            _FC[sz] = pygame.font.Font(None, int(sz * 1.3))
    return _FC[sz]

def text(dst, s, sz, col, center=None, topleft=None, topright=None,
         shadow=(0, 0, 0)):
    img = font(sz).render(s, True, col)
    r = img.get_rect()
    if center: r.center = center
    if topleft: r.topleft = topleft
    if topright: r.topright = topright
    if shadow:
        dst.blit(font(sz).render(s, True, shadow), (r.x + 2, r.y + 2))
    dst.blit(img, r)
    return r

# ----------------------------------------------------------------- input
PADS = []
def scan_pads():
    global PADS
    PADS = []
    for i in range(pygame.joystick.get_count()):
        j = pygame.joystick.Joystick(i)
        j.init()
        PADS.append(j)
scan_pads()

def read_input(pid, keys):
    mx = my = 0.0
    fire = start = False
    js = PADS[pid - 1] if len(PADS) >= pid else None
    if js:
        n = js.get_numaxes()
        def ax(i):
            if i >= n: return 0.0
            v = js.get_axis(i)
            return v if abs(v) > 0.18 else 0.0
        mx += ax(0)
        my += ax(1)
        if n >= 6 and js.get_axis(5) > 0.35:
            fire = True
        if js.get_numhats():
            hx, hy = js.get_hat(0)
            mx += hx
            my -= hy
        nb = js.get_numbuttons()
        for b in (0, 1, 4, 5):
            if b < nb and js.get_button(b): fire = True
        for b in (6, 7, 8, 9, 10, 11):
            if b < nb and js.get_button(b): start = True
    if pid == 1:
        if keys[pygame.K_a]: mx -= 1
        if keys[pygame.K_d]: mx += 1
        if keys[pygame.K_w]: my -= 1
        if keys[pygame.K_s]: my += 1
        if keys[pygame.K_SPACE]: fire = True
        if keys[pygame.K_RETURN]: start = True
    else:
        if keys[pygame.K_LEFT]: mx -= 1
        if keys[pygame.K_RIGHT]: mx += 1
        if keys[pygame.K_UP]: my -= 1
        if keys[pygame.K_DOWN]: my += 1
        if keys[pygame.K_RSHIFT]: fire = True
        if keys[pygame.K_RCTRL]: start = True
    l = math.hypot(mx, my)
    if l > 1:
        mx, my = mx / l, my / l
    return {"mx": mx, "my": my, "fire": fire, "start": start}

PREV = {}
def edge(pid, key, val):
    k = (pid, key)
    p = PREV.get(k, False)
    PREV[k] = val
    return val and not p

def dir4(inp):
    """Dominant stick direction as 'U'/'D'/'L'/'R' or None."""
    mx, my = inp["mx"], inp["my"]
    if abs(mx) < 0.45 and abs(my) < 0.45:
        return None
    if abs(mx) > abs(my):
        return "R" if mx > 0 else "L"
    return "D" if my > 0 else "U"

def clampv(v, a, b):
    return max(a, min(b, v))

def norm(dx, dy):
    d = math.hypot(dx, dy)
    if d < 1e-9:
        return 0.0, 0.0
    return dx / d, dy / d

def pname(w, mode):
    if w == 1: return "PLAYER 1"
    if w == 2: return "CPU" if mode == 1 else "PLAYER 2"
    return "NOBODY"

def wcol(w):
    return {1: COL_P1, 2: COL_P2, 3: COL_GOLD}.get(w, GREY)

# Result helper: games return None to continue, or res(...) to finish.
def res(w, l1, l2=""):
    return {"w": w, "l1": l1, "l2": l2}

GAMES = []
def cart(cls):
    GAMES.append(cls)
    return cls

# =============================================================================
#  THE TWENTY
# =============================================================================
@cart
class Tennis:
    NAME, BLURB = "TENNIS OF KING", "FIRST TO 5. THE BALL IS LAW."
    def __init__(self, mode):
        self.mode, self.bot = mode, mode == 1
        self.y1 = self.y2 = SH / 2
        self.s1 = self.s2 = 0
        self.serve(random.choice((-1, 1)))
    def serve(self, d):
        self.bx, self.by = SW / 2, SH / 2
        a = random.uniform(-0.6, 0.6)
        self.bvx, self.bvy = math.cos(a) * 320 * d, math.sin(a) * 320
        self.spd = 320.0
    def step(self, i1, i2, e1, e2, dt):
        if self.bot:
            tgt = self.by if self.bvx > 0 else SH / 2
            i2 = {"my": clampv((tgt - self.y2) / 40, -0.85, 0.85)}
        self.y1 = clampv(self.y1 + i1["my"] * 340 * dt, 70, SH - 40)
        self.y2 = clampv(self.y2 + i2["my"] * 340 * dt, 70, SH - 40)
        self.bx += self.bvx * dt
        self.by += self.bvy * dt
        if self.by < 46 or self.by > SH - 12:
            self.by = clampv(self.by, 46, SH - 12)
            self.bvy = -self.bvy
            play("tick")
        for px, py, d in ((40, self.y1, 1), (SW - 40, self.y2, -1)):
            if abs(self.bx - px) < 14 and abs(self.by - py) < 46 and \
                    (self.bvx < 0) == (d == 1):
                self.spd = min(620, self.spd + 22)
                ang = (self.by - py) / 46 * 1.0
                self.bvx = math.cos(ang) * self.spd * d
                self.bvy = math.sin(ang) * self.spd
                play("hit")
        if self.bx < -20:
            self.s2 += 1; play("point"); self.serve(1)
        if self.bx > SW + 20:
            self.s1 += 1; play("point"); self.serve(-1)
        if self.s1 >= 5: return res(1, "PLAYER 1 IS TENNIS KING !!")
        if self.s2 >= 5: return res(2, pname(2, self.mode) + " IS TENNIS KING !!")
    def draw(self, t):
        screen.fill((16, 40, 24))
        for y in range(40, SH, 26):
            pygame.draw.rect(screen, (200, 200, 210), (SW // 2 - 2, y, 4, 14))
        pygame.draw.rect(screen, COL_P1, (32, int(self.y1) - 44, 12, 88))
        pygame.draw.rect(screen, COL_P2, (SW - 44, int(self.y2) - 44, 12, 88))
        pygame.draw.circle(screen, WHITE, (int(self.bx), int(self.by)), 8)
        text(screen, "%d" % self.s1, 40, COL_P1, center=(SW / 2 - 90, 24))
        text(screen, "%d" % self.s2, 40, COL_P2, center=(SW / 2 + 90, 24))

@cart
class Cycles:
    NAME, BLURB = "CYCLE OF LIGHT", "DO NOT TOUCH ANY LINE. INCLUDING YOURS."
    C = 8
    def __init__(self, mode):
        self.mode, self.bot = mode, mode == 1
        self.gw, self.gh = SW // self.C, (SH - 40) // self.C
        self.trail = set()
        self.p = [[self.gw // 4, self.gh // 2, 1, 0],
                  [3 * self.gw // 4, self.gh // 2, -1, 0]]
        self.alive = [True, True]
        self.acc = 0.0
    def turn(self, pl, d):
        dx, dy = {"U": (0, -1), "D": (0, 1), "L": (-1, 0), "R": (1, 0)}[d]
        if (dx, dy) != (-pl[2], -pl[3]):
            pl[2], pl[3] = dx, dy
    def freecell(self, x, y):
        return 0 <= x < self.gw and 0 <= y < self.gh and (x, y) not in self.trail
    def step(self, i1, i2, e1, e2, dt):
        d1 = dir4(i1)
        if d1: self.turn(self.p[0], d1)
        if self.bot:
            b = self.p[1]
            ahead = (b[0] + b[2], b[1] + b[3])
            if not self.freecell(*ahead) or random.random() < 0.02:
                opts = []
                for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                    if (dx, dy) != (-b[2], -b[3]) and \
                            self.freecell(b[0] + dx, b[1] + dy):
                        opts.append((dx, dy))
                if opts:
                    b[2], b[3] = random.choice(opts)
        else:
            d2 = dir4(i2)
            if d2: self.turn(self.p[1], d2)
        self.acc += dt
        if self.acc < 0.035:
            return None
        self.acc = 0.0
        heads = []
        for idx, pl in enumerate(self.p):
            if not self.alive[idx]:
                heads.append(None)
                continue
            self.trail.add((pl[0], pl[1]))
            pl[0] += pl[2]; pl[1] += pl[3]
            heads.append((pl[0], pl[1]))
        for idx, h in enumerate(heads):
            if h is None: continue
            if not self.freecell(*h) or heads.count(h) > 1:
                self.alive[idx] = False
                play("boom")
        a1, a2 = self.alive
        if not a1 and not a2: return res(0, "DOUBLE CRASH !!", "NOBODY IS WINNER.")
        if not a1: return res(2, pname(2, self.mode) + " IS LIGHT KING !!")
        if not a2: return res(1, "PLAYER 1 IS LIGHT KING !!")
    def draw(self, t):
        screen.fill((8, 10, 20))
        pygame.draw.rect(screen, (40, 44, 70), (0, 40, SW, SH - 40), 2)
        for (x, y) in self.trail:
            pygame.draw.rect(screen, (36, 60, 90),
                             (x * self.C, 40 + y * self.C, self.C, self.C))
        for idx, pl in enumerate(self.p):
            col = COL_P1 if idx == 0 else COL_P2
            if self.alive[idx]:
                pygame.draw.rect(screen, col,
                                 (pl[0] * self.C - 1, 40 + pl[1] * self.C - 1,
                                  self.C + 2, self.C + 2))
        text(screen, "CYCLE OF LIGHT", 18, GREY, center=(SW / 2, 18))

@cart
class SnakeBattle:
    NAME, BLURB = "SNAKE BATTLE DX", "EAT FOOD. GROW LONG. CRASH = SHAME."
    C = 20
    def __init__(self, mode):
        self.mode, self.bot = mode, mode == 1
        self.gw, self.gh = SW // self.C, (SH - 40) // self.C
        self.s = [deque([(6, self.gh // 2)]), deque([(self.gw - 7, self.gh // 2)])]
        self.d = [(1, 0), (-1, 0)]
        self.grow = [2, 2]
        self.alive = [True, True]
        self.food = []
        self.acc = 0.0
        self.t = 0.0
        for _ in range(4): self.addfood()
    def addfood(self):
        for _ in range(80):
            c = (random.randrange(self.gw), random.randrange(self.gh))
            if c not in self.s[0] and c not in self.s[1] and c not in self.food:
                self.food.append(c)
                return
    def occupied(self, c):
        return c in self.s[0] or c in self.s[1]
    def step(self, i1, i2, e1, e2, dt):
        self.t += dt
        for idx, inp in ((0, i1), (1, i2)):
            if idx == 1 and self.bot: break
            d = dir4(inp)
            if d:
                nd = {"U": (0, -1), "D": (0, 1), "L": (-1, 0), "R": (1, 0)}[d]
                if nd != (-self.d[idx][0], -self.d[idx][1]):
                    self.d[idx] = nd
        if self.bot and self.alive[1]:
            hx, hy = self.s[1][-1]
            tgt = min(self.food, key=lambda f: abs(f[0]-hx)+abs(f[1]-hy)) \
                  if self.food else (self.gw // 2, self.gh // 2)
            opts = []
            for nd in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                if nd == (-self.d[1][0], -self.d[1][1]): continue
                nx, ny = hx + nd[0], hy + nd[1]
                if 0 <= nx < self.gw and 0 <= ny < self.gh and \
                        not self.occupied((nx, ny)):
                    opts.append((abs(tgt[0]-nx)+abs(tgt[1]-ny), nd))
            if opts:
                opts.sort()
                self.d[1] = opts[0][1] if random.random() < 0.9 \
                            else random.choice(opts)[1]
        self.acc += dt
        if self.acc < 0.11: return None
        self.acc = 0.0
        newheads = []
        for idx in (0, 1):
            if not self.alive[idx]:
                newheads.append(None); continue
            hx, hy = self.s[idx][-1]
            newheads.append((hx + self.d[idx][0], hy + self.d[idx][1]))
        for idx, h in enumerate(newheads):
            if h is None: continue
            hx, hy = h
            dead = not (0 <= hx < self.gw and 0 <= hy < self.gh) \
                   or self.occupied(h) or newheads.count(h) > 1
            if dead:
                self.alive[idx] = False
                play("boom")
                continue
            self.s[idx].append(h)
            if h in self.food:
                self.food.remove(h)
                self.grow[idx] += 3
                self.addfood()
                play("coin")
            if self.grow[idx] > 0:
                self.grow[idx] -= 1
            else:
                self.s[idx].popleft()
        a1, a2 = self.alive
        n2 = pname(2, self.mode)
        if not a1 and not a2: return res(0, "DOUBLE CRASH !!", "ALL IS SHAME.")
        if not a1: return res(2, n2 + " IS SNAKE KING !!")
        if not a2: return res(1, "PLAYER 1 IS SNAKE KING !!")
        if self.t > 75:
            l1, l2 = len(self.s[0]), len(self.s[1])
            if l1 == l2: return res(0, "EQUAL SNAKE.", "NOBODY IS WINNER.")
            w = 1 if l1 > l2 else 2
            return res(w, pname(w, self.mode) + " IS LONGEST !!")
    def draw(self, t):
        screen.fill((10, 16, 12))
        for fx, fy in self.food:
            pygame.draw.circle(screen, (230, 80, 70),
                               (fx * self.C + 10, 40 + fy * self.C + 10), 7)
        for idx in (0, 1):
            col = COL_P1 if idx == 0 else COL_P2
            for j, (x, y) in enumerate(self.s[idx]):
                c = col if j == len(self.s[idx]) - 1 else \
                    tuple(int(v * 0.7) for v in col)
                pygame.draw.rect(screen, c,
                                 (x * self.C + 1, 40 + y * self.C + 1,
                                  self.C - 2, self.C - 2))
        text(screen, "P1 %d" % len(self.s[0]), 20, COL_P1, topleft=(12, 8))
        text(screen, "%d %s" % (len(self.s[1]), "CPU" if self.bot else "P2"),
             20, COL_P2, topright=(SW - 12, 8))
        text(screen, "%d" % max(0, int(76 - self.t)), 20, GREY,
             center=(SW / 2, 18))

@cart
class TankMayhem:
    NAME, BLURB = "TANK MAYHEM", "SHELL BOUNCES ONE TIME. FIRST TO 3."
    WALLS = [pygame.Rect(200, 140, 40, 200), pygame.Rect(560, 140, 40, 200),
             pygame.Rect(340, 60, 120, 36), pygame.Rect(340, 384, 120, 36)]
    def __init__(self, mode):
        self.mode, self.bot = mode, mode == 1
        self.s1 = self.s2 = 0
        self.round_reset()
    def round_reset(self):
        self.t1 = [110.0, SH / 2, 0.0]
        self.t2 = [SW - 110.0, SH / 2, math.pi]
        self.shells = []
        self.freeze = 1.0
    def move_tank(self, tk, inp, dt):
        tk[2] += inp["mx"] * 3.2 * dt
        fwd = -inp["my"]
        nx = tk[0] + math.cos(tk[2]) * fwd * 170 * dt
        ny = tk[1] + math.sin(tk[2]) * fwd * 170 * dt
        r = pygame.Rect(int(nx) - 14, int(ny) - 14, 28, 28)
        if not any(r.colliderect(w) for w in self.WALLS) and \
                40 < nx < SW - 40 and 60 < ny < SH - 20:
            tk[0], tk[1] = nx, ny
    def fire(self, tk, owner):
        if any(s[5] == owner for s in self.shells):
            return
        self.shells.append([tk[0] + math.cos(tk[2]) * 22,
                            tk[1] + math.sin(tk[2]) * 22,
                            math.cos(tk[2]) * 420, math.sin(tk[2]) * 420,
                            1, owner])
        play("hit")
    def step(self, i1, i2, e1, e2, dt):
        if self.freeze > 0:
            self.freeze -= dt
            return None
        if self.bot:
            ta = math.atan2(self.t1[1] - self.t2[1], self.t1[0] - self.t2[0])
            da = (ta - self.t2[2] + math.pi) % (2 * math.pi) - math.pi
            i2 = {"mx": clampv(da * 2.5, -1, 1),
                  "my": -0.6 if abs(da) < 0.8 else 0.0}
            e2 = abs(da) < 0.25 and random.random() < 0.06
        self.move_tank(self.t1, i1, dt)
        self.move_tank(self.t2, i2, dt)
        if e1: self.fire(self.t1, 1)
        if e2: self.fire(self.t2, 2)
        for s in self.shells[:]:
            s[0] += s[2] * dt
            s[1] += s[3] * dt
            bounced = False
            if s[0] < 42 or s[0] > SW - 42: s[2] = -s[2]; bounced = True
            if s[1] < 62 or s[1] > SH - 22: s[3] = -s[3]; bounced = True
            sr = pygame.Rect(int(s[0]) - 4, int(s[1]) - 4, 8, 8)
            for w in self.WALLS:
                if sr.colliderect(w):
                    if abs(s[0] - w.centerx) * w.h > abs(s[1] - w.centery) * w.w:
                        s[2] = -s[2]
                    else:
                        s[3] = -s[3]
                    bounced = True
            if bounced:
                s[4] -= 1
                play("tick")
                if s[4] < 0:
                    self.shells.remove(s)
                    continue
            for tk, owner in ((self.t1, 1), (self.t2, 2)):
                if math.hypot(s[0] - tk[0], s[1] - tk[1]) < 17:
                    play("boom")
                    if owner == 1: self.s2 += 1
                    else: self.s1 += 1
                    if self.s1 >= 3:
                        return res(1, "PLAYER 1 IS TANK KING !!")
                    if self.s2 >= 3:
                        return res(2, pname(2, self.mode) + " IS TANK KING !!")
                    self.round_reset()
                    return None
    def draw(self, t):
        screen.fill((60, 54, 40))
        pygame.draw.rect(screen, (40, 36, 26), (40, 60, SW - 80, SH - 80), 4)
        for w in self.WALLS:
            pygame.draw.rect(screen, (90, 80, 60), w)
            pygame.draw.rect(screen, (30, 26, 18), w, 3)
        for tk, col in ((self.t1, COL_P1), (self.t2, COL_P2)):
            pygame.draw.circle(screen, (20, 20, 20), (int(tk[0]), int(tk[1])), 16)
            pygame.draw.circle(screen, col, (int(tk[0]), int(tk[1])), 13)
            pygame.draw.line(screen, (20, 20, 20), (tk[0], tk[1]),
                             (tk[0] + math.cos(tk[2]) * 24,
                              tk[1] + math.sin(tk[2]) * 24), 6)
        for s in self.shells:
            pygame.draw.circle(screen, WHITE, (int(s[0]), int(s[1])), 4)
        text(screen, "%d" % self.s1, 30, COL_P1, center=(SW / 2 - 60, 30))
        text(screen, "%d" % self.s2, 30, COL_P2, center=(SW / 2 + 60, 30))
        if self.freeze > 0:
            text(screen, "READY...", 26, COL_GOLD, center=(SW / 2, SH / 2))

@cart
class InvaderStorm:
    NAME, BLURB = "INVADER STORM", "CO-OP. SHOOT ALIENS. PROTECT THE EARTH."
    def __init__(self, mode):
        self.mode, self.bot = mode, mode == 1
        self.px = [SW * 0.35, SW * 0.65]
        self.cool = [0.0, 0.0]
        self.shots = []
        self.bombs = []
        self.kills = [0, 0]
        self.aliens = []
        for r in range(3):
            for c in range(8):
                self.aliens.append([120 + c * 70.0, 90 + r * 46.0])
        self.adir = 1
        self.aspd = 26.0
        self.bomb_t = 1.2
    def step(self, i1, i2, e1, e2, dt):
        if self.bot:
            tgt = min(self.aliens, key=lambda a: abs(a[0] - self.px[1]))[0] \
                  if self.aliens else SW / 2
            i2 = {"mx": clampv((tgt - self.px[1]) / 50, -0.9, 0.9), "my": 0}
            e2 = random.random() < 0.07
        for idx, (inp, ed) in enumerate(((i1, e1), (i2, e2))):
            self.px[idx] = clampv(self.px[idx] + inp["mx"] * 300 * dt,
                                  30, SW - 30)
            self.cool[idx] = max(0.0, self.cool[idx] - dt)
            if ed and self.cool[idx] <= 0:
                self.shots.append([self.px[idx], SH - 60.0, idx])
                self.cool[idx] = 0.35
                play("hit")
        edge_hit = False
        lo = min((a[0] for a in self.aliens), default=0)
        hi = max((a[0] for a in self.aliens), default=0)
        if (self.adir > 0 and hi > SW - 50) or (self.adir < 0 and lo < 50):
            edge_hit = True
        if edge_hit:
            self.adir = -self.adir
            for a in self.aliens:
                a[1] += 16
        for a in self.aliens:
            a[0] += self.adir * self.aspd * dt
            if a[1] > SH - 90:
                return res(0, "ALIENS REACH THE EARTH.", "ALL MANKIND IS SHAME.")
        self.aspd = 26 + (24 - len(self.aliens)) * 4.5
        self.bomb_t -= dt
        if self.bomb_t <= 0 and self.aliens:
            self.bomb_t = max(0.35, 1.3 - (24 - len(self.aliens)) * 0.035)
            src = random.choice(self.aliens)
            self.bombs.append([src[0], src[1] + 10])
        for s in self.shots[:]:
            s[1] -= 480 * dt
            if s[1] < 40:
                self.shots.remove(s); continue
            for a in self.aliens:
                if abs(a[0] - s[0]) < 22 and abs(a[1] - s[1]) < 16:
                    self.aliens.remove(a)
                    self.kills[s[2]] += 1
                    if s in self.shots: self.shots.remove(s)
                    play("boom")
                    break
        for b in self.bombs[:]:
            b[1] += 230 * dt
            if b[1] > SH:
                self.bombs.remove(b); continue
            for idx in range(2):
                if abs(b[0] - self.px[idx]) < 20 and b[1] > SH - 52:
                    play("shame")
                    return res(0, "YOUR SHIP IS EXPLODE.",
                               "THE ALIENS ARE WINNER.")
        if not self.aliens:
            k1, k2 = self.kills
            sub = "P1 KILL %d.  %s KILL %d." % (k1, "CPU" if self.bot else "P2", k2)
            return res(3, "THE EARTH IS SAFE !!", sub)
    def draw(self, t):
        screen.fill((6, 8, 18))
        for i in range(40):
            pygame.draw.circle(screen, (60, 60, 80),
                               ((i * 97) % SW, (i * 53) % (SH - 100) + 40), 1)
        for a in self.aliens:
            x, y = int(a[0]), int(a[1])
            wob = 2 if int(t * 3) % 2 else -2
            pygame.draw.rect(screen, (120, 220, 120), (x - 14, y - 8, 28, 16),
                             border_radius=4)
            pygame.draw.rect(screen, (120, 220, 120), (x - 18, y - 2 + wob, 4, 8))
            pygame.draw.rect(screen, (120, 220, 120), (x + 14, y - 2 - wob, 4, 8))
            pygame.draw.rect(screen, (10, 40, 10), (x - 8, y - 4, 5, 5))
            pygame.draw.rect(screen, (10, 40, 10), (x + 3, y - 4, 5, 5))
        for s in self.shots:
            pygame.draw.rect(screen, WHITE, (int(s[0]) - 2, int(s[1]) - 8, 4, 12))
        for b in self.bombs:
            pygame.draw.circle(screen, (240, 120, 60), (int(b[0]), int(b[1])), 5)
        for idx, col in ((0, COL_P1), (1, COL_P2)):
            x = int(self.px[idx])
            pygame.draw.polygon(screen, col, [(x, SH - 64), (x - 18, SH - 34),
                                              (x + 18, SH - 34)])
        text(screen, "ALIENS %d" % len(self.aliens), 18, GREY,
             center=(SW / 2, 18))

@cart
class BrickRivals:
    NAME, BLURB = "BRICK RIVALS", "SMASH YOUR WALL FIRST. 60 SECOND."
    def __init__(self, mode):
        self.mode, self.bot = mode, mode == 1
        self.t = 0.0
        self.field = []
        for side in (0, 1):
            ox = 20 + side * 400
            bricks = []
            for r in range(5):
                for c in range(8):
                    bricks.append(pygame.Rect(ox + c * 45, 70 + r * 20, 41, 16))
            self.field.append({"ox": ox, "bricks": bricks,
                               "px": ox + 180.0, "bx": ox + 180.0, "by": 300.0,
                               "vx": 150.0, "vy": -260.0, "stuck": 1.0})
    def step(self, i1, i2, e1, e2, dt):
        self.t += dt
        for idx, inp in ((0, i1), (1, i2)):
            f = self.field[idx]
            if idx == 1 and self.bot:
                inp = {"mx": clampv((f["bx"] - f["px"]) / 40, -0.88, 0.88)}
            f["px"] = clampv(f["px"] + inp["mx"] * 340 * dt,
                             f["ox"] + 34, f["ox"] + 360 - 34)
            if f["stuck"] > 0:
                f["stuck"] -= dt
                f["bx"], f["by"] = f["px"], 430.0
                continue
            f["bx"] += f["vx"] * dt
            f["by"] += f["vy"] * dt
            if f["bx"] < f["ox"] + 8: f["bx"] = f["ox"] + 8; f["vx"] = abs(f["vx"])
            if f["bx"] > f["ox"] + 352: f["bx"] = f["ox"] + 352; f["vx"] = -abs(f["vx"])
            if f["by"] < 48: f["by"] = 48; f["vy"] = abs(f["vy"])
            if f["by"] > 452:
                f["stuck"] = 1.0
                play("ouch")
                continue
            if abs(f["by"] - 442) < 8 and abs(f["bx"] - f["px"]) < 40 and f["vy"] > 0:
                f["vy"] = -abs(f["vy"]) * 1.02
                f["vx"] += (f["bx"] - f["px"]) * 4
                play("tick")
            br = pygame.Rect(int(f["bx"]) - 6, int(f["by"]) - 6, 12, 12)
            for b in f["bricks"]:
                if br.colliderect(b):
                    f["bricks"].remove(b)
                    if abs(f["bx"] - b.centerx) * b.h > abs(f["by"] - b.centery) * b.w:
                        f["vx"] = -f["vx"]
                    else:
                        f["vy"] = -f["vy"]
                    play("hit")
                    break
        n2 = pname(2, self.mode)
        if not self.field[0]["bricks"]:
            return res(1, "PLAYER 1 SMASH ALL !!", "BRICK KING !!")
        if not self.field[1]["bricks"]:
            return res(2, n2 + " SMASH ALL !!", "BRICK KING !!")
        if self.t > 60:
            r0 = len(self.field[0]["bricks"])
            r1 = len(self.field[1]["bricks"])
            if r0 == r1: return res(0, "EQUAL BRICK.", "NOBODY IS WINNER.")
            w = 1 if r0 < r1 else 2
            return res(w, pname(w, self.mode) + " IS BRICK KING !!")
    def draw(self, t):
        screen.fill((18, 14, 26))
        cols = [(230, 90, 80), (230, 160, 60), (220, 210, 70),
                (110, 200, 90), (90, 140, 230)]
        for idx in (0, 1):
            f = self.field[idx]
            pygame.draw.rect(screen, (40, 36, 60), (f["ox"], 40, 360, 420), 2)
            for b in f["bricks"]:
                pygame.draw.rect(screen, cols[(b.y - 70) // 20 % 5], b)
                pygame.draw.rect(screen, (20, 16, 30), b, 1)
            pcol = COL_P1 if idx == 0 else COL_P2
            pygame.draw.rect(screen, pcol, (int(f["px"]) - 34, 442, 68, 10))
            pygame.draw.circle(screen, WHITE, (int(f["bx"]), int(f["by"])), 6)
        text(screen, "%d" % max(0, int(61 - self.t)), 22, GREY,
             center=(SW / 2, 20))
@cart
class FlapKing:
    NAME, BLURB = "FLAP KING", "FIRE = FLAP. PASS 15 GATES OR OUTLIVE HIM."
    def __init__(self, mode):
        self.mode, self.bot = mode, mode == 1
        self.y = [200.0, 280.0]
        self.vy = [0.0, 0.0]
        self.alive = [True, True]
        self.gates = [[SW + i * 260.0, random.randint(120, 340)] for i in range(4)]
        self.passed = [0, 0]
        self.spd = 170.0
    def step(self, i1, i2, e1, e2, dt):
        if self.bot and self.alive[1]:
            nxt = min((g for g in self.gates if g[0] > 90), key=lambda g: g[0],
                      default=None)
            e2 = nxt is not None and self.y[1] > nxt[1] + 26 and \
                 random.random() < 0.5
        self.spd += 4 * dt
        for g in self.gates:
            g[0] -= self.spd * dt
            if g[0] < -40:
                g[0] += 4 * 260
                g[1] = random.randint(110, 350)
                for idx in (0, 1):
                    if self.alive[idx]:
                        self.passed[idx] += 1
                play("tick")
        for idx, ed in ((0, e1), (1, e2)):
            if not self.alive[idx]: continue
            if ed:
                self.vy[idx] = -300
                play("jump")
            self.vy[idx] += 820 * dt
            self.y[idx] += self.vy[idx] * dt
            if self.y[idx] < 46 or self.y[idx] > SH - 14:
                self.alive[idx] = False
                play("boom")
                continue
            for g in self.gates:
                if 92 < g[0] < 148:
                    if not (g[1] - 62 < self.y[idx] < g[1] + 62):
                        self.alive[idx] = False
                        play("boom")
        a1, a2 = self.alive
        n2 = pname(2, self.mode)
        if not a1 and not a2:
            return res(0, "DOUBLE SPLAT !!", "THE SKY REJECTS ALL.")
        if not a1: return res(2, n2 + " IS FLAP KING !!")
        if not a2: return res(1, "PLAYER 1 IS FLAP KING !!")
        for idx in (0, 1):
            if self.passed[idx] >= 15:
                w = idx + 1
                return res(w, pname(w, self.mode) + " PASS 15 GATE !!",
                           "FLAP KING !!")
    def draw(self, t):
        screen.fill((100, 160, 210))
        pygame.draw.rect(screen, (86, 130, 70), (0, SH - 12, SW, 12))
        for g in self.gates:
            x = int(g[0])
            pygame.draw.rect(screen, (70, 140, 60), (x - 26, 40, 52, g[1] - 62 - 40))
            pygame.draw.rect(screen, (70, 140, 60), (x - 26, g[1] + 62, 52, SH - g[1]))
            pygame.draw.rect(screen, (50, 100, 44), (x - 30, g[1] - 62 - 14, 60, 14))
            pygame.draw.rect(screen, (50, 100, 44), (x - 30, g[1] + 62, 60, 14))
        for idx, col in ((0, COL_P1), (1, COL_P2)):
            if not self.alive[idx]: continue
            y = int(self.y[idx])
            pygame.draw.circle(screen, (15, 15, 15), (120, y), 13)
            pygame.draw.circle(screen, col, (120, y), 11)
            wob = 4 if self.vy[idx] < 0 else -2
            pygame.draw.ellipse(screen, (15, 15, 15), (104, y - 2 + wob, 14, 8))
            pygame.draw.polygon(screen, (250, 200, 60),
                                [(131, y - 3), (142, y), (131, y + 3)])
        text(screen, "P1 %d" % self.passed[0], 20, COL_P1, topleft=(12, 8))
        text(screen, "%d %s" % (self.passed[1], "CPU" if self.bot else "P2"),
             20, COL_P2, topright=(SW - 12, 8))

@cart
class RememberKing:
    NAME, BLURB = "REMEMBER KING", "WATCH SEQUENCE. REPEAT SEQUENCE. OR SHAME."
    DIRS = ["U", "D", "L", "R"]
    POS = {"U": (SW // 2, 150), "D": (SW // 2, 330),
           "L": (SW // 2 - 150, 240), "R": (SW // 2 + 150, 240)}
    def __init__(self, mode):
        self.mode, self.bot = mode, mode == 1
        self.seq = [random.choice(self.DIRS) for _ in range(2)]
        self.phase = "show"
        self.show_i = 0
        self.pt = 0.0
        self.turn = 0
        self.prog = 0
        self.lastdir = None
        self.flash = None
    def extend(self):
        self.seq.append(random.choice(self.DIRS))
        self.phase = "show"
        self.show_i = 0
        self.pt = 0.0
    def step(self, i1, i2, e1, e2, dt):
        self.pt += dt
        if self.phase == "show":
            if self.pt > 0.55:
                self.pt = 0.0
                self.show_i += 1
                if self.show_i > len(self.seq):
                    self.phase = "input"
                    self.prog = 0
                    self.pt = 0.0
                    self.lastdir = "X"
                else:
                    play("tick")
            self.flash = self.seq[self.show_i - 1] \
                if 1 <= self.show_i <= len(self.seq) and self.pt < 0.32 else None
        elif self.phase == "input":
            self.flash = None
            inp = i1 if self.turn == 0 else i2
            d = None
            if self.turn == 1 and self.bot:
                if self.pt > 0.45:
                    self.pt = 0.0
                    fail_p = 0.03 * len(self.seq)
                    d = self.seq[self.prog] if random.random() > fail_p \
                        else random.choice(self.DIRS)
            else:
                cur = dir4(inp)
                if cur != self.lastdir:
                    self.lastdir = cur
                    if cur: d = cur
            if d:
                self.flash = d
                if d == self.seq[self.prog]:
                    self.prog += 1
                    play("coin")
                    if self.prog >= len(self.seq):
                        self.turn = 1 - self.turn
                        if self.turn == 0:
                            self.extend()
                        else:
                            self.phase = "input"
                            self.prog = 0
                            self.pt = 0.0
                            self.lastdir = "X"
                            play("go")
                else:
                    play("shame")
                    w = 2 if self.turn == 0 else 1
                    loser = pname(self.turn + 1, self.mode)
                    return res(w, pname(w, self.mode) + " IS MEMORY KING !!",
                               loser + " FORGOT AT LENGTH %d." % len(self.seq))
            if len(self.seq) > 14:
                return res(0, "BOTH MEMORY IS PERFECT.", "SUSPICIOUS. DRAW.")
    def draw(self, t):
        screen.fill((22, 16, 34))
        text(screen, "SEQUENCE LENGTH %d" % len(self.seq), 20, GREY,
             center=(SW / 2, 24))
        who = "P1" if self.turn == 0 else ("CPU" if self.bot else "P2")
        msg = "WATCH..." if self.phase == "show" else who + " REPEAT !!"
        text(screen, msg, 26, COL_GOLD if self.phase != "show" else WHITE,
             center=(SW / 2, 60))
        for d, (x, y) in self.POS.items():
            on = self.flash == d
            col = (250, 230, 90) if on else (70, 60, 100)
            pts = {"U": [(x, y - 34), (x - 30, y + 22), (x + 30, y + 22)],
                   "D": [(x, y + 34), (x - 30, y - 22), (x + 30, y - 22)],
                   "L": [(x - 34, y), (x + 22, y - 30), (x + 22, y + 30)],
                   "R": [(x + 34, y), (x - 22, y - 30), (x - 22, y + 30)]}[d]
            pygame.draw.polygon(screen, col, pts)
            pygame.draw.polygon(screen, (16, 12, 26), pts, 3)
        if self.phase == "input":
            c = COL_P1 if self.turn == 0 else COL_P2
            pygame.draw.circle(screen, c, (SW // 2, 240), 14)
        text(screen, "PROGRESS %d/%d" % (self.prog, len(self.seq)), 18, GREY,
             center=(SW / 2, 430))

@cart
class MathAttack:
    NAME, BLURB = "MATH ATTACK", "EDUCATION EDITION. FIRST CORRECT TAKE POINT."
    def __init__(self, mode):
        self.mode, self.bot = mode, mode == 1
        self.s1 = self.s2 = 0
        self.lock = [0.0, 0.0]
        self.bt = 0.0
        self.newq()
    def newq(self):
        op = random.choice("+-x")
        a, b = random.randint(2, 12), random.randint(2, 12)
        if op == "+": ans = a + b
        elif op == "-":
            if b > a: a, b = b, a
            ans = a - b
        else: ans = a * b
        self.q = "%d %s %d = ?" % (a, op, b)
        opts = {ans}
        while len(opts) < 4:
            opts.add(max(0, ans + random.choice((-3, -2, -1, 1, 2, 3, 10, -10))))
        opts = list(opts)
        random.shuffle(opts)
        self.opts = opts
        self.correct = "UDLR"[opts.index(ans)]
        self.last = [None, None]
        self.bt = random.gauss(1.4, 0.4)
        self.qt = 0.0
    def step(self, i1, i2, e1, e2, dt):
        self.qt += dt
        self.bt -= dt
        for idx in (0, 1):
            self.lock[idx] = max(0.0, self.lock[idx] - dt)
        picks = [None, None]
        for idx, inp in ((0, i1), (1, i2)):
            if idx == 1 and self.bot: break
            cur = dir4(inp)
            if cur != self.last[idx]:
                self.last[idx] = cur
                if cur and self.lock[idx] <= 0:
                    picks[idx] = cur
        if self.bot and self.bt <= 0 and self.lock[1] <= 0:
            picks[1] = self.correct if random.random() < 0.85 \
                       else random.choice("UDLR")
            self.bt = 99
        for idx in (0, 1):
            p = picks[idx]
            if not p: continue
            if p == self.correct:
                if idx == 0: self.s1 += 1
                else: self.s2 += 1
                play("point")
                if self.s1 >= 5: return res(1, "PLAYER 1 IS MATH KING !!",
                                            "EDUCATION COMPLETE.")
                if self.s2 >= 5: return res(2, pname(2, self.mode) +
                                            " IS MATH KING !!",
                                            "EDUCATION COMPLETE.")
                self.newq()
                return None
            else:
                self.lock[idx] = 1.6
                play("shame")
        if self.qt > 9:
            self.newq()
    def draw(self, t):
        screen.fill((16, 26, 40))
        pygame.draw.rect(screen, (30, 46, 66), (140, 60, SW - 280, 90),
                         border_radius=10)
        text(screen, self.q, 44, WHITE, center=(SW / 2, 105))
        lab = {"U": (SW // 2, 210), "D": (SW // 2, 390),
               "L": (SW // 2 - 190, 300), "R": (SW // 2 + 190, 300)}
        for i, d in enumerate("UDLR"):
            x, y = lab[d]
            pygame.draw.rect(screen, (44, 60, 88), (x - 70, y - 26, 140, 52),
                             border_radius=8)
            text(screen, str(self.opts[i]), 30, COL_GOLD, center=(x, y))
            text(screen, {"U": "^", "D": "v", "L": "<", "R": ">"}[d], 18, GREY,
                 center=(x - 56, y))
        text(screen, "P1 %d" % self.s1, 24,
             COL_P1 if self.lock[0] <= 0 else (120, 60, 40), topleft=(16, 10))
        text(screen, "%d %s" % (self.s2, "CPU" if self.bot else "P2"), 24,
             COL_P2 if self.lock[1] <= 0 else (40, 60, 120), topright=(SW - 16, 10))
        if self.lock[0] > 0:
            text(screen, "P1 WRONG !! WAIT.", 16, (230, 90, 80),
                 center=(SW / 2, 452))

@cart
class FishKing:
    NAME, BLURB = "FISH KING", "FIRE WHEN FISH IS ON HOOK. 40 SECOND."
    def __init__(self, mode):
        self.mode, self.bot = mode, mode == 1
        self.t = 0.0
        self.w = [0, 0]
        self.hooky = [260.0, 260.0]
        self.fish = []
        self.spawn = 0.0
        self.flash = [0.0, 0.0]
    def step(self, i1, i2, e1, e2, dt):
        self.t += dt
        self.spawn -= dt
        if self.spawn <= 0:
            self.spawn = random.uniform(0.5, 1.1)
            side = random.random() < 0.5
            sz = random.choice((1, 1, 2, 2, 3))
            y = random.uniform(180, 430)
            self.fish.append([(-30.0 if side else SW + 30.0), y,
                              (90 + sz * 25) * (1 if side else -1), sz])
        for idx, inp in ((0, i1), (1, i2)):
            if idx == 1 and self.bot: break
            self.hooky[idx] = clampv(self.hooky[idx] + inp["my"] * 240 * dt,
                                     170, 440)
        hx = [SW // 2 - 130, SW // 2 + 130]
        if self.bot:
            near = None
            best = 1e9
            for f in self.fish:
                d = abs(f[0] - hx[1])
                if d < best and d < 160:
                    best, near = d, f
            if near:
                self.hooky[1] = clampv(self.hooky[1] +
                                       clampv(near[1] - self.hooky[1], -1, 1)
                                       * 200 * dt, 170, 440)
                e2 = abs(near[0] - hx[1]) < 26 and \
                     abs(near[1] - self.hooky[1]) < 24 and random.random() < 0.4
        for idx, ed in ((0, e1), (1, e2)):
            self.flash[idx] = max(0.0, self.flash[idx] - dt)
            if ed:
                caught = None
                for f in self.fish:
                    if abs(f[0] - hx[idx]) < 30 and \
                            abs(f[1] - self.hooky[idx]) < 26:
                        caught = f
                        break
                if caught:
                    self.fish.remove(caught)
                    self.w[idx] += caught[3]
                    self.flash[idx] = 0.4
                    play("coin")
                else:
                    play("tick")
        for f in self.fish[:]:
            f[0] += f[2] * dt
            if f[0] < -60 or f[0] > SW + 60:
                self.fish.remove(f)
        if self.t >= 40:
            n2 = pname(2, self.mode)
            if self.w[0] == self.w[1]:
                return res(0, "EQUAL FISH.", "THE SEA IS UNDECIDED.")
            w = 1 if self.w[0] > self.w[1] else 2
            return res(w, pname(w, self.mode) + " IS FISH KING !!",
                       "TOTAL FISH WEIGHT %d KILOGRAM." % max(self.w))
    def draw(self, t):
        screen.fill((90, 150, 200))
        pygame.draw.rect(screen, (30, 70, 130), (0, 150, SW, SH - 150))
        pygame.draw.rect(screen, (24, 56, 108), (0, 300, SW, SH - 300))
        pygame.draw.rect(screen, (120, 80, 50), (SW // 2 - 200, 96, 400, 22))
        hx = [SW // 2 - 130, SW // 2 + 130]
        for idx, col in ((0, COL_P1), (1, COL_P2)):
            x = hx[idx]
            draw_boatman = (x - 14, 60)
            pygame.draw.rect(screen, col, (x - 12, 66, 24, 30), border_radius=5)
            pygame.draw.circle(screen, (212, 168, 138), (x, 56), 9)
            pygame.draw.line(screen, (230, 230, 230), (x, 100),
                             (x, self.hooky[idx]), 2)
            hcol = (250, 250, 120) if self.flash[idx] > 0 else (230, 230, 230)
            pygame.draw.circle(screen, hcol, (x, int(self.hooky[idx])), 7, 3)
        for f in self.fish:
            x, y, v, sz = int(f[0]), int(f[1]), f[2], f[3]
            r = 8 + sz * 4
            col = [(140, 200, 220), (250, 180, 80), (230, 100, 90)][sz - 1]
            pygame.draw.ellipse(screen, col, (x - r, y - r // 2, r * 2, r))
            tx = x - r - 8 if v > 0 else x + r + 8
            pygame.draw.polygon(screen, col, [(tx, y),
                                              (x - r if v > 0 else x + r, y - 6),
                                              (x - r if v > 0 else x + r, y + 6)])
        text(screen, "P1 %dKG" % self.w[0], 22, COL_P1, topleft=(14, 8))
        text(screen, "%dKG %s" % (self.w[1], "CPU" if self.bot else "P2"), 22,
             COL_P2, topright=(SW - 14, 8))
        text(screen, "%d" % max(0, int(41 - self.t)), 24, WHITE,
             center=(SW / 2, 20))

@cart
class AirHockey:
    NAME, BLURB = "AIR HOCKEY 2000", "FIRST TO 5. VERY SLIPPY."
    def __init__(self, mode):
        self.mode, self.bot = mode, mode == 1
        self.s1 = self.s2 = 0
        self.reset()
    def reset(self):
        self.p1 = [160.0, SH / 2, 0.0, 0.0]
        self.p2 = [SW - 160.0, SH / 2, 0.0, 0.0]
        self.puck = [SW / 2, SH / 2, 0.0, 0.0]
        self.freeze = 0.8
    def step(self, i1, i2, e1, e2, dt):
        if self.freeze > 0:
            self.freeze -= dt
            return None
        if self.bot:
            px, py = self.puck[0], self.puck[1]
            if px > SW / 2 - 40:
                tx, ty = px + 24, py
            else:
                tx, ty = SW - 160, SH / 2
            i2 = {"mx": clampv((tx - self.p2[0]) / 50, -1, 1),
                  "my": clampv((ty - self.p2[1]) / 50, -1, 1)}
        for pl, inp, lo, hi in ((self.p1, i1, 50, SW / 2 - 22),
                                (self.p2, i2, SW / 2 + 22, SW - 50)):
            pl[2] += (inp["mx"] * 330 - pl[2]) * min(1, 10 * dt)
            pl[3] += (inp["my"] * 330 - pl[3]) * min(1, 10 * dt)
            pl[0] = clampv(pl[0] + pl[2] * dt, lo, hi)
            pl[1] = clampv(pl[1] + pl[3] * dt, 76, SH - 36)
        pk = self.puck
        pk[2] -= pk[2] * min(1, 0.25 * dt)
        pk[3] -= pk[3] * min(1, 0.25 * dt)
        sp = math.hypot(pk[2], pk[3])
        if sp > 760:
            pk[2], pk[3] = pk[2] / sp * 760, pk[3] / sp * 760
        pk[0] += pk[2] * dt
        pk[1] += pk[3] * dt
        mouth = SH / 2 - 70 < pk[1] < SH / 2 + 70
        if pk[0] < 46:
            if mouth and pk[0] < 30:
                self.s2 += 1; play("point"); self.reset()
                if self.s2 >= 5:
                    return res(2, pname(2, self.mode) + " IS HOCKEY KING !!")
                return None
            elif not mouth:
                pk[0] = 46; pk[2] = abs(pk[2]) * 0.92; play("tick")
        if pk[0] > SW - 46:
            if mouth and pk[0] > SW - 30:
                self.s1 += 1; play("point"); self.reset()
                if self.s1 >= 5:
                    return res(1, "PLAYER 1 IS HOCKEY KING !!")
                return None
            elif not mouth:
                pk[0] = SW - 46; pk[2] = -abs(pk[2]) * 0.92; play("tick")
        if pk[1] < 72: pk[1] = 72; pk[3] = abs(pk[3]) * 0.92; play("tick")
        if pk[1] > SH - 32: pk[1] = SH - 32; pk[3] = -abs(pk[3]) * 0.92; play("tick")
        for pl in (self.p1, self.p2):
            dx, dy = pk[0] - pl[0], pk[1] - pl[1]
            d = math.hypot(dx, dy)
            if d < 26 + 13 and d > 1e-6:
                nx, ny = dx / d, dy / d
                pk[0] = pl[0] + nx * 39
                pk[1] = pl[1] + ny * 39
                pk[2] += (pl[2] - pk[2]) * 0.7 + nx * 240
                pk[3] += (pl[3] - pk[3]) * 0.7 + ny * 240
                play("hit")
    def draw(self, t):
        screen.fill((228, 232, 238))
        pygame.draw.rect(screen, (250, 250, 252), (40, 66, SW - 80, SH - 100))
        pygame.draw.rect(screen, (140, 150, 170), (40, 66, SW - 80, SH - 100), 4)
        pygame.draw.line(screen, (200, 80, 80), (SW / 2, 66), (SW / 2, SH - 34), 3)
        pygame.draw.circle(screen, (200, 80, 80), (SW // 2, SH // 2 + 16), 50, 3)
        for x in (40, SW - 40):
            pygame.draw.rect(screen, (40, 40, 46),
                             (x - 6, SH // 2 - 70, 12, 140))
        for pl, col in ((self.p1, COL_P1), (self.p2, COL_P2)):
            pygame.draw.circle(screen, (20, 20, 20), (int(pl[0]), int(pl[1])), 27)
            pygame.draw.circle(screen, col, (int(pl[0]), int(pl[1])), 24)
            pygame.draw.circle(screen, WHITE, (int(pl[0]), int(pl[1])), 10, 3)
        pygame.draw.circle(screen, (30, 30, 34),
                           (int(self.puck[0]), int(self.puck[1])), 13)
        text(screen, "%d" % self.s1, 34, COL_P1, center=(SW / 2 - 70, 32))
        text(screen, "%d" % self.s2, 34, COL_P2, center=(SW / 2 + 70, 32))

@cart
class WhackPanic:
    NAME, BLURB = "WHACK PANIC", "WHACK MOLE. NOT BOMB. 30 SECOND."
    def __init__(self, mode):
        self.mode, self.bot = mode, mode == 1
        self.t = 0.0
        self.s = [0, 0]
        self.cur = [[1, 1], [2, 1]]
        self.holes = {}
        self.spawn = 0.0
        self.cool = [0.0, 0.0]
    def cellpos(self, cx, cy):
        return 160 + cx * 160, 130 + cy * 110
    def step(self, i1, i2, e1, e2, dt):
        self.t += dt
        self.spawn -= dt
        if self.spawn <= 0:
            self.spawn = max(0.35, 0.85 - self.t * 0.012)
            free = [(x, y) for x in range(4) for y in range(3)
                    if (x, y) not in self.holes]
            if free:
                kind = random.choices(("mole", "gold", "bomb"),
                                      weights=(70, 15, 15))[0]
                self.holes[random.choice(free)] = [kind, random.uniform(0.7, 1.2)]
        for c, v in list(self.holes.items()):
            v[1] -= dt
            if v[1] <= 0:
                del self.holes[c]
        if self.bot:
            self.cool[1] -= dt
            tgt = None
            moles = [c for c, v in self.holes.items() if v[0] != "bomb"]
            if moles:
                tgt = min(moles, key=lambda c: abs(c[0] - self.cur[1][0]) +
                          abs(c[1] - self.cur[1][1]))
            i2 = {"mx": 0, "my": 0}
            e2 = False
            if tgt and self.cool[1] <= 0:
                if tgt[0] != self.cur[1][0]:
                    i2["mx"] = 1 if tgt[0] > self.cur[1][0] else -1
                elif tgt[1] != self.cur[1][1]:
                    i2["my"] = 1 if tgt[1] > self.cur[1][1] else -1
                else:
                    e2 = random.random() < 0.35
                self.cool[1] = 0.12
        for idx, (inp, ed) in enumerate(((i1, e1), (i2, e2))):
            self.cool[idx] = self.cool[idx] - dt if idx == 0 else self.cool[idx]
            d = dir4(inp)
            key = (idx, "wd")
            if d != PREV.get(key):
                PREV[key] = d
                if d:
                    dx, dy = {"U": (0, -1), "D": (0, 1),
                              "L": (-1, 0), "R": (1, 0)}[d]
                    self.cur[idx][0] = clampv(self.cur[idx][0] + dx, 0, 3)
                    self.cur[idx][1] = clampv(self.cur[idx][1] + dy, 0, 2)
            if ed:
                c = tuple(self.cur[idx])
                v = self.holes.get(c)
                if v:
                    if v[0] == "bomb":
                        self.s[idx] -= 2
                        play("boom")
                    else:
                        self.s[idx] += 1 if v[0] == "mole" else 3
                        play("coin" if v[0] == "gold" else "hit")
                    del self.holes[c]
                else:
                    play("tick")
        if self.t >= 30:
            n2 = pname(2, self.mode)
            if self.s[0] == self.s[1]:
                return res(0, "EQUAL WHACK.", "THE MOLES ARE WINNER.")
            w = 1 if self.s[0] > self.s[1] else 2
            return res(w, pname(w, self.mode) + " IS WHACK KING !!")
    def draw(self, t):
        screen.fill((70, 110, 60))
        for y in range(3):
            for x in range(4):
                px, py = self.cellpos(x, y)
                pygame.draw.ellipse(screen, (40, 30, 22),
                                    (px - 52, py - 26, 104, 52))
                v = self.holes.get((x, y))
                if v:
                    kind = v[0]
                    col = {"mole": (150, 110, 80), "gold": (250, 210, 60),
                           "bomb": (40, 40, 46)}[kind]
                    pygame.draw.circle(screen, col, (px, py - 16), 22)
                    if kind == "bomb":
                        pygame.draw.line(screen, (250, 160, 60),
                                         (px, py - 38), (px + 8, py - 48), 3)
                    else:
                        pygame.draw.circle(screen, (30, 20, 15), (px - 8, py - 20), 3)
                        pygame.draw.circle(screen, (30, 20, 15), (px + 8, py - 20), 3)
        for idx, col in ((0, COL_P1), (1, COL_P2)):
            px, py = self.cellpos(*self.cur[idx])
            off = -6 if idx == 0 else 6
            pygame.draw.rect(screen, col, (px - 58 + off, py - 44, 116, 74), 4)
        text(screen, "P1 %d" % self.s[0], 24, COL_P1, topleft=(14, 8))
        text(screen, "%d %s" % (self.s[1], "CPU" if self.bot else "P2"), 24,
             COL_P2, topright=(SW - 14, 8))
        text(screen, "%d" % max(0, int(31 - self.t)), 24, WHITE,
             center=(SW / 2, 20))
@cart
class RunJumpMan:
    NAME, BLURB = "RUN JUMP MAN", "FIRE = JUMP. FIRST CRASH IS LOSER."
    def __init__(self, mode):
        self.mode, self.bot = mode, mode == 1
        self.t = 0.0
        self.spd = 240.0
        self.y = [0.0, 0.0]
        self.vy = [0.0, 0.0]
        self.alive = [True, True]
        self.obs = [[900.0], [1100.0]]
        self.dist = [0, 0]
    def lane_ground(self, idx):
        return 250 if idx == 0 else 458
    def step(self, i1, i2, e1, e2, dt):
        self.t += dt
        self.spd += 9 * dt
        if self.bot and self.alive[1]:
            nxt = min((o for o in self.obs[1] if o > 100), default=None)
            e2 = nxt is not None and nxt - 130 < self.spd * 0.42 and \
                 self.y[1] >= -2 and random.random() < 0.6
        for idx, ed in ((0, e1), (1, e2)):
            if not self.alive[idx]: continue
            g = 0.0
            if ed and self.y[idx] >= -2:
                self.vy[idx] = -430
                play("jump")
            self.vy[idx] += 1250 * dt
            self.y[idx] += self.vy[idx] * dt
            if self.y[idx] > 0:
                self.y[idx] = 0.0
                self.vy[idx] = 0.0
            for o in self.obs[idx][:]:
                o2 = o - self.spd * dt
                self.obs[idx][self.obs[idx].index(o)] = o2
                if o2 < -40:
                    self.obs[idx].remove(o2)
                    self.dist[idx] += 1
            if not self.obs[idx] or max(self.obs[idx]) < SW - random.randint(200, 420):
                self.obs[idx].append(SW + 60.0)
            for o in self.obs[idx]:
                if 96 < o < 150 and self.y[idx] > -34:
                    self.alive[idx] = False
                    play("boom")
        a1, a2 = self.alive
        n2 = pname(2, self.mode)
        if not a1 and not a2:
            return res(0, "DOUBLE CRASH !!", "RUNNING IS HARD.")
        if not a1: return res(2, n2 + " IS RUN KING !!",
                              "P1 CRASH AFTER %d HURDLE." % self.dist[0])
        if not a2: return res(1, "PLAYER 1 IS RUN KING !!",
                              "%s CRASH AFTER %d HURDLE." % (n2, self.dist[1]))
    def draw(self, t):
        screen.fill((40, 30, 56))
        for idx in (0, 1):
            g = self.lane_ground(idx)
            pygame.draw.rect(screen, (60, 46, 80), (0, g, SW, 8))
            col = COL_P1 if idx == 0 else COL_P2
            scroll = int(self.t * self.spd) % 40
            for x in range(-scroll, SW, 40):
                pygame.draw.rect(screen, (50, 38, 68), (x, g + 2, 20, 4))
            for o in self.obs[idx]:
                pygame.draw.rect(screen, (200, 90, 70),
                                 (int(o), g - 34, 26, 34))
                pygame.draw.rect(screen, (120, 50, 40),
                                 (int(o), g - 34, 26, 34), 3)
            if self.alive[idx]:
                py = g + int(self.y[idx])
                run = int(self.t * 12) % 2
                pygame.draw.rect(screen, (15, 15, 15), (110, py - 44, 24, 34),
                                 border_radius=6)
                pygame.draw.rect(screen, col, (112, py - 42, 20, 30),
                                 border_radius=5)
                pygame.draw.circle(screen, (212, 168, 138), (122, py - 52), 9)
                if self.y[idx] >= -2:
                    pygame.draw.line(screen, (15, 15, 15), (116, py - 10),
                                     (108 if run else 124, py), 4)
                    pygame.draw.line(screen, (15, 15, 15), (128, py - 10),
                                     (136 if run else 120, py), 4)
            text(screen, "P%d  %d HURDLE" % (idx + 1, self.dist[idx]), 18, col,
                 topleft=(12, 14 + idx * 218))
        text(screen, "SPEED %d" % int(self.spd), 16, GREY, topright=(SW - 12, 8))

@cart
class CannonDuel:
    NAME, BLURB = "CANNON DUEL", "ANGLE. POWER. WIND. ONE HIT IS ENOUGH."
    def __init__(self, mode):
        self.mode, self.bot = mode, mode == 1
        self.hm = []
        base = random.uniform(280, 330)
        for x in range(SW):
            self.hm.append(base + 60 * math.sin(x / 120.0 + 1.7)
                           + 34 * math.sin(x / 47.0))
        for x in range(60, 121):
            self.hm[x] = min(self.hm[x], self.hm[90])
        for x in range(SW - 121, SW - 60):
            self.hm[x] = min(self.hm[x], self.hm[SW - 90])
        self.cx = [90, SW - 90]
        self.ang = [45.0, 45.0]
        self.pow = [420.0, 420.0]
        self.turn = 0
        self.proj = None
        self.wind = random.uniform(-70, 70)
        self.msg = "PLAYER 1 TURN"
        self.bot_mem = None
        self.bot_t = 0.0
        self.trail = []
    def cy(self, i):
        return self.hm[self.cx[i]] - 10
    def step(self, i1, i2, e1, e2, dt):
        if self.proj:
            p = self.proj
            for _ in range(2):
                p[2] += self.wind * dt * 0.5
                p[3] += 420 * dt * 0.5
                p[0] += p[2] * dt * 0.5
                p[1] += p[3] * dt * 0.5
            self.trail.append((p[0], p[1]))
            if len(self.trail) > 40:
                self.trail.pop(0)
            xi = int(p[0])
            hit_ground = 0 <= xi < SW and p[1] >= self.hm[xi]
            off = p[0] < -80 or p[0] > SW + 80 or p[1] > SH + 60
            foe = 1 - self.turn
            if math.hypot(p[0] - self.cx[foe], p[1] - self.cy(foe)) < 26:
                play("boom")
                w = self.turn + 1
                return res(w, pname(w, self.mode) + " IS CANNON KING !!",
                           "DIRECT HIT. GLORIOUS.")
            if hit_ground or off:
                if hit_ground:
                    play("boom")
                    for x in range(max(0, xi - 22), min(SW, xi + 22)):
                        d = abs(x - xi)
                        self.hm[x] += (22 - d) * 0.8
                    if self.turn == (1 if self.bot else self.turn):
                        pass
                if self.bot and self.turn == 1:
                    self.bot_mem = p[0] - self.cx[0]
                elif self.bot and self.turn == 0:
                    pass
                self.proj = None
                self.turn = 1 - self.turn
                self.wind = random.uniform(-70, 70)
                self.msg = pname(self.turn + 1, self.mode) + " TURN"
                self.bot_t = 0.0
            return None
        idx = self.turn
        if self.bot and idx == 1:
            self.bot_t += dt
            if self.bot_mem is None:
                self.ang[1] = random.uniform(35, 60)
                self.pow[1] = random.uniform(380, 520)
            else:
                self.pow[1] = clampv(self.pow[1] + clampv(self.bot_mem * 0.55,
                                                          -80, 80), 220, 640)
                self.bot_mem = None if abs(self.bot_mem) < 40 else None
            if self.bot_t > 1.1:
                self.shoot(1)
            return None
        inp = i1 if idx == 0 else i2
        ed = e1 if idx == 0 else e2
        self.ang[idx] = clampv(self.ang[idx] - inp["my"] * 40 * dt, 12, 84)
        self.pow[idx] = clampv(self.pow[idx] + inp["mx"] * 180 *
                               (1 if idx == 0 else -1) * dt, 200, 660)
        if ed:
            self.shoot(idx)
    def shoot(self, idx):
        a = math.radians(self.ang[idx])
        d = 1 if idx == 0 else -1
        self.proj = [self.cx[idx] + d * 26.0, self.cy(idx) - 14,
                     math.cos(a) * self.pow[idx] * d,
                     -math.sin(a) * self.pow[idx]]
        self.trail = []
        play("hit")
    def draw(self, t):
        screen.fill((150, 110, 160))
        pygame.draw.circle(screen, (250, 230, 180), (620, 80), 34)
        pts = [(x, self.hm[x]) for x in range(0, SW, 4)] + [(SW, SH), (0, SH)]
        pygame.draw.polygon(screen, (70, 56, 46), pts)
        pygame.draw.lines(screen, (110, 160, 70), False,
                          [(x, self.hm[x] - 1) for x in range(0, SW, 4)], 4)
        for idx, col in ((0, COL_P1), (1, COL_P2)):
            x, y = self.cx[idx], self.cy(idx)
            a = math.radians(self.ang[idx])
            d = 1 if idx == 0 else -1
            pygame.draw.circle(screen, (25, 25, 25), (x, int(y)), 13)
            pygame.draw.circle(screen, col, (x, int(y)), 10)
            pygame.draw.line(screen, (25, 25, 25), (x, y - 4),
                             (x + math.cos(a) * 30 * d, y - 4 - math.sin(a) * 30), 7)
            if idx == self.turn and not self.proj:
                text(screen, "ANG %d  POW %d" % (int(self.ang[idx]),
                                                 int(self.pow[idx])),
                     16, col, center=(x + d * 60, y - 60))
        for i, (px, py) in enumerate(self.trail):
            if i % 3 == 0:
                pygame.draw.circle(screen, (240, 240, 240), (int(px), int(py)), 2)
        if self.proj:
            pygame.draw.circle(screen, (20, 20, 20),
                               (int(self.proj[0]), int(self.proj[1])), 6)
        wd = "->" if self.wind > 0 else "<-"
        text(screen, "WIND %s %d" % (wd, abs(int(self.wind))), 20, WHITE,
             center=(SW / 2, 22))
        text(screen, self.msg, 18, COL_GOLD, center=(SW / 2, 48))
        text(screen, "STICK = AIM/POWER   FIRE = SHOOT", 14, GREY,
             center=(SW / 2, SH - 14))

@cart
class MazeMuncher:
    NAME, BLURB = "MAZE MUNCHER", "EAT DOT. AVOID THE SPOOK. MOST DOT WIN."
    C = 30
    def __init__(self, mode):
        self.mode, self.bot = mode, mode == 1
        self.gw, self.gh = 25, 13
        self.walls = self.gen_maze()
        self.dots = set((x, y) for x in range(self.gw) for y in range(self.gh))
        self.p = [[0, 0, 0.0], [self.gw - 1, self.gh - 1, 0.0]]
        self.dots.discard((0, 0))
        self.dots.discard((self.gw - 1, self.gh - 1))
        self.sc = [1, 1]
        self.spook = [self.gw // 2, self.gh // 2, (1, 0)]
        self.t = 0.0
        self.acc = [0.0, 0.0]
        self.sacc = 0.0
        self.bfs_t = 0.0
        self.bpath = []
    def gen_maze(self):
        walls = {}
        for x in range(self.gw):
            for y in range(self.gh):
                walls[(x, y)] = {"U": True, "D": True, "L": True, "R": True}
        seen = {(0, 0)}
        stack = [(0, 0)]
        OPP = {"U": "D", "D": "U", "L": "R", "R": "L"}
        DELTA = {"U": (0, -1), "D": (0, 1), "L": (-1, 0), "R": (1, 0)}
        while stack:
            cx, cy = stack[-1]
            opts = []
            for d, (dx, dy) in DELTA.items():
                n = (cx + dx, cy + dy)
                if 0 <= n[0] < self.gw and 0 <= n[1] < self.gh and n not in seen:
                    opts.append((d, n))
            if not opts:
                stack.pop()
                continue
            d, n = random.choice(opts)
            walls[(cx, cy)][d] = False
            walls[n][OPP[d]] = False
            seen.add(n)
            stack.append(n)
        # knock some extra holes so it is a fair chase, not a corridor crawl
        for _ in range(40):
            cx = random.randrange(1, self.gw - 1)
            cy = random.randrange(1, self.gh - 1)
            d = random.choice("UDLR")
            dx, dy = DELTA[d]
            walls[(cx, cy)][d] = False
            walls[(cx + dx, cy + dy)][OPP[d]] = False
        return walls
    def can(self, x, y, d):
        return not self.walls[(x, y)][d]
    def neigh(self, c):
        DELTA = {"U": (0, -1), "D": (0, 1), "L": (-1, 0), "R": (1, 0)}
        for d, (dx, dy) in DELTA.items():
            if self.can(c[0], c[1], d):
                yield (c[0] + dx, c[1] + dy), d
    def bfs_step(self, start):
        if not self.dots:
            return None
        q = deque([start])
        par = {start: None}
        goal = None
        while q:
            c = q.popleft()
            if c in self.dots:
                goal = c
                break
            for n, d in self.neigh(c):
                if n not in par:
                    par[n] = c
                    q.append(n)
        if goal is None:
            return None
        path = []
        c = goal
        while par[c] is not None:
            path.append(c)
            c = par[c]
        path.reverse()
        return path
    def step(self, i1, i2, e1, e2, dt):
        self.t += dt
        DELTA = {"U": (0, -1), "D": (0, 1), "L": (-1, 0), "R": (1, 0)}
        moves = [dir4(i1), dir4(i2)]
        if self.bot:
            self.bfs_t -= dt
            if self.bfs_t <= 0 or not self.bpath:
                self.bfs_t = 0.25
                self.bpath = self.bfs_step((self.p[1][0], self.p[1][1])) or []
            if self.bpath:
                nx, ny = self.bpath[0]
                dx, dy = nx - self.p[1][0], ny - self.p[1][1]
                for d, (ddx, ddy) in DELTA.items():
                    if (ddx, ddy) == (dx, dy):
                        moves[1] = d
        for idx in (0, 1):
            self.acc[idx] -= dt
            if self.acc[idx] > 0 or self.p[idx][2] > 0:
                self.p[idx][2] = max(0.0, self.p[idx][2] - dt)
                continue
            d = moves[idx]
            if d and self.can(self.p[idx][0], self.p[idx][1], d):
                dx, dy = DELTA[d]
                self.p[idx][0] += dx
                self.p[idx][1] += dy
                self.acc[idx] = 0.12
                if self.bot and idx == 1 and self.bpath and \
                        (self.p[1][0], self.p[1][1]) == self.bpath[0]:
                    self.bpath.pop(0)
                c = (self.p[idx][0], self.p[idx][1])
                if c in self.dots:
                    self.dots.discard(c)
                    self.sc[idx] += 1
                    play("coin")
        self.sacc -= dt
        if self.sacc <= 0:
            self.sacc = 0.14
            sx, sy, sd = self.spook
            opts = [(n, d) for n, d in self.neigh((sx, sy))]
            fwd = [(n, d) for n, d in opts
                   if DELTA[d] != (-sd[0], -sd[1])]
            pick = random.choice(fwd if fwd else opts)
            self.spook = [pick[0][0], pick[0][1], DELTA[pick[1]]]
            for idx in (0, 1):
                if self.p[idx][0] == self.spook[0] and \
                        self.p[idx][1] == self.spook[1] and self.p[idx][2] <= 0:
                    drop = min(3, self.sc[idx] - 0)
                    self.sc[idx] = max(0, self.sc[idx] - 3)
                    self.p[idx][2] = 1.4
                    play("ouch")
                    for _ in range(drop):
                        empt = [(x, y) for x in range(self.gw)
                                for y in range(self.gh)
                                if (x, y) not in self.dots]
                        if empt:
                            self.dots.add(random.choice(empt))
        if not self.dots or self.t > 70:
            n2 = pname(2, self.mode)
            if self.sc[0] == self.sc[1]:
                return res(0, "EQUAL DOT.", "THE SPOOK IS WINNER.")
            w = 1 if self.sc[0] > self.sc[1] else 2
            return res(w, pname(w, self.mode) + " IS MUNCH KING !!",
                       "%d DOT CONSUMED." % max(self.sc))
    def draw(self, t):
        screen.fill((10, 10, 26))
        ox, oy = (SW - self.gw * self.C) // 2, 44
        for (x, y), w in self.walls.items():
            px, py = ox + x * self.C, oy + y * self.C
            if w["U"]: pygame.draw.line(screen, (60, 60, 140), (px, py),
                                        (px + self.C, py), 3)
            if w["L"]: pygame.draw.line(screen, (60, 60, 140), (px, py),
                                        (px, py + self.C), 3)
        pygame.draw.rect(screen, (60, 60, 140),
                         (ox, oy, self.gw * self.C, self.gh * self.C), 3)
        for (x, y) in self.dots:
            pygame.draw.circle(screen, (250, 220, 130),
                               (ox + x * self.C + 15, oy + y * self.C + 15), 3)
        for idx, col in ((0, COL_P1), (1, COL_P2)):
            px = ox + self.p[idx][0] * self.C + 15
            py = oy + self.p[idx][1] * self.C + 15
            if self.p[idx][2] > 0 and int(t * 10) % 2:
                continue
            pygame.draw.circle(screen, col, (px, py), 11)
            pygame.draw.circle(screen, (15, 15, 15), (px + 3, py - 3), 3)
        sx = ox + self.spook[0] * self.C + 15
        sy = oy + self.spook[1] * self.C + 15
        pygame.draw.circle(screen, (240, 240, 250), (sx, sy - 2), 11)
        pygame.draw.rect(screen, (240, 240, 250), (sx - 11, sy - 2, 22, 12))
        pygame.draw.circle(screen, (30, 30, 40), (sx - 4, sy - 4), 3)
        pygame.draw.circle(screen, (30, 30, 40), (sx + 4, sy - 4), 3)
        text(screen, "P1 %d" % self.sc[0], 20, COL_P1, topleft=(14, 8))
        text(screen, "%d %s" % (self.sc[1], "CPU" if self.bot else "P2"), 20,
             COL_P2, topright=(SW - 14, 8))
        text(screen, "%d" % max(0, int(71 - self.t)), 20, GREY,
             center=(SW / 2, 18))

@cart
class FrogRoad:
    NAME, BLURB = "FROG ROAD CROSS", "CROSS 3 TIME. THE TRAFFIC IS ETERNAL."
    LANES = [(392, 1, 120), (336, -1, 160), (280, 1, 200),
             (224, -1, 150), (168, 1, 230)]
    def __init__(self, mode):
        self.mode, self.bot = mode, mode == 1
        self.p = [[300.0, 448.0], [500.0, 448.0]]
        self.cross = [0, 0]
        self.cars = []
        for li, (ly, d, sp) in enumerate(self.LANES):
            for k in range(3):
                self.cars.append([random.uniform(0, SW), ly, d, sp + li * 3,
                                  random.randint(40, 66)])
        self.step_cd = [0.0, 0.0]
    def step(self, i1, i2, e1, e2, dt):
        for c in self.cars:
            c[0] += c[2] * c[3] * dt * 0.55
            if c[2] > 0 and c[0] > SW + 40: c[0] = -40
            if c[2] < 0 and c[0] < -40: c[0] = SW + 40
        if self.bot:
            i2 = {"mx": 0, "my": 0}
            px, py = self.p[1]
            def lane_risk(ly, x, horizon):
                for c in self.cars:
                    if abs(c[1] - ly) < 4:
                        fut = c[0] + c[2] * c[3] * 0.55 * horizon
                        if abs(c[0] - x) < c[4] / 2 + 30 or \
                                abs(fut - x) < c[4] / 2 + 26:
                            return c
                return None
            here = lane_risk(py, px, 0.45)
            up_ok = lane_risk(py - 56, px, 0.75) is None
            if here is not None:
                if up_ok and random.random() < 0.7:
                    i2["my"] = -1
                else:
                    away = 1 if here[0] < px else -1
                    i2["mx"] = away if random.random() < 0.8 else -away
            elif up_ok and random.random() < 0.55:
                i2["my"] = -1
            elif random.random() < 0.12:
                i2["mx"] = random.choice((-1, 1))
        for idx, inp in ((0, i1), (1, i2)):
            self.step_cd[idx] = max(0.0, self.step_cd[idx] - dt)
            d = dir4(inp)
            key = (idx, "fr")
            if d != PREV.get(key):
                PREV[key] = d
                if d and self.step_cd[idx] <= 0:
                    dx, dy = {"U": (0, -56), "D": (0, 56),
                              "L": (-56, 0), "R": (56, 0)}[d]
                    self.p[idx][0] = clampv(self.p[idx][0] + dx, 44, SW - 44)
                    self.p[idx][1] = clampv(self.p[idx][1] + dy, 112, 448)
                    self.step_cd[idx] = 0.09
                    play("tick")
            px, py = self.p[idx]
            for c in self.cars:
                if abs(c[1] + 0 - (py - 0)) < 22 and abs(c[0] - px) < c[4] / 2 + 16:
                    self.p[idx] = [300.0 if idx == 0 else 500.0, 448.0]
                    play("ouch")
                    break
            if self.p[idx][1] <= 112:
                self.cross[idx] += 1
                self.p[idx] = [300.0 if idx == 0 else 500.0, 448.0]
                play("point")
                if self.cross[idx] >= 3:
                    w = idx + 1
                    return res(w, pname(w, self.mode) + " IS FROG KING !!",
                               "THE ROAD IS DEFEATED.")
    def draw(self, t):
        screen.fill((60, 60, 66))
        pygame.draw.rect(screen, (86, 130, 70), (0, 420, SW, 60))
        pygame.draw.rect(screen, (86, 130, 70), (0, 84, SW, 56))
        text(screen, "GOAL", 22, (240, 240, 200), center=(SW / 2, 112))
        for ly, d, sp in self.LANES:
            for x in range(0, SW, 60):
                pygame.draw.rect(screen, (200, 200, 200), (x, ly + 27, 30, 4))
        for c in self.cars:
            col = (220, 90, 70) if c[2] > 0 else (90, 160, 220)
            pygame.draw.rect(screen, (20, 20, 20),
                             (int(c[0] - c[4] / 2) - 2, int(c[1]) - 14, c[4] + 4, 30),
                             border_radius=6)
            pygame.draw.rect(screen, col,
                             (int(c[0] - c[4] / 2), int(c[1]) - 12, c[4], 26),
                             border_radius=6)
        for idx, col in ((0, COL_P1), (1, COL_P2)):
            px, py = int(self.p[idx][0]), int(self.p[idx][1])
            pygame.draw.circle(screen, (30, 90, 40), (px, py), 15)
            pygame.draw.circle(screen, (60, 160, 70), (px, py), 12)
            pygame.draw.circle(screen, col, (px, py - 10), 5)
            pygame.draw.circle(screen, (15, 15, 15), (px - 4, py - 4), 2)
            pygame.draw.circle(screen, (15, 15, 15), (px + 4, py - 4), 2)
        text(screen, "P1 %d/3" % self.cross[0], 20, COL_P1, topleft=(14, 8))
        text(screen, "%d/3 %s" % (self.cross[1], "CPU" if self.bot else "P2"),
             20, COL_P2, topright=(SW - 14, 8))

@cart
class TowerStack:
    NAME, BLURB = "TOWER OF STACK", "FIRE = DROP BLOCK. TALLEST TOWER WIN."
    def __init__(self, mode):
        self.mode, self.bot = mode, mode == 1
        self.f = []
        for side in (0, 1):
            ox = 60 + side * 400
            self.f.append({"ox": ox, "stack": [[ox + 90.0, 170.0]],
                           "x": ox + 20.0, "w": 150.0, "v": 200.0,
                           "h": 1, "done": False})
        self.endt = 0.0
    def step(self, i1, i2, e1, e2, dt):
        eds = [e1, e2]
        for idx in (0, 1):
            f = self.f[idx]
            if f["done"]: continue
            base_x, base_w = f["stack"][-1]
            if idx == 1 and self.bot:
                tol = max(6.0, 26.0 - f["h"] * 1.4)
                eds[1] = abs(f["x"] - base_x) < tol and random.random() < 0.5
            f["x"] += f["v"] * dt
            if f["x"] < f["ox"] - 20: f["x"] = f["ox"] - 20; f["v"] = abs(f["v"])
            if f["x"] > f["ox"] + 300 - f["w"] + 20:
                f["x"] = f["ox"] + 300 - f["w"] + 20
                f["v"] = -abs(f["v"])
            if eds[idx]:
                left = max(f["x"], base_x)
                right = min(f["x"] + f["w"], base_x + base_w)
                nw = right - left
                if nw <= 6:
                    f["done"] = True
                    play("shame")
                else:
                    f["stack"].append([left, nw])
                    f["w"] = nw
                    f["h"] += 1
                    f["v"] = (abs(f["v"]) + 14) * (1 if f["v"] > 0 else -1)
                    f["x"] = f["ox"] - 10.0 if f["v"] > 0 else f["ox"] + 290.0
                    play("hit")
                    if f["h"] >= 16:
                        f["done"] = True
        if all(f["done"] for f in self.f):
            self.endt += dt
            if self.endt > 1.2:
                h1, h2 = self.f[0]["h"], self.f[1]["h"]
                n2 = pname(2, self.mode)
                if h1 == h2:
                    return res(0, "EQUAL TOWER.", "THE ARCHITECT IS UNDECIDED.")
                w = 1 if h1 > h2 else 2
                return res(w, pname(w, self.mode) + " IS TOWER KING !!",
                           "%d FLOOR OF GLORY." % max(h1, h2))
    def draw(self, t):
        screen.fill((26, 30, 50))
        for idx in (0, 1):
            f = self.f[idx]
            col = COL_P1 if idx == 0 else COL_P2
            pygame.draw.rect(screen, (46, 52, 84), (f["ox"] - 30, 40, 360, 420), 2)
            pygame.draw.rect(screen, (70, 60, 50), (f["ox"] - 30, 440, 360, 20))
            base_y = 440
            for j, (bx, bw) in enumerate(f["stack"]):
                y = base_y - (j + 1) * 18
                c = tuple(min(255, v + j * 4) for v in col)
                pygame.draw.rect(screen, c, (int(bx), y, int(bw), 16))
                pygame.draw.rect(screen, (15, 15, 20), (int(bx), y, int(bw), 16), 2)
            if not f["done"]:
                y = base_y - (f["h"] + 1) * 18
                pygame.draw.rect(screen, WHITE, (int(f["x"]), y, int(f["w"]), 16), 2)
            text(screen, "%d FLOOR" % f["h"], 20, col,
                 center=(f["ox"] + 150, 24))
@cart
class ShootGallery:
    NAME, BLURB = "SHOOT GALLERY", "AIM AND FIRE. DUCK 1. BOTTLE 2. STAR 5."
    def __init__(self, mode):
        self.mode, self.bot = mode, mode == 1
        self.t = 0.0
        self.s = [0, 0]
        self.ret = [[300.0, 240.0], [500.0, 240.0]]
        self.cool = [0.0, 0.0]
        self.tg = []
        self.spawn = 0.0
    def step(self, i1, i2, e1, e2, dt):
        self.t += dt
        self.spawn -= dt
        if self.spawn <= 0:
            self.spawn = random.uniform(0.4, 0.9)
            kind = random.choices(("duck", "bottle", "star"),
                                  weights=(60, 28, 12))[0]
            row = random.choice((150, 240, 330))
            d = 1 if random.random() < 0.5 else -1
            sp = {"duck": 130, "bottle": 90, "star": 260}[kind]
            self.tg.append([(-30.0 if d > 0 else SW + 30.0), float(row),
                            sp * d, kind])
        if self.bot:
            tgt = None
            best = 1e9
            for g in self.tg:
                score = {"duck": 1, "bottle": 2, "star": 5}[g[3]]
                d = math.hypot(g[0] - self.ret[1][0], g[1] - self.ret[1][1])
                v = d / score
                if v < best:
                    best, tgt = v, g
            i2 = {"mx": 0, "my": 0}
            e2 = False
            if tgt:
                lead = tgt[0] + tgt[2] * 0.15
                dx, dy = lead - self.ret[1][0], tgt[1] - self.ret[1][1]
                dd = math.hypot(dx, dy) or 1
                i2 = {"mx": dx / dd * 0.92, "my": dy / dd * 0.92}
                e2 = dd < 26 and self.cool[1] <= 0 and random.random() < 0.5
        for idx, (inp, ed) in enumerate(((i1, e1), (i2, e2))):
            self.ret[idx][0] = clampv(self.ret[idx][0] + inp["mx"] * 340 * dt,
                                      30, SW - 30)
            self.ret[idx][1] = clampv(self.ret[idx][1] + inp["my"] * 340 * dt,
                                      110, 380)
            self.cool[idx] = max(0.0, self.cool[idx] - dt)
            if ed and self.cool[idx] <= 0:
                self.cool[idx] = 0.4
                play("hit")
                hit = None
                for g in self.tg:
                    if math.hypot(g[0] - self.ret[idx][0],
                                  g[1] - self.ret[idx][1]) < 26:
                        hit = g
                        break
                if hit:
                    self.tg.remove(hit)
                    self.s[idx] += {"duck": 1, "bottle": 2, "star": 5}[hit[3]]
                    play("coin")
        for g in self.tg[:]:
            g[0] += g[2] * dt
            if g[0] < -60 or g[0] > SW + 60:
                self.tg.remove(g)
        if self.t >= 30:
            n2 = pname(2, self.mode)
            if self.s[0] == self.s[1]:
                return res(0, "EQUAL SHOOT.", "THE DUCKS SURVIVE.")
            w = 1 if self.s[0] > self.s[1] else 2
            return res(w, pname(w, self.mode) + " IS SHOOT KING !!",
                       "%d POINT OF ACCURACY." % max(self.s))
    def draw(self, t):
        screen.fill((44, 26, 30))
        for row in (150, 240, 330):
            pygame.draw.rect(screen, (66, 42, 40), (0, row + 20, SW, 12))
        for g in self.tg:
            x, y = int(g[0]), int(g[1])
            if g[3] == "duck":
                pygame.draw.ellipse(screen, (230, 200, 70), (x - 16, y - 10, 32, 20))
                hx = x + (12 if g[2] > 0 else -12)
                pygame.draw.circle(screen, (230, 200, 70), (hx, y - 12), 7)
                pygame.draw.polygon(screen, (240, 130, 60),
                                    [(hx + (6 if g[2] > 0 else -6), y - 12),
                                     (hx + (14 if g[2] > 0 else -14), y - 10),
                                     (hx + (6 if g[2] > 0 else -6), y - 8)])
            elif g[3] == "bottle":
                pygame.draw.rect(screen, (110, 200, 140), (x - 7, y - 16, 14, 30),
                                 border_radius=4)
                pygame.draw.rect(screen, (110, 200, 140), (x - 3, y - 24, 6, 10))
            else:
                for k in range(5):
                    a = t * 4 + k * 2.513
                    pygame.draw.line(screen, (250, 220, 80), (x, y),
                                     (x + math.cos(a) * 14, y + math.sin(a) * 14), 3)
        for idx, col in ((0, COL_P1), (1, COL_P2)):
            x, y = int(self.ret[idx][0]), int(self.ret[idx][1])
            pygame.draw.circle(screen, col, (x, y), 16, 3)
            pygame.draw.line(screen, col, (x - 22, y), (x + 22, y), 2)
            pygame.draw.line(screen, col, (x, y - 22), (x, y + 22), 2)
        text(screen, "P1 %d" % self.s[0], 22, COL_P1, topleft=(14, 8))
        text(screen, "%d %s" % (self.s[1], "CPU" if self.bot else "P2"), 22,
             COL_P2, topright=(SW - 14, 8))
        text(screen, "%d" % max(0, int(31 - self.t)), 24, WHITE,
             center=(SW / 2, 20))

@cart
class BombTag:
    NAME, BLURB = "BOMB TAG PANIC", "TOUCH HIM = PASS BOMB. BOOM = LOSE. TO 2."
    def __init__(self, mode):
        self.mode, self.bot = mode, mode == 1
        self.s = [0, 0]
        self.round_reset()
    def round_reset(self):
        self.p = [[220.0, 240.0, 0.0, 0.0], [580.0, 240.0, 0.0, 0.0]]
        self.holder = random.randint(0, 1)
        self.fuse = random.uniform(6, 10)
        self.nopass = 0.0
        self.freeze = 1.0
    def step(self, i1, i2, e1, e2, dt):
        if self.freeze > 0:
            self.freeze -= dt
            return None
        if self.bot:
            me, foe = self.p[1], self.p[0]
            if self.holder == 1:
                dx, dy = foe[0] - me[0], foe[1] - me[1]
            else:
                dx, dy = me[0] - foe[0], me[1] - foe[1]
                dx += math.cos(pygame.time.get_ticks() * 0.004) * 120
                dy += math.sin(pygame.time.get_ticks() * 0.0032) * 120
                if me[0] < 90: dx = abs(dx)
                if me[0] > SW - 90: dx = -abs(dx)
                if me[1] < 90: dy = abs(dy)
                if me[1] > SH - 90: dy = -abs(dy)
            nx, ny = norm(dx, dy)
            i2 = {"mx": nx * 0.97, "my": ny * 0.97}
        for pl, inp in ((self.p[0], i1), (self.p[1], i2)):
            pl[2] += (inp["mx"] * 300 - pl[2]) * min(1, 8 * dt)
            pl[3] += (inp["my"] * 300 - pl[3]) * min(1, 8 * dt)
            pl[0] = clampv(pl[0] + pl[2] * dt, 40, SW - 40)
            pl[1] = clampv(pl[1] + pl[3] * dt, 60, SH - 40)
        self.nopass = max(0.0, self.nopass - dt)
        d = math.hypot(self.p[0][0] - self.p[1][0], self.p[0][1] - self.p[1][1])
        if d < 40 and self.nopass <= 0:
            self.holder = 1 - self.holder
            self.nopass = 0.6
            play("hit")
        self.fuse -= dt
        if self.fuse <= 0:
            play("boom")
            loser = self.holder
            w = 2 - loser
            if loser == 0: self.s[1] += 1
            else: self.s[0] += 1
            if self.s[0] >= 2:
                return res(1, "PLAYER 1 IS TAG KING !!",
                           pname(2, self.mode) + " IS EXPLODE.")
            if self.s[1] >= 2:
                return res(2, pname(2, self.mode) + " IS TAG KING !!",
                           "PLAYER 1 IS EXPLODE.")
            self.round_reset()
    def draw(self, t):
        screen.fill((36, 26, 26))
        pygame.draw.rect(screen, (60, 44, 40), (30, 50, SW - 60, SH - 80), 4)
        urgency = self.fuse < 3
        for idx, col in ((0, COL_P1), (1, COL_P2)):
            pl = self.p[idx]
            pygame.draw.circle(screen, (15, 15, 15), (int(pl[0]), int(pl[1])), 17)
            pygame.draw.circle(screen, col, (int(pl[0]), int(pl[1])), 14)
            pygame.draw.circle(screen, (212, 168, 138),
                               (int(pl[0]), int(pl[1]) - 4), 6)
            if self.holder == idx:
                bx, by = int(pl[0]), int(pl[1]) - 34
                pygame.draw.circle(screen, (30, 30, 34), (bx, by), 12)
                sput = 3 + (3 if int(t * (14 if urgency else 6)) % 2 else 0)
                pygame.draw.line(screen, (250, 170, 60), (bx + 4, by - 10),
                                 (bx + 10, by - 16), 3)
                pygame.draw.circle(screen, (250, 220, 90), (bx + 11, by - 17),
                                   sput)
        text(screen, "P1 %d" % self.s[0], 24, COL_P1, topleft=(14, 8))
        text(screen, "%d %s" % (self.s[1], "CPU" if self.bot else "P2"), 24,
             COL_P2, topright=(SW - 14, 8))
        if urgency and int(t * 8) % 2:
            text(screen, "!! SOON !!", 30, (240, 80, 60), center=(SW / 2, 24))
        if self.freeze > 0:
            hold = pname(self.holder + 1, self.mode)
            text(screen, hold + " HAS THE BOMB.", 26, COL_GOLD,
                 center=(SW / 2, SH / 2))

@cart
class PenaltyKing:
    NAME, BLURB = "PENALTY KING", "5 KICK EACH. GUESS AND GLORY."
    def __init__(self, mode):
        self.mode, self.bot = mode, mode == 1
        self.g = [0, 0]
        self.kick_no = 0
        self.kicker = 0
        self.phase = "choose"
        self.pt = 0.0
        self.pick = [None, None]
        self.result = ""
        self.ballpos = (SW / 2, 400)
        self.divex = 0
    def zone_of(self, inp):
        if inp["mx"] < -0.45: return "L"
        if inp["mx"] > 0.45: return "R"
        return "C"
    def step(self, i1, i2, e1, e2, dt):
        self.pt += dt
        keeper = 1 - self.kicker
        if self.phase == "choose":
            for idx, inp in ((0, i1), (1, i2)):
                if idx == 1 and self.bot:
                    continue
                self.pick[idx] = self.zone_of(inp)
            if self.bot:
                self.pick[1] = random.choice("LCR")
            if self.pt > 2.2:
                kz = self.pick[self.kicker] or "C"
                gz = self.pick[keeper] or "C"
                goal = kz != gz
                if goal:
                    self.g[self.kicker] += 1
                    self.result = "G O A L !!"
                    play("point")
                else:
                    self.result = "SAVED !! SHAME !!"
                    play("ouch")
                x = {"L": SW / 2 - 140, "C": SW / 2, "R": SW / 2 + 140}[kz]
                self.ballpos = (x, 190 if goal else 230)
                self.divex = {"L": -140, "C": 0, "R": 140}[gz]
                self.phase = "show"
                self.pt = 0.0
        elif self.phase == "show":
            if self.pt > 1.6:
                self.kick_no += 1
                self.kicker = 1 - self.kicker
                self.phase = "choose"
                self.pt = 0.0
                self.pick = [None, None]
                self.ballpos = (SW / 2, 400)
                self.divex = 0
                if self.kick_no >= 10:
                    if self.g[0] == self.g[1]:
                        self.kick_no = 8   # sudden death: keep alternating
                        if random.random() < 0.02:
                            pass
                    else:
                        w = 1 if self.g[0] > self.g[1] else 2
                        return res(w, pname(w, self.mode) + " IS PENALTY KING !!",
                                   "FINAL SCORE %d - %d." % (self.g[0], self.g[1]))
    def draw(self, t):
        screen.fill((40, 96, 46))
        pygame.draw.rect(screen, (36, 86, 42), (0, 0, SW, 150))
        pygame.draw.rect(screen, WHITE, (SW / 2 - 220, 120, 440, 130), 5)
        for x in range(int(SW / 2 - 216), int(SW / 2 + 216), 16):
            pygame.draw.line(screen, (200, 200, 210), (x, 124), (x, 246), 1)
        keeper = 1 - self.kicker
        kcol = COL_P1 if self.kicker == 0 else COL_P2
        gcol = COL_P1 if keeper == 0 else COL_P2
        gx = SW / 2 + (self.divex if self.phase == "show" else 0)
        pygame.draw.rect(screen, (15, 15, 15), (int(gx) - 12, 176, 24, 60),
                         border_radius=6)
        pygame.draw.rect(screen, gcol, (int(gx) - 10, 178, 20, 56),
                         border_radius=6)
        pygame.draw.circle(screen, (212, 168, 138), (int(gx), 168), 10)
        kx, ky = SW / 2, 430
        pygame.draw.rect(screen, (15, 15, 15), (int(kx) - 13, ky - 40, 26, 42),
                         border_radius=6)
        pygame.draw.rect(screen, kcol, (int(kx) - 11, ky - 38, 22, 38),
                         border_radius=6)
        pygame.draw.circle(screen, (212, 168, 138), (int(kx), ky - 48), 10)
        bx, by = self.ballpos
        pygame.draw.circle(screen, WHITE, (int(bx), int(by)), 9)
        pygame.draw.circle(screen, (20, 20, 20), (int(bx), int(by)), 9, 2)
        if self.phase == "choose":
            text(screen, pname(self.kicker + 1, self.mode) + " KICK.  " +
                 pname(keeper + 1, self.mode) + " DIVE.", 20, WHITE,
                 center=(SW / 2, 30))
            text(screen, "HOLD STICK L / C / R ... SECRETLY !!", 18, COL_GOLD,
                 center=(SW / 2, 60))
            text(screen, "%0.1f" % max(0, 2.2 - self.pt), 24, GREY,
                 center=(SW / 2, 92))
        else:
            text(screen, self.result, 40,
                 COL_GOLD if "GOAL" in self.result else (230, 90, 80),
                 center=(SW / 2, 60))
        text(screen, "%d - %d" % (self.g[0], self.g[1]), 30, WHITE,
             center=(SW / 2, 300))
        text(screen, "KICK %d OF 10" % min(10, self.kick_no + 1), 16, GREY,
             center=(SW / 2, 335))

# =============================================================================
#  CARTRIDGE MENU + SHELL
# =============================================================================
assert len(GAMES) == 20, "CARTRIDGE FRAUD: %d games" % len(GAMES)

def draw_menu(sel, t):
    screen.fill((12, 10, 24))
    for i in range(SW // 8):
        c = [(200, 60, 60), (220, 160, 40), (210, 210, 60), (70, 190, 80),
             (70, 130, 220), (150, 80, 210)][(i + int(t * 10)) % 6]
        pygame.draw.rect(screen, c, (i * 8, 0, 8, 6))
        pygame.draw.rect(screen, c, (i * 8, SH - 6, 8, 6))
    text(screen, "SUPER 20 IN 1", 46, COL_GOLD, center=(SW / 2, 36))
    text(screen, "FUN COLLECTION EXTREME", 16, WHITE, center=(SW / 2, 68))
    for i, g in enumerate(GAMES):
        col_i, row = divmod(i, 10)
        x = 60 + col_i * 380
        y = 96 + row * 30
        hot = i == sel
        if hot:
            pygame.draw.rect(screen, (40, 34, 70), (x - 12, y - 4, 356, 26),
                             border_radius=6)
        text(screen, "%02d %s" % (i + 1, g.NAME), 18,
             COL_GOLD if hot else GREY, topleft=(x, y))
    pygame.draw.rect(screen, (30, 26, 52), (40, 402, SW - 80, 30),
                     border_radius=8)
    text(screen, GAMES[sel].BLURB, 16, WHITE, center=(SW / 2, 417))
    text(screen, "FIRE = SELECT      ALL GAME IS DIFFERENT. NO REPEAT. TRUST.",
         13, GREY, center=(SW / 2, 444))
    text(screen, "(c) 199X KINGDOMCOM LTD * A GAME KING EXCLUSIVE * "
         "LICENSED BY NOBODY", 12, (110, 105, 130), center=(SW / 2, 464))

def draw_modebox(g, msel):
    ov = pygame.Surface((SW, SH))
    ov.set_alpha(170)
    ov.fill((6, 6, 12))
    screen.blit(ov, (0, 0))
    pygame.draw.rect(screen, (26, 22, 48), (SW / 2 - 220, 150, 440, 180),
                     border_radius=12)
    pygame.draw.rect(screen, COL_GOLD, (SW / 2 - 220, 150, 440, 180), 3,
                     border_radius=12)
    text(screen, g.NAME, 26, COL_GOLD, center=(SW / 2, 184))
    for i, lab in enumerate(("1 PLAYER  (VS CPU)", "2 PLAYER")):
        c = WHITE if msel == i else GREY
        pre = "> " if msel == i else "  "
        text(screen, pre + lab, 22, c, center=(SW / 2, 236 + i * 40))

def main():
    state = "menu"
    sel = 0
    msel = 0
    navt = 0.0
    game = None
    result = None
    splash_t = 0.0
    paused = False
    frames = 0
    fps_acc = 0.0
    qh = {1: 0.0, 2: 0.0}
    at_idx = 0
    at_frames = 0
    at_report = []
    at_rng_t = 0
    at_inp = {"mx": 0.0, "my": 0.0, "fire": False, "start": False}

    running = True
    while running:
        if AUTOTEST:
            dt = 1 / 60.0
        else:
            dt = min(clock.tick(60) / 1000.0, 0.05)
        frames += 1
        fps_acc += dt
        for ev in pygame.event.get():
            if ev.type == pygame.QUIT:
                running = False
            elif ev.type == pygame.KEYDOWN and ev.key == pygame.K_ESCAPE:
                running = False
            elif ev.type in (pygame.JOYDEVICEADDED, pygame.JOYDEVICEREMOVED):
                scan_pads()

        keys = pygame.key.get_pressed()
        i1 = read_input(1, keys)
        i2 = read_input(2, keys)

        if AUTOTEST and state == "game":
            at_rng_t += 1
            if at_rng_t % 7 == 0:
                at_inp["mx"] = random.choice((-1, -1, 0, 1, 1)) * 0.9
                at_inp["my"] = random.choice((-1, -1, 0, 1, 1)) * 0.9
            at_inp["fire"] = (at_rng_t % 9) < 2
            i1 = dict(at_inp)

        f1 = edge(1, "fire", i1["fire"]); s1 = edge(1, "start", i1["start"])
        f2 = edge(2, "fire", i2["fire"]); s2 = edge(2, "start", i2["start"])

        for pid, inp in ((1, i1), (2, i2)):
            if inp["start"] and inp["fire"]:
                qh[pid] += dt
                if qh[pid] > 1.2:
                    if state == "game":
                        state = "menu"
                        game = None
                        qh[pid] = -9
                        play("ui")
                    else:
                        running = False
            else:
                qh[pid] = 0.0

        if state == "menu":
            navt = max(0.0, navt - dt)
            dy = 0
            dx = 0
            for inp in (i1, i2):
                if inp["my"] < -0.5: dy = -1
                if inp["my"] > 0.5: dy = 1
                if inp["mx"] < -0.5: dx = -1
                if inp["mx"] > 0.5: dx = 1
            if (dy or dx) and navt <= 0:
                navt = 0.16
                if dy:
                    sel = (sel + dy) % 20
                if dx:
                    sel = (sel + dx * 10) % 20
                play("ui")
            if f1 or f2:
                state = "mode"
                msel = 0
                play("pick")
            if AUTOTEST:
                sel = at_idx
                game = GAMES[at_idx](1)
                state = "game"
                at_frames = 0
                paused = False
            draw_menu(sel, fps_acc)

        elif state == "mode":
            navt = max(0.0, navt - dt)
            dy = 0
            for inp in (i1, i2):
                if abs(inp["my"]) > 0.5:
                    dy = 1
            if dy and navt <= 0:
                navt = 0.22
                msel = 1 - msel
                play("ui")
            draw_menu(sel, fps_acc)
            draw_modebox(GAMES[sel], msel)
            if f1 or f2:
                game = GAMES[sel](msel + 1)
                state = "game"
                paused = False
                play("go")

        elif state == "game":
            if (s1 or s2) and not AUTOTEST:
                paused = not paused
                play("ui")
            if not paused:
                r = game.step(i1, i2, f1, f2, dt)
                if r:
                    result = r
                    state = "splash"
                    splash_t = 0.0
                    play("win" if r["w"] else "shame")
            game.draw(fps_acc)
            if paused:
                ov = pygame.Surface((SW, SH))
                ov.set_alpha(150)
                ov.fill((6, 6, 12))
                screen.blit(ov, (0, 0))
                text(screen, "PAUSE !!", 40, COL_GOLD, center=(SW / 2, SH / 2))

        elif state == "splash":
            splash_t += dt
            game.draw(fps_acc)
            ov = pygame.Surface((SW, SH))
            ov.set_alpha(170)
            ov.fill((6, 6, 12))
            screen.blit(ov, (0, 0))
            text(screen, result["l1"], 40, wcol(result["w"]),
                 center=(SW / 2, 210))
            if result["l2"]:
                text(screen, result["l2"], 22, WHITE, center=(SW / 2, 268))
            if splash_t > 2.6:
                state = "menu"
                game = None

        if SHOWFPS and fps_acc > 0:
            text(screen, "%d FPS" % int(frames / max(fps_acc, 1e-6)), 14,
                 (120, 250, 120), topleft=(6, SH - 20))
        pygame.display.flip()

        if AUTOTEST and state in ("game", "splash"):
            at_frames += 1
            if state == "splash":
                at_report.append((GAMES[at_idx].NAME, result["l1"], at_frames))
                if at_idx in (3, 13, 14):
                    pygame.image.save(screen,
                                      "/home/claude/cart_%02d.png" % (at_idx + 1))
                at_idx += 1
                state = "menu"
                game = None
                if at_idx >= 20:
                    done = sum(1 for _, l1, _ in at_report if l1 != "TIMEOUT")
                    print("AUTOTEST COMPLETE — %d/20 resolved, %d timeout" %
                          (done, 20 - done))
                    for nm, l1, fr in at_report:
                        print("  %-16s %5d frames  %s" % (nm, fr, l1))
                    running = False
            elif at_frames > 5200:
                at_report.append((GAMES[at_idx].NAME, "TIMEOUT", at_frames))
                at_idx += 1
                state = "menu"
                game = None
                if at_idx >= 20:
                    done = sum(1 for _, l1, _ in at_report if l1 != "TIMEOUT")
                    print("AUTOTEST COMPLETE — %d/20 resolved, %d timeout" %
                          (done, 20 - done))
                    for nm, l1, fr in at_report:
                        print("  %-16s %5d frames  %s" % (nm, fr, l1))
                    running = False

    pygame.quit()

if __name__ == "__main__":
    main()
