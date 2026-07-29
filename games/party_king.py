#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
===============================================================================
  PARTY KING : FESTIVAL OF FUN 5
  A GAME KING exclusive   (c) 199X KINGDOMCOM LTD.  ALL RIGHT RESERVED
  "THE PARTY IS MANDATORY !!"
===============================================================================

Five two-player minigames in a best-of series. First to 3 crowns is PARTY KING.
Shared screen, for the Game King (Raspberry Pi, 800x480). Pure pygame.

THE FIVE FESTIVAL EVENTS:
  1. ROPE OF WAR ........ mash FIRE. pull the rope. shame the loser.
  2. QUICK DRAW KING .... wait for signal, FIRE first. early fire = disgrace.
  3. SKY IS FALLING ..... blocks fall. do not be under block.
  4. COIN RUSH .......... 20 seconds. most coin is winner.
  5. SUMO PUSH .......... push him from circle. FIRE = dash. circle shrinks.

NEEDS:   python3 -m pip install pygame
RUN:     python3 party_king.py               (fullscreen - console mode)
         python3 party_king.py --windowed    (bench testing)

PADS:    8BitDo pads in X-INPUT mode (power on with START+X).
           Left stick / d-pad ..... move
           A / B / R1 / R2 ........ FIRE (mash, draw, dash)
           START .................. confirm / pause
           START + FIRE held ...... exit to Game King menu

KEYBOARD:  P1 = WASD + SPACE          P2 = arrows + RSHIFT

SELF-TEST:  GK_AUTOTEST=1 python3 party_king.py --windowed
===============================================================================
"""

import math, os, sys, random, array

try:
    import pygame
except ImportError:
    sys.exit("pygame missing — run:  python3 -m pip install pygame")

SW, SH   = 800, 480
COL_P1   = (235, 122, 40)
COL_P2   = (72, 132, 235)
COL_GOLD = (222, 178, 44)
WIN_SERIES = 3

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
pygame.display.set_caption("PARTY KING — KINGDOMCOM")
if not WINDOWED:
    pygame.mouse.set_visible(False)
clock = pygame.time.Clock()

AUDIO = False
SND = {}
try:
    if pygame.mixer.get_init():
        AUDIO = True
        pygame.mixer.set_num_channels(12)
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
        SND["ui"]      = _tone(600, 600, 0.05, 0.3)
        SND["whistle"] = _tone(1500, 1500, 0.25, 0.4)
        SND["point"]   = _tone(523, 1046, 0.3, 0.45)
        SND["lose"]    = _tone(300, 90, 0.4, 0.45, "saw")
        SND["coin"]    = _tone(900, 1400, 0.08, 0.35)
        SND["crash"]   = _noise(0.25, 0.6)
        SND["dash"]    = _noise(0.12, 0.4)
        SND["champ"]   = _tone(523, 784, 0.6, 0.5)
        SND["tick"]    = _tone(440, 440, 0.06, 0.3)
    except pygame.error:
        AUDIO = False

def play(k):
    if AUDIO and k in SND:
        SND[k].play()

_FC = {}
def font(sz):
    if sz not in _FC:
        try:
            _FC[sz] = pygame.font.SysFont("dejavusansmono,dejavusans,freesans", sz, bold=True)
        except Exception:
            _FC[sz] = pygame.font.Font(None, int(sz * 1.3))
    return _FC[sz]

def text(dst, s, sz, col, center=None, topleft=None, shadow=(0, 0, 0)):
    img = font(sz).render(s, True, col)
    r = img.get_rect()
    if center: r.center = center
    if topleft: r.topleft = topleft
    if shadow:
        dst.blit(font(sz).render(s, True, shadow), (r.x + 2, r.y + 2))
    dst.blit(img, r)
    return r

# ----------------------------------------------------------------- pads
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
    return {"mx": max(-1, min(1, mx)), "my": max(-1, min(1, my)),
            "fire": fire, "start": start}

PREV = {}
def edge(pid, key, val):
    k = (pid, key)
    p = PREV.get(k, False)
    PREV[k] = val
    return val and not p

def draw_guy(dst, x, y, col, size=1.0, squash=0.0, dead=False):
    """A festival citizen. Simple, proud, disposable."""
    s = size
    bodycol = (90, 90, 100) if dead else col
    pygame.draw.rect(dst, (15, 15, 15),
                     (x - 11 * s, y - 9 * s + squash, 22 * s, 26 * s - squash),
                     border_radius=int(6 * s))
    pygame.draw.rect(dst, bodycol,
                     (x - 9 * s, y - 7 * s + squash, 18 * s, 22 * s - squash),
                     border_radius=int(5 * s))
    pygame.draw.circle(dst, (15, 15, 15), (int(x), int(y - 16 * s + squash)), int(9 * s))
    pygame.draw.circle(dst, (212, 168, 138), (int(x), int(y - 16 * s + squash)), int(7 * s))
    if dead:
        text(dst, "x x", int(10 * s), (40, 40, 40),
             center=(x, y - 17 * s + squash), shadow=None)

# ================================================================= minigames
class RopeWar:
    NAME = "ROPE OF WAR"
    DESC = "MASH FIRE !! PULL HIM TO YOUR SIDE !!"
    def __init__(self, bot):
        self.bot = bot
        self.knot = SW / 2
        self.t = 0.0
        self.limit = 15.0
        self.bt = 0.0
        self.p1s = self.p2s = 0.0   # squash anim

    def bot_edge(self, dt):
        self.bt -= dt
        if self.bt <= 0:
            self.bt = random.gauss(0.115, 0.02)
            return True
        return False

    def step(self, i1, i2, e1, e2, dt):
        self.t += dt
        if self.bot:
            e2 = self.bot_edge(dt)
        if e1:
            self.knot -= 13
            self.p1s = 0.18
            play("tick")
        if e2:
            self.knot += 13
            self.p2s = 0.18
            play("tick")
        self.p1s = max(0.0, self.p1s - dt)
        self.p2s = max(0.0, self.p2s - dt)
        if self.knot < SW / 2 - 230: return 1
        if self.knot > SW / 2 + 230: return 2
        if self.t > self.limit:
            if abs(self.knot - SW / 2) < 6: return 0
            return 1 if self.knot < SW / 2 else 2
        return None

    def draw(self, t):
        screen.fill((30, 24, 40))
        pygame.draw.rect(screen, (60, 120, 60), (0, 330, SW, 150))
        pygame.draw.rect(screen, (150, 40, 40), (0, 330, 130, 150))
        pygame.draw.rect(screen, (40, 60, 150), (SW - 130, 330, 130, 150))
        pygame.draw.line(screen, (110, 80, 50), (120, 320), (SW - 120, 320), 6)
        kx = int(self.knot)
        pygame.draw.rect(screen, (240, 240, 240), (kx - 4, 300, 8, 40))
        pygame.draw.line(screen, (240, 240, 60), (SW // 2, 290), (SW // 2, 350), 2)
        draw_guy(screen, 150, 300, COL_P1, 1.6, squash=int(self.p1s * 40))
        draw_guy(screen, SW - 150, 300, COL_P2, 1.6, squash=int(self.p2s * 40))
        text(screen, "MASH !!", 30, COL_GOLD, center=(SW // 2, 90))
        text(screen, "%d" % max(0, int(self.limit - self.t + 1)), 24,
             (240, 240, 240), center=(SW // 2, 140))

class QuickDraw:
    NAME = "QUICK DRAW KING"
    DESC = "FIRE AFTER SIGNAL ONLY !! EARLY FIRE = DISGRACE !!"
    def __init__(self, bot):
        self.bot = bot
        self.t = 0.0
        self.signal = random.uniform(1.6, 4.2)
        self.go = False
        self.bot_react = None
        self.bot_false = random.random() < 0.08
        self.bot_false_t = random.uniform(0.8, self.signal - 0.2) if self.bot_false else None
        self.result_delay = 0.0
        self.msg = ""

    def step(self, i1, i2, e1, e2, dt):
        self.t += dt
        if self.bot:
            e2 = False
            if not self.go and self.bot_false and self.t >= self.bot_false_t:
                e2 = True
                self.bot_false = False
            if self.go:
                if self.bot_react is None:
                    self.bot_react = self.t + random.gauss(0.31, 0.07)
                elif self.t >= self.bot_react:
                    e2 = True
        if not self.go:
            if e1 and e2: return 0
            if e1:
                self.msg = "P1 FALSE START !!"
                play("lose")
                return 2
            if e2:
                self.msg = "P2 FALSE START !!"
                play("lose")
                return 1
            if self.t >= self.signal:
                self.go = True
                play("whistle")
        else:
            if e1 and e2: return 0
            if e1: return 1
            if e2: return 2
        return None

    def draw(self, t):
        screen.fill((216, 160, 90) if not self.go else (250, 240, 200))
        pygame.draw.circle(screen, (250, 220, 120), (SW // 2, 100), 46)
        pygame.draw.rect(screen, (170, 120, 66), (0, 360, SW, 120))
        draw_guy(screen, 200, 330, COL_P1, 2.0)
        draw_guy(screen, SW - 200, 330, COL_P2, 2.0)
        if self.go:
            text(screen, "F I R E !!", 78, (220, 40, 30), center=(SW // 2, 200))
        else:
            text(screen, "WAIT" + "." * (1 + int(self.t * 2) % 3), 40,
                 (90, 60, 30), center=(SW // 2, 200))

class SkyFall:
    NAME = "SKY IS FALLING"
    DESC = "DODGE !! DO NOT BE UNDER BLOCK !!"
    GROUND = 420
    def __init__(self, bot):
        self.bot = bot
        self.t = 0.0
        self.x1, self.x2 = 250.0, 550.0
        self.d1 = self.d2 = False
        self.blocks = []
        self.spawn = 0.5

    def step(self, i1, i2, e1, e2, dt):
        self.t += dt
        rate = max(0.22, 0.62 - self.t * 0.02)
        fall = 220 + self.t * 12
        self.spawn -= dt
        if self.spawn <= 0:
            self.spawn = rate
            w = random.randint(28, 54)
            self.blocks.append([random.uniform(30, SW - 30 - w), -60.0, w])
        if self.bot:
            danger = None
            best = 1e9
            for b in self.blocks:
                bx, by, w = b
                if by < self.GROUND - 30 and bx - 26 < self.x2 < bx + w + 26:
                    if self.GROUND - by < best:
                        best = self.GROUND - by
                        danger = b
            mx2 = 0.0
            if danger and best < 260 and random.random() < 0.9:
                bx, by, w = danger
                mx2 = -1.0 if self.x2 > bx + w / 2 else 1.0
            elif abs(self.x2 - 550) > 40:
                mx2 = -0.4 if self.x2 > 550 else 0.4
            i2 = {"mx": mx2}
        for pl, inp in ((1, i1), (2, i2)):
            dead = self.d1 if pl == 1 else self.d2
            if dead: continue
            x = self.x1 if pl == 1 else self.x2
            x += inp["mx"] * 270 * dt
            x = max(24, min(SW - 24, x))
            if pl == 1: self.x1 = x
            else: self.x2 = x
        for b in self.blocks[:]:
            b[1] += fall * dt
            bx, by, w = b
            if by + w >= self.GROUND - 26:
                for pl in (1, 2):
                    dead = self.d1 if pl == 1 else self.d2
                    x = self.x1 if pl == 1 else self.x2
                    if not dead and bx - 12 < x < bx + w + 12 and by + w > self.GROUND - 34:
                        if pl == 1: self.d1 = True
                        else: self.d2 = True
                        play("crash")
            if by > self.GROUND - 4:
                self.blocks.remove(b)
        if self.d1 and self.d2: return 0
        if self.d1: return 2
        if self.d2: return 1
        return None

    def draw(self, t):
        screen.fill((110, 150, 210))
        pygame.draw.rect(screen, (90, 130, 190), (0, 0, SW, 120))
        pygame.draw.rect(screen, (86, 130, 70), (0, self.GROUND, SW, SH - self.GROUND))
        for bx, by, w in self.blocks:
            pygame.draw.rect(screen, (30, 30, 30), (int(bx) - 2, int(by) - 2, w + 4, w + 4))
            pygame.draw.rect(screen, (170, 90, 60), (int(bx), int(by), w, w))
        draw_guy(screen, self.x1, self.GROUND - 18, COL_P1, 1.2, dead=self.d1)
        draw_guy(screen, self.x2, self.GROUND - 18, COL_P2, 1.2, dead=self.d2)
        text(screen, "%d" % int(self.t), 22, (250, 250, 250), topleft=(SW // 2 - 10, 12))

class CoinRush:
    NAME = "COIN RUSH"
    DESC = "20 SECOND !! MOST COIN IS WINNER !!"
    def __init__(self, bot):
        self.bot = bot
        self.t = 0.0
        self.p1 = [200.0, 260.0]
        self.p2 = [600.0, 260.0]
        self.c1 = self.c2 = 0
        self.coins = []
        self.spawn = 0.0

    def step(self, i1, i2, e1, e2, dt):
        self.t += dt
        self.spawn -= dt
        if self.spawn <= 0 and len(self.coins) < 6:
            self.spawn = 0.55
            self.coins.append([random.uniform(60, SW - 60),
                               random.uniform(110, SH - 60)])
        if self.bot:
            mx = my = 0.0
            if self.coins:
                cx, cy = min(self.coins,
                             key=lambda c: (c[0] - self.p2[0]) ** 2 + (c[1] - self.p2[1]) ** 2)
                dx, dy = cx - self.p2[0], cy - self.p2[1]
                d = math.hypot(dx, dy) or 1
                mx, my = dx / d * 0.92, dy / d * 0.92
            i2 = {"mx": mx, "my": my}
        for pl, inp in ((self.p1, i1), (self.p2, i2)):
            pl[0] = max(30, min(SW - 30, pl[0] + inp["mx"] * 260 * dt))
            pl[1] = max(100, min(SH - 30, pl[1] + inp["my"] * 260 * dt))
        for c in self.coins[:]:
            if math.hypot(c[0] - self.p1[0], c[1] - self.p1[1]) < 26:
                self.c1 += 1
                self.coins.remove(c)
                play("coin")
            elif math.hypot(c[0] - self.p2[0], c[1] - self.p2[1]) < 26:
                self.c2 += 1
                self.coins.remove(c)
                play("coin")
        if self.t >= 20.0:
            if self.c1 == self.c2: return 0
            return 1 if self.c1 > self.c2 else 2
        return None

    def draw(self, t):
        screen.fill((44, 36, 62))
        for gy in range(100, SH, 48):
            pygame.draw.line(screen, (52, 44, 72), (0, gy), (SW, gy))
        for gx in range(0, SW, 48):
            pygame.draw.line(screen, (52, 44, 72), (gx, 100), (gx, SH))
        for cx, cy in self.coins:
            pygame.draw.circle(screen, (140, 100, 10), (int(cx), int(cy) + 2), 11)
            pygame.draw.circle(screen, (250, 210, 60), (int(cx), int(cy)), 11)
            pygame.draw.circle(screen, (255, 240, 150), (int(cx) - 3, int(cy) - 3), 4)
        draw_guy(screen, self.p1[0], self.p1[1], COL_P1, 1.2)
        draw_guy(screen, self.p2[0], self.p2[1], COL_P2, 1.2)
        text(screen, "P1 %d" % self.c1, 26, COL_P1, topleft=(16, 10))
        r = font(26).render("P2 %d" % self.c2, True, COL_P2)
        screen.blit(r, (SW - r.get_width() - 16, 10))
        text(screen, "%d" % max(0, int(20 - self.t + 1)), 30, COL_GOLD,
             center=(SW // 2, 26))

class SumoPush:
    NAME = "SUMO PUSH"
    DESC = "PUSH HIM FROM CIRCLE !! FIRE = DASH !!"
    CEN = (SW // 2, 268)
    def __init__(self, bot):
        self.bot = bot
        self.t = 0.0
        self.r = 190.0
        self.p1 = [self.CEN[0] - 90.0, float(self.CEN[1]), 0.0, 0.0, 0.0]
        self.p2 = [self.CEN[0] + 90.0, float(self.CEN[1]), 0.0, 0.0, 0.0]

    def step(self, i1, i2, e1, e2, dt):
        self.t += dt
        if self.t > 5:
            self.r = max(70.0, self.r - 7 * dt)
        if self.bot:
            dx, dy = self.p1[0] - self.p2[0], self.p1[1] - self.p2[1]
            d = math.hypot(dx, dy) or 1
            cx, cy = self.CEN[0] - self.p2[0], self.CEN[1] - self.p2[1]
            cd = math.hypot(cx, cy)
            if (self.r - cd) < 55:               # too near edge: run inward
                mx, my = cx / (cd or 1), cy / (cd or 1)
                e2 = False
            else:
                mx, my = dx / d, dy / d
                p1_edge = self.r - math.hypot(self.p1[0] - self.CEN[0],
                                              self.p1[1] - self.CEN[1])
                e2 = self.p2[4] <= 0 and d < 130 and p1_edge < 90 \
                     and random.random() < 0.05
            i2 = {"mx": mx * 0.95, "my": my * 0.95, "fire": False}
        for pl, inp, ed in ((self.p1, i1, e1), (self.p2, i2, e2)):
            pl[4] = max(0.0, pl[4] - dt)
            ax, ay = inp["mx"], inp["my"]
            pl[2] += ax * 900 * dt
            pl[3] += ay * 900 * dt
            if ed and pl[4] <= 0 and (ax or ay):
                al = math.hypot(ax, ay) or 1
                pl[2] += ax / al * 430
                pl[3] += ay / al * 430
                pl[4] = 1.2
                play("dash")
            pl[2] -= pl[2] * min(1, 3.2 * dt)
            pl[3] -= pl[3] * min(1, 3.2 * dt)
            pl[0] += pl[2] * dt
            pl[1] += pl[3] * dt
        # collision: equal mass elastic swap along normal
        dx, dy = self.p2[0] - self.p1[0], self.p2[1] - self.p1[1]
        d = math.hypot(dx, dy)
        if 1e-6 < d < 44:
            nx, ny = dx / d, dy / d
            overlap = 44 - d
            self.p1[0] -= nx * overlap / 2; self.p1[1] -= ny * overlap / 2
            self.p2[0] += nx * overlap / 2; self.p2[1] += ny * overlap / 2
            v1n = self.p1[2] * nx + self.p1[3] * ny
            v2n = self.p2[2] * nx + self.p2[3] * ny
            self.p1[2] += (v2n - v1n) * nx; self.p1[3] += (v2n - v1n) * ny
            self.p2[2] += (v1n - v2n) * nx; self.p2[3] += (v1n - v2n) * ny
            play("crash")
        o1 = math.hypot(self.p1[0] - self.CEN[0], self.p1[1] - self.CEN[1]) > self.r
        o2 = math.hypot(self.p2[0] - self.CEN[0], self.p2[1] - self.CEN[1]) > self.r
        if o1 and o2: return 0
        if o1: return 2
        if o2: return 1
        return None

    def draw(self, t):
        screen.fill((26, 22, 36))
        pygame.draw.circle(screen, (10, 8, 16), self.CEN, int(self.r) + 14)
        pygame.draw.circle(screen, (196, 168, 120), self.CEN, int(self.r))
        pygame.draw.circle(screen, (160, 60, 50), self.CEN, int(self.r), 6)
        pygame.draw.circle(screen, (170, 140, 95), self.CEN, int(self.r * 0.4), 3)
        for pl, col in ((self.p1, COL_P1), (self.p2, COL_P2)):
            draw_guy(screen, pl[0], pl[1], col, 1.5)
            if pl[4] > 0:
                pygame.draw.circle(screen, (240, 240, 240),
                                   (int(pl[0]), int(pl[1])), 30, 2)
        if self.t < 5:
            text(screen, "CIRCLE SHRINK SOON !!", 20, (220, 200, 160),
                 center=(SW // 2, 40))

MG_POOL = [RopeWar, QuickDraw, SkyFall, CoinRush, SumoPush]

# ----------------------------------------------------------------- screens
def draw_crowns(y, s1, s2):
    for i in range(WIN_SERIES):
        c = COL_GOLD if i < s1 else (60, 60, 70)
        pygame.draw.polygon(screen, c, [(90 + i * 40, y + 18), (90 + i * 40, y),
                                        (98 + i * 40, y + 10), (106 + i * 40, y),
                                        (114 + i * 40, y + 10), (122 + i * 40, y),
                                        (122 + i * 40, y + 18)])
    for i in range(WIN_SERIES):
        c = COL_GOLD if i < s2 else (60, 60, 70)
        x0 = SW - 122 - i * 40
        pygame.draw.polygon(screen, c, [(x0, y + 18), (x0, y), (x0 + 8, y + 10),
                                        (x0 + 16, y), (x0 + 24, y + 10),
                                        (x0 + 32, y), (x0 + 32, y + 18)])

def draw_title(t, menusel):
    screen.fill((26, 14, 34))
    for i in range(8):
        a = t * 0.8 + i * 0.785
        pygame.draw.circle(screen, (40 + i * 4, 22, 50),
                           (int(SW / 2 + math.cos(a) * 330),
                            int(240 + math.sin(a) * 180)), 26)
    text(screen, "PARTY KING", 68, COL_GOLD, center=(SW // 2, 84))
    text(screen, "FESTIVAL OF FUN 5", 26, (220, 220, 230), center=(SW // 2, 140))
    if int(t * 1.6) % 2:
        text(screen, "THE PARTY IS MANDATORY !!", 17, (230, 100, 90),
             center=(SW // 2, 180))
    items = ["1 PLAYER  (VS CPU GUEST)", "2 PLAYER  (MAN VS MAN)"]
    for i, it in enumerate(items):
        c = COL_GOLD if i == menusel else (150, 150, 160)
        pre = "> " if i == menusel else "  "
        text(screen, pre + it, 24, c, center=(SW // 2, 252 + i * 44))
    if len(PADS) < 2:
        text(screen, "PAD 2 NOT FOUND — P2 = ARROW KEYS", 14,
             (140, 130, 150), center=(SW // 2, 360))
    text(screen, "FIRE OR START = BEGIN FESTIVAL", 16, (220, 220, 220),
         center=(SW // 2, 398))
    text(screen, "(c) 199X KINGDOMCOM LTD. ALL RIGHT RESERVED", 13,
         (120, 110, 130), center=(SW // 2, 444))
    text(screen, "A GAME KING EXCLUSIVE  *  LICENSED BY NOBODY", 13,
         (120, 110, 130), center=(SW // 2, 462))

# ----------------------------------------------------------------- main
def main():
    state = "title"
    menusel = 0
    navt = 0.0
    mode = 1
    t_state = 0.0
    s1 = s2 = 0
    game_no = 0
    pool = []
    mg = None
    winner = None
    ready1 = ready2 = False
    paused = False
    frames = 0
    fps_acc = 0.0
    qh = {1: 0.0, 2: 0.0}
    at_games = []

    def next_pool():
        p = MG_POOL[:]
        random.shuffle(p)
        return p

    def begin_series(m):
        nonlocal s1, s2, game_no, pool, mode
        mode = m
        s1 = s2 = 0
        game_no = 0
        pool = next_pool()

    def begin_card():
        nonlocal state, mg, ready1, ready2, t_state, game_no, pool
        if not pool:
            pool = next_pool()
        cls = pool.pop(0)
        mg = cls(bot=(mode == 1))
        game_no += 1
        ready1 = ready2 = False
        state = "card"
        t_state = 0.0

    running = True
    while running:
        dt = min(clock.tick(60) / 1000.0, 0.05)
        t_state += dt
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

        if AUTOTEST and state == "game" and mg:
            nm = type(mg).__name__
            fr = frames % 2 == 0
            if nm == "RopeWar":
                i1 = {"mx": 0, "my": 0, "fire": fr, "start": False}
            elif nm == "QuickDraw":
                i1 = {"mx": 0, "my": 0, "fire": mg.go and t_state > 0.05, "start": False}
            elif nm == "SkyFall":
                i1 = {"mx": math.sin(t_state * 3), "my": 0, "fire": False, "start": False}
            elif nm == "CoinRush":
                tgt = mg.coins[0] if mg.coins else (400, 300)
                dx, dy = tgt[0] - mg.p1[0], tgt[1] - mg.p1[1]
                d = math.hypot(dx, dy) or 1
                i1 = {"mx": dx / d, "my": dy / d, "fire": False, "start": False}
            elif nm == "SumoPush":
                dx, dy = mg.p2[0] - mg.p1[0], mg.p2[1] - mg.p1[1]
                d = math.hypot(dx, dy) or 1
                i1 = {"mx": dx / d, "my": dy / d, "fire": frames % 40 == 0, "start": False}

        f1 = edge(1, "fire", i1["fire"]); st1 = edge(1, "start", i1["start"])
        f2 = edge(2, "fire", i2["fire"]); st2 = edge(2, "start", i2["start"])

        for pid, inp in ((1, i1), (2, i2)):
            if inp["start"] and inp["fire"]:
                qh[pid] += dt
                if qh[pid] > 1.2:
                    running = False
            else:
                qh[pid] = 0.0

        if state == "title":
            navt = max(0.0, navt - dt)
            nav = 0
            for inp in (i1, i2):
                if abs(inp["my"]) > 0.5: nav = 1
            if keys[pygame.K_UP] or keys[pygame.K_DOWN]: nav = 1
            if nav and navt <= 0:
                menusel = (menusel + 1) % 2
                navt = 0.25
                play("ui")
            if f1 or f2 or st1 or st2 or (AUTOTEST and frames == 20):
                begin_series(menusel + 1 if not AUTOTEST else 1)
                begin_card()
            else:
                draw_title(t_state, menusel)

        elif state == "card":
            if f1: ready1 = True
            if mode == 1:
                if t_state > 0.9: ready2 = True
            elif f2:
                ready2 = True
            if AUTOTEST and t_state > 0.3:
                ready1 = ready2 = True
            screen.fill((20, 14, 30))
            text(screen, "MINIGAME %d" % game_no, 24, (200, 200, 210),
                 center=(SW // 2, 90))
            text(screen, mg.NAME, 52, COL_GOLD, center=(SW // 2, 160))
            text(screen, mg.DESC, 20, (230, 230, 230), center=(SW // 2, 230))
            draw_crowns(300, s1, s2)
            text(screen, "P1 %s" % ("READY !!" if ready1 else "PRESS FIRE"), 20,
                 COL_P1 if ready1 else (150, 150, 160), center=(SW // 4, 380))
            text(screen, "P2 %s" % ("READY !!" if ready2 else "PRESS FIRE"), 20,
                 COL_P2 if ready2 else (150, 150, 160), center=(3 * SW // 4, 380))
            if ready1 and ready2:
                state = "game"
                t_state = 0.0
                play("whistle")

        elif state == "game":
            if st1 or st2:
                paused = not paused
                play("ui")
            if not paused:
                winner_now = mg.step(i1, i2, f1, f2, dt)
                if winner_now is not None:
                    winner = winner_now
                    if AUTOTEST:
                        at_games.append((type(mg).__name__, winner))
                    if winner == 1: s1 += 1
                    if winner == 2: s2 += 1
                    play("point" if winner else "lose")
                    state = "result"
                    t_state = 0.0
            mg.draw(t_state)
            if paused:
                text(screen, "PAUSE !!", 40, COL_GOLD, center=(SW // 2, SH // 2))

        elif state == "result":
            mg.draw(99)
            ov = pygame.Surface((SW, SH))
            ov.set_alpha(160)
            ov.fill((10, 8, 16))
            screen.blit(ov, (0, 0))
            if winner == 0:
                text(screen, "NOBODY TAKE POINT !!", 40, (200, 200, 210),
                     center=(SW // 2, 190))
                text(screen, "SHAME FOR ALL.", 24, (170, 170, 180),
                     center=(SW // 2, 250))
            else:
                nm = "PLAYER 1" if winner == 1 else \
                     ("CPU GUEST" if mode == 1 else "PLAYER 2")
                col = COL_P1 if winner == 1 else COL_P2
                text(screen, nm + " TAKE THE POINT !!", 38, col,
                     center=(SW // 2, 190))
            draw_crowns(280, s1, s2)
            if t_state > 2.2:
                if s1 >= WIN_SERIES or s2 >= WIN_SERIES:
                    state = "champ"
                    t_state = 0.0
                    play("champ")
                else:
                    begin_card()

        elif state == "champ":
            screen.fill((12, 8, 20))
            wname = "PLAYER 1" if s1 > s2 else \
                    ("CPU GUEST" if mode == 1 else "PLAYER 2")
            wcol = COL_P1 if s1 > s2 else COL_P2
            text(screen, wname + " IS PARTY KING !!", 44, wcol,
                 center=(SW // 2, 130))
            if int(t_state * 2) % 2:
                text(screen, "CONGRATURATION !!", 40, COL_GOLD,
                     center=(SW // 2, 200))
            text(screen, "YOUR PARTY IS SUPREME.", 22, (220, 220, 230),
                 center=(SW // 2, 258))
            draw_crowns(300, s1, s2)
            text(screen, "FIRE = NEW FESTIVAL      START = TITLE", 18,
                 (200, 200, 210), center=(SW // 2, 396))
            if f1 or f2:
                begin_series(mode)
                begin_card()
            elif st1 or st2:
                state = "title"
                t_state = 0.0

        if SHOWFPS and fps_acc > 0:
            text(screen, "%d FPS" % int(frames / max(fps_acc, 1e-6)), 14,
                 (120, 250, 120), topleft=(6, SH - 20))
        pygame.display.flip()

        if AUTOTEST:
            if frames == 200:
                pygame.image.save(screen, "/home/claude/party_game.png")
            if state == "champ" and len(at_games) >= WIN_SERIES:
                print("AUTOTEST OK frames=%d avg_fps=%.1f games=%s score=%d-%d"
                      % (frames, frames / fps_acc, at_games, s1, s2))
                running = False
            if frames >= 6000:
                print("AUTOTEST TIMEOUT games=%s score=%d-%d state=%s"
                      % (at_games, s1, s2, state))
                running = False

    pygame.quit()

if __name__ == "__main__":
    main()
