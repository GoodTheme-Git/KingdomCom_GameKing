#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
===============================================================================
  STRIKE OF DUTY : KINGDOM WARFARE
  A GAME KING exclusive   (c) 199X KINGDOMCOM LTD.  ALL RIGHT RESERVED
  "TWO MAN ENTER. ONE MAN IS WINNER."
===============================================================================

Splitscreen raycast deathmatch for the Game King (Raspberry Pi, 800x480 7").
Pure pygame, single file, no other deps.

NEEDS:   python3 -m pip install pygame
RUN:     python3 strike_of_duty.py               (fullscreen - console mode)
         python3 strike_of_duty.py --windowed    (bench testing)
         python3 strike_of_duty.py --fps         (show framerate)

PADS:    Put both 8BitDo pads (Pro 2 / SN30 Pro) in X-INPUT mode:
         power on with START+X held. Pad 1 -> Player 1, Pad 2 -> Player 2.

           Left stick ......... move / strafe
           Right stick ........ turn
           R2 / R1 / A / B .... fire
           START .............. confirm / pause / rematch
           SELECT+START ....... exit to Game King menu

KEYBOARD FALLBACK:
           P1:  W/S forward,  A/D strafe,  Q/E turn,  SPACE fire, RETURN start
           P2:  arrows move/turn,  RSHIFT fire,  RCTRL start

TUNING:  On a Pi 3, drop RAYS to 132 and RH to 176 below. Pi 4/5 run stock.

SELF-TEST:  SOD_AUTOTEST=1 python3 strike_of_duty.py --windowed
            (runs a scripted match for ~10s and prints avg fps)
===============================================================================
"""

import math, os, sys, time, random, array

try:
    import pygame
except ImportError:
    sys.exit("pygame missing — run:  python3 -m pip install pygame")

# ----------------------------------------------------------------- constants
SW, SH     = 800, 480          # Game King panel resolution
RAYS, RH   = 200, 240          # internal 3D resolution per eye (Pi3: 132x176)
VW, VH     = SW // 2, SH       # each player's half of the screen
FOVP       = 0.66              # camera plane length (~66 deg fov)
MOVSPD     = 3.1               # tiles / second
TURNSPD    = 3.3               # radians / second
FIRE_COOL  = 0.26
DAMAGE     = 34
RESPAWN_T  = 2.2
INVULN_T   = 1.3
WIN_SCORE  = 5
FOG        = 13.0
MAXDEPTH   = 30.0

COL_P1     = (235, 122, 40)    # player 1 orange
COL_P2     = (72, 132, 235)    # player 2 blue
COL_GOLD   = (222, 178, 44)

AUTOTEST   = bool(os.environ.get("SOD_AUTOTEST"))
WINDOWED   = "--windowed" in sys.argv or AUTOTEST
SHOWFPS    = "--fps" in sys.argv

# ----------------------------------------------------------------- the arena
MAP_STR = [
    "####################",
    "#1....#......#....2#",
    "#.GG..#..BB..#..GG.#",
    "#.GG...............#",
    "#......B....B......#",
    "####...B....B...####",
    "#..................#",
    "#..B....####....B..#",
    "#..B....####....B..#",
    "#..................#",
    "####...B....B...####",
    "#......B....B......#",
    "#.GG...............#",
    "#.GG..#..BB..#..GG.#",
    "#1....#......#....2#",
    "####################",
]
assert all(len(r) == len(MAP_STR[0]) for r in MAP_STR), "map rows uneven"
MW, MH = len(MAP_STR[0]), len(MAP_STR)

WALLCOL = {"#": (152, 58, 48), "B": (58, 84, 148), "G": (196, 152, 44)}

GRID   = [[0] * MW for _ in range(MH)]
SPAWNS = {1: [], 2: []}
for y, row in enumerate(MAP_STR):
    for x, c in enumerate(row):
        if c in "12":
            SPAWNS[int(c)].append((x + 0.5, y + 0.5))
        elif c != ".":
            GRID[y][x] = c

# ----------------------------------------------------------------- helpers
def wrap(a):
    return (a + math.pi) % (2 * math.pi) - math.pi

def solid(x, y):
    ix, iy = int(x), int(y)
    if 0 <= ix < MW and 0 <= iy < MH:
        return GRID[iy][ix] != 0
    return True

def can_stand(x, y, r=0.23):
    return not (solid(x - r, y - r) or solid(x + r, y - r)
                or solid(x - r, y + r) or solid(x + r, y + r))

def dda(px, py, rdx, rdy):
    """Cast one ray. Returns (dist, tile, side). With a unit ray the distance
    is euclidean; with dir+plane rays it is the fisheye-corrected perp dist."""
    mx, my = int(px), int(py)
    ddx = abs(1.0 / rdx) if rdx else 1e30
    ddy = abs(1.0 / rdy) if rdy else 1e30
    if rdx < 0: stx, sdx = -1, (px - mx) * ddx
    else:       stx, sdx = 1, (mx + 1.0 - px) * ddx
    if rdy < 0: sty, sdy = -1, (py - my) * ddy
    else:       sty, sdy = 1, (my + 1.0 - py) * ddy
    side = 0
    for _ in range(64):
        if sdx < sdy:
            sdx += ddx; mx += stx; side = 0
        else:
            sdy += ddy; my += sty; side = 1
        if mx < 0 or my < 0 or mx >= MW or my >= MH:
            return MAXDEPTH, "#", side
        t = GRID[my][mx]
        if t:
            d = (sdx - ddx) if side == 0 else (sdy - ddy)
            return (d if d > 1e-4 else 1e-4), t, side
    return MAXDEPTH, "#", side

# ----------------------------------------------------------------- init video
pygame.mixer.pre_init(22050, -16, 1, 256)
pygame.init()
flags = 0 if WINDOWED else pygame.FULLSCREEN | pygame.SCALED
try:
    screen = pygame.display.set_mode((SW, SH), flags)
except pygame.error:
    screen = pygame.display.set_mode((SW, SH))
pygame.display.set_caption("STRIKE OF DUTY — KINGDOMCOM")
if not WINDOWED:
    pygame.mouse.set_visible(False)
clock = pygame.time.Clock()

# ----------------------------------------------------------------- init audio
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
        env = (1.0 - i / n)
        v = int(32000 * vol * env * s)
        buf.append(max(-32767, min(32767, v)))
    return pygame.mixer.Sound(buffer=buf.tobytes())

def _noise(dur, vol=0.6, thump=True):
    n = int(22050 * dur)
    buf = array.array("h")
    v = 0.0
    ph = 0.0
    for i in range(n):
        v = 0.55 * v + 0.45 * random.uniform(-1, 1)
        env = (1.0 - i / n) ** 2
        s = v * env
        if thump and i < 700:
            ph += 90.0 / 22050.0
            s += (1.0 if (ph % 1.0) < 0.5 else -1.0) * 0.6 * (1 - i / 700)
        val = int(30000 * vol * s)
        buf.append(max(-32767, min(32767, val)))
    return pygame.mixer.Sound(buffer=buf.tobytes())

if AUDIO:
    try:
        SND["shoot"] = _noise(0.11, 0.55)
        SND["hit"]   = _tone(900, 320, 0.08, 0.4)
        SND["die"]   = _tone(520, 70, 0.45, 0.5, "saw")
        SND["spawn"] = _tone(240, 700, 0.14, 0.35)
        SND["ui"]    = _tone(600, 600, 0.05, 0.3)
        SND["win"]   = _tone(392, 392, 0.12, 0.4)
        SND["win2"]  = _tone(523, 523, 0.12, 0.4)
        SND["win3"]  = _tone(659, 784, 0.4, 0.45)
    except pygame.error:
        AUDIO = False

def play(k):
    if AUDIO and k in SND:
        SND[k].play()

def play_win():
    play("win")
    # crude arpeggio via delayed channels is overkill; fire them together-ish
    play("win2"); play("win3")

# ----------------------------------------------------------------- fonts/text
_FCACHE = {}
def font(sz):
    if sz not in _FCACHE:
        try:
            _FCACHE[sz] = pygame.font.SysFont("dejavusansmono,dejavusans,freesans", sz, bold=True)
        except Exception:
            _FCACHE[sz] = pygame.font.Font(None, int(sz * 1.3))
    return _FCACHE[sz]

def text(dst, s, sz, col, center=None, topleft=None, shadow=(0, 0, 0)):
    img = font(sz).render(s, True, col)
    r = img.get_rect()
    if center: r.center = center
    if topleft: r.topleft = topleft
    if shadow:
        sh = font(sz).render(s, True, shadow)
        dst.blit(sh, (r.x + 2, r.y + 2))
    dst.blit(img, r)
    return r

# ----------------------------------------------------------------- assets
def make_bg():
    bg = pygame.Surface((RAYS, RH))
    half = RH // 2
    for y in range(half):                       # ceiling
        t = y / half
        bg.fill((int(16 + 26 * t), int(16 + 26 * t), int(24 + 32 * t)),
                (0, y, RAYS, 1))
    for y in range(half, RH):                   # floor
        t = (y - half) / half
        bg.fill((int(54 - 30 * t), int(48 - 26 * t), int(40 - 22 * t)),
                (0, y, RAYS, 1))
    return bg.convert()

def make_soldier(col, number):
    s = pygame.Surface((46, 64), pygame.SRCALPHA)
    dark = tuple(max(0, c - 90) for c in col)
    # legs
    pygame.draw.rect(s, (40, 40, 46), (12, 44, 9, 18))
    pygame.draw.rect(s, (40, 40, 46), (25, 44, 9, 18))
    # torso
    pygame.draw.rect(s, (10, 10, 10), (8, 20, 30, 28))
    pygame.draw.rect(s, col, (10, 22, 26, 24))
    # head + helmet
    pygame.draw.circle(s, (10, 10, 10), (23, 12), 11)
    pygame.draw.circle(s, (210, 170, 138), (23, 13), 9)
    pygame.draw.rect(s, dark, (12, 2, 22, 9))
    pygame.draw.rect(s, dark, (13, 9, 20, 4))
    # gun pointing at camera: hands + muzzle
    pygame.draw.ellipse(s, (210, 170, 138), (14, 32, 18, 10))
    pygame.draw.rect(s, (30, 30, 34), (18, 28, 10, 12))
    pygame.draw.circle(s, (5, 5, 5), (23, 34), 4)
    # chest number
    d = font(11).render(str(number), True, (250, 250, 250))
    s.blit(d, (20, 36))
    return s.convert_alpha()

def make_gun():
    g = pygame.Surface((150, 112), pygame.SRCALPHA)
    pygame.draw.rect(g, (26, 26, 30), (52, 22, 46, 52))            # slide
    pygame.draw.rect(g, (64, 64, 72), (52, 22, 46, 12))            # top rib
    pygame.draw.circle(g, (5, 5, 5), (75, 24), 9)                  # muzzle
    pygame.draw.rect(g, (58, 42, 30), (60, 70, 30, 42))            # grip
    pygame.draw.ellipse(g, (212, 168, 138), (42, 76, 66, 32))      # hands
    pygame.draw.rect(g, (26, 26, 30), (66, 66, 18, 10))
    return g.convert_alpha()

BG   = make_bg()
SPR  = {1: make_soldier(COL_P1, 1), 2: make_soldier(COL_P2, 2)}
GUN  = make_gun()
EYE  = {1: pygame.Surface((RAYS, RH)).convert(),
        2: pygame.Surface((RAYS, RH)).convert()}
VIEW = {1: pygame.Surface((VW, VH)).convert(),
        2: pygame.Surface((VW, VH)).convert()}
OVL  = pygame.Surface((VW, VH)).convert()
ZBUF = [1e9] * RAYS

# ----------------------------------------------------------------- gamepads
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
    """Returns dict mx (strafe), my (forward), turn, fire, start."""
    mx = my = turn = 0.0
    fire = start = False
    js = PADS[pid - 1] if len(PADS) >= pid else None
    if js:
        n = js.get_numaxes()
        def ax(i):
            if i >= n: return 0.0
            v = js.get_axis(i)
            return v if abs(v) > 0.18 else 0.0
        mx += ax(0)
        my -= ax(1)
        if n >= 6:                      # x-input layout: 3 = RX, 5 = RT
            turn += ax(3)
            if js.get_axis(5) > 0.35:
                fire = True
        elif n >= 4:                    # d-input layout: 2 = RX
            turn += ax(2)
            if n >= 5 and js.get_axis(4) > 0.35:
                fire = True
        if js.get_numhats():            # d-pad fallback steering
            hx, hy = js.get_hat(0)
            turn += hx * 0.9
            my += hy
        nb = js.get_numbuttons()
        for b in (0, 1, 4, 5):          # A / B / L1 / R1
            if b < nb and js.get_button(b):
                fire = True
        for b in (6, 7, 8, 9, 10, 11):  # select / start-ish cluster
            if b < nb and js.get_button(b):
                start = True
    # keyboard fallback
    if pid == 1:
        if keys[pygame.K_w]: my += 1
        if keys[pygame.K_s]: my -= 1
        if keys[pygame.K_a]: mx -= 1
        if keys[pygame.K_d]: mx += 1
        if keys[pygame.K_q]: turn -= 1
        if keys[pygame.K_e]: turn += 1
        if keys[pygame.K_SPACE]: fire = True
        if keys[pygame.K_RETURN]: start = True
    else:
        if keys[pygame.K_UP]: my += 1
        if keys[pygame.K_DOWN]: my -= 1
        if keys[pygame.K_LEFT]: turn -= 1
        if keys[pygame.K_RIGHT]: turn += 1
        if keys[pygame.K_RSHIFT]: fire = True
        if keys[pygame.K_RCTRL]: start = True
    mx = max(-1.0, min(1.0, mx))
    my = max(-1.0, min(1.0, my))
    turn = max(-1.0, min(1.0, turn))
    return {"mx": mx, "my": my, "turn": turn, "fire": fire, "start": start}

PREV = {}
def edge(pid, key, val):
    k = (pid, key)
    p = PREV.get(k, False)
    PREV[k] = val
    return val and not p

# ----------------------------------------------------------------- players
class Player:
    def __init__(self, pid):
        self.pid = pid
        self.col = COL_P1 if pid == 1 else COL_P2
        self.score = 0
        self.is_bot = False
        self.x = self.y = 1.5
        self.ang = 0.0
        self.hp = 100
        self.dead = 0.0
        self.invuln = 0.0
        self.cool = self.flash = self.hurt = self.hitmark = 0.0
        self.bob = 0.0
        self.moving = 0.0
        self.tgt = None
        self.think = 0.0
        self.react = 0.2
        self.quit_hold = 0.0

    def name(self):
        return "CPU SOLDIER" if self.is_bot else "PLAYER %d" % self.pid

    def reset_spawn(self, foe):
        pts = SPAWNS[self.pid]
        if foe:
            pts = sorted(pts, key=lambda p: -((p[0] - foe.x) ** 2 + (p[1] - foe.y) ** 2))
        self.x, self.y = pts[0]
        self.ang = math.atan2(MH / 2 - self.y, MW / 2 - self.x)
        self.hp = 100
        self.dead = 0.0
        self.invuln = INVULN_T
        self.cool = self.flash = self.hurt = self.hitmark = 0.0
        self.tgt = None
        self.think = 0.0

def try_move(pl, dx, dy):
    nx, ny = pl.x + dx, pl.y + dy
    if can_stand(nx, pl.y): pl.x = nx
    if can_stand(pl.x, ny): pl.y = ny

def shoot(shooter, target, aim=None):
    shooter.cool = FIRE_COOL
    shooter.flash = 0.07
    play("shoot")
    a = shooter.ang if aim is None else aim
    fx, fy = math.cos(a), math.sin(a)
    if target.dead > 0 or target.invuln > 0:
        return
    rx, ry = target.x - shooter.x, target.y - shooter.y
    t = rx * fx + ry * fy                       # forward distance
    perp = -rx * fy + ry * fx                   # sideways offset from aim line
    if t > 0.2 and abs(perp) < 0.33:
        wd, _, _ = dda(shooter.x, shooter.y, fx, fy)
        if t < wd:
            target.hp -= DAMAGE + random.randint(0, 6)
            target.hurt = 0.3
            shooter.hitmark = 0.15
            play("hit")
            if can_stand(target.x + fx * 0.12, target.y + fy * 0.12):
                target.x += fx * 0.12
                target.y += fy * 0.12
            if target.hp <= 0:
                kill(shooter, target)

def kill(shooter, target):
    global STATE, WINNER
    shooter.score += 1
    target.hp = 0
    target.dead = RESPAWN_T
    FEED.append([target.name() + " IS ELIMINATE !!", 2.2])
    play("die")
    if shooter.score >= WIN_SCORE:
        STATE = "over"
        WINNER = shooter
        play_win()

def update_bot(bot, foe, dt):
    if bot.dead > 0:
        return {"mx": 0, "my": 0, "turn": 0, "fire": False, "start": False}
    dx, dy = foe.x - bot.x, foe.y - bot.y
    d = math.hypot(dx, dy) or 1e-6
    ang_to_foe = math.atan2(dy, dx)
    wd, _, _ = dda(bot.x, bot.y, dx / d, dy / d)
    see = foe.dead == 0 and wd > d
    bot.think -= dt
    if see:
        bot.tgt = (foe.x, foe.y)
        bot.think = 0.8
    elif bot.tgt is None or bot.think <= 0 or \
            math.hypot(bot.tgt[0] - bot.x, bot.tgt[1] - bot.y) < 0.6:
        for _ in range(60):
            tx, ty = random.randrange(MW), random.randrange(MH)
            if GRID[ty][tx] == 0 and math.hypot(tx + .5 - bot.x, ty + .5 - bot.y) > 2.5:
                bot.tgt = (tx + 0.5, ty + 0.5)
                break
        bot.think = 2.5
    ta = math.atan2(bot.tgt[1] - bot.y, bot.tgt[0] - bot.x)
    da = wrap(ta - bot.ang)
    turn = max(-1.0, min(1.0, da * 3.0)) * 0.8
    my = 1.0 if abs(da) < 0.7 else 0.15
    fire = False
    if see and d < 11 and abs(wrap(ang_to_foe - bot.ang)) < 0.12:
        bot.react -= dt
        if bot.react <= 0 and bot.cool <= 0:
            shoot(bot, foe, aim=bot.ang + random.gauss(0, 0.05))
    else:
        bot.react = 0.22
    return {"mx": 0.0, "my": my, "turn": turn, "fire": fire, "start": False}

# ----------------------------------------------------------------- rendering
def render_view(pid, me, foe):
    dst = EYE[pid]
    dst.blit(BG, (0, 0))
    ca, sa = math.cos(me.ang), math.sin(me.ang)
    plx, ply = -sa * FOVP, ca * FOVP
    px, py = me.x, me.y
    zbuf = ZBUF
    fill = dst.fill
    for x in range(RAYS):
        cam = 2.0 * x / RAYS - 1.0
        d, t, side = dda(px, py, ca + plx * cam, sa + ply * cam)
        zbuf[x] = d
        h = int(RH / d)
        if h > RH * 6: h = RH * 6
        top = (RH - h) // 2
        r, g, b = WALLCOL[t]
        f = 1.0 - d / FOG
        if f < 0.14: f = 0.14
        if side: f *= 0.7
        y0 = top if top > 0 else 0
        y1 = top + h
        if y1 > RH: y1 = RH
        if y1 > y0:
            fill((int(r * f), int(g * f), int(b * f)), (x, y0, 1, y1 - y0))
    # opponent billboard
    blink = foe.invuln > 0 and int(pygame.time.get_ticks() / 110) % 2
    if foe.dead == 0 and not blink:
        rx, ry = foe.x - px, foe.y - py
        inv = 1.0 / (plx * sa - ca * ply)
        tx = inv * (sa * rx - ca * ry)
        ty = inv * (-ply * rx + plx * ry)
        if ty > 0.12:
            size0 = min(RH / ty, 900.0)
            hs = int(size0 * 0.82)
            ws = max(2, int(hs * 0.62))
            scx = int((RAYS / 2) * (1 + tx / ty))
            top = RH // 2 + int(size0 / 2) - hs
            spr = pygame.transform.scale(SPR[foe.pid], (ws, hs))
            if foe.flash > 0:
                spr = spr.copy()
                pygame.draw.circle(spr, (255, 244, 130),
                                   (ws // 2, int(hs * 0.5)), max(2, hs // 7))
            left = scx - ws // 2
            x0 = max(left, 0)
            x1 = min(left + ws, RAYS)
            for x in range(x0, x1):
                if ty < zbuf[x]:
                    dst.blit(spr, (x, top), (x - left, 0, 1, hs))

def draw_hud(pid, me, foe, t_now):
    v = VIEW[pid]
    pygame.transform.scale(EYE[pid], (VW, VH), v)
    cx = VW // 2
    # crosshair
    ch = (255, 60, 60) if me.hitmark > 0 else (240, 240, 240)
    pygame.draw.line(v, ch, (cx - 9, VH // 2), (cx - 3, VH // 2), 2)
    pygame.draw.line(v, ch, (cx + 3, VH // 2), (cx + 9, VH // 2), 2)
    pygame.draw.line(v, ch, (cx, VH // 2 - 9), (cx, VH // 2 - 3), 2)
    pygame.draw.line(v, ch, (cx, VH // 2 + 3), (cx, VH // 2 + 9), 2)
    # gun viewmodel
    if me.dead == 0:
        bobx = int(math.cos(me.bob * 0.5) * 5 * me.moving)
        boby = int(abs(math.sin(me.bob)) * 7 * me.moving)
        kick = 14 if me.cool > FIRE_COOL - 0.08 else 0
        gx, gy = cx - 75 + bobx, VH - 112 + boby + kick
        if me.flash > 0:
            fl = [(gx + 75, gy + 6), (gx + 55, gy + 34), (gx + 95, gy + 34),
                  (gx + 63, gy - 16), (gx + 87, gy - 16)]
            pygame.draw.polygon(v, (255, 246, 150), fl)
            pygame.draw.circle(v, (255, 255, 220), (gx + 75, gy + 16), 12)
        v.blit(GUN, (gx, gy))
    # health bar
    pygame.draw.rect(v, (0, 0, 0), (12, VH - 30, 106, 18))
    hpw = max(0, int(me.hp)) 
    hcol = (70, 200, 70) if me.hp > 55 else (230, 180, 40) if me.hp > 25 else (220, 50, 40)
    pygame.draw.rect(v, hcol, (15, VH - 27, hpw, 12))
    text(v, "LIFE", 13, (240, 240, 240), topleft=(14, VH - 48))
    # score
    text(v, "%s %d" % ("YOU", me.score), 16, me.col, topleft=(12, 8))
    r = font(16).render("%s %d" % (foe.name(), foe.score), True, foe.col)
    v.blit(r, (VW - r.get_width() - 12, 8))
    # hurt flash
    if me.hurt > 0:
        OVL.fill((200, 20, 20))
        OVL.set_alpha(int(min(120, me.hurt * 420)))
        v.blit(OVL, (0, 0))
    # invulnerable shimmer
    if me.invuln > 0 and me.dead == 0:
        text(v, "SPAWN PROTECT", 13, (200, 220, 255), center=(cx, VH - 60))
    # death screen
    if me.dead > 0:
        OVL.fill((30, 0, 0))
        OVL.set_alpha(140)
        v.blit(OVL, (0, 0))
        text(v, "YOU ARE DIE !!", 30, (235, 60, 50), center=(cx, VH // 2 - 30))
        text(v, "RETURN IN %d" % math.ceil(me.dead), 20, (240, 240, 240),
             center=(cx, VH // 2 + 10))
    screen.blit(v, (0 if pid == 1 else VW, 0))

# ----------------------------------------------------------------- states
STATE   = "title"
WINNER  = None
FEED    = []
MODE    = 1
MENUSEL = 0
NAVT    = 0.0
P1 = Player(1)
P2 = Player(2)

def start_match(mode):
    global P1, P2, STATE, FEED, MODE
    MODE = mode
    P1 = Player(1)
    P2 = Player(2)
    P2.is_bot = (mode == 1)
    P1.reset_spawn(None)
    P2.reset_spawn(P1)
    STATE = "play"
    FEED.clear()
    play("spawn")

def update_player(pl, inp, dt):
    for a in ("cool", "flash", "hurt", "hitmark"):
        v = getattr(pl, a) - dt
        setattr(pl, a, v if v > 0 else 0.0)
    if pl.dead > 0:
        pl.dead -= dt
        if pl.dead <= 0:
            pl.dead = 0.0
            pl.reset_spawn(P2 if pl is P1 else P1)
            play("spawn")
        return
    if pl.invuln > 0:
        pl.invuln -= dt
    pl.ang = wrap(pl.ang + inp["turn"] * TURNSPD * dt)
    fx, fy = math.cos(pl.ang), math.sin(pl.ang)
    dx = (fx * inp["my"] - fy * inp["mx"]) * MOVSPD * dt
    dy = (fy * inp["my"] + fx * inp["mx"]) * MOVSPD * dt
    try_move(pl, dx, dy)
    spd = math.hypot(inp["mx"], inp["my"])
    pl.moving += (min(1.0, spd) - pl.moving) * min(1, dt * 8)
    pl.bob += dt * 9 * pl.moving
    if inp["fire"] and pl.cool <= 0 and not pl.is_bot:
        shoot(pl, P2 if pl is P1 else P1)

def separate_players():
    if P1.dead > 0 or P2.dead > 0:
        return
    dx, dy = P2.x - P1.x, P2.y - P1.y
    d = math.hypot(dx, dy)
    if 1e-6 < d < 0.5:
        push = (0.5 - d) / 2
        ux, uy = dx / d, dy / d
        if can_stand(P1.x - ux * push, P1.y - uy * push):
            P1.x -= ux * push; P1.y -= uy * push
        if can_stand(P2.x + ux * push, P2.y + uy * push):
            P2.x += ux * push; P2.y += uy * push

# ----------------------------------------------------------------- screens
def draw_title(t):
    screen.fill((14, 12, 22))
    # kingly stripes
    for i in range(6):
        pygame.draw.rect(screen, (24 + i * 3, 18, 34), (0, 300 + i * 30, SW, 16))
    text(screen, "STRIKE OF DUTY", 64, COL_GOLD, center=(SW // 2, 92))
    text(screen, "KINGDOM WARFARE", 28, (220, 220, 230), center=(SW // 2, 148))
    if int(t * 1.6) % 2:
        text(screen, "TWO MAN ENTER. ONE MAN IS WINNER.", 17,
             (200, 80, 70), center=(SW // 2, 188))
    items = ["1 PLAYER  (VS CPU SOLDIER)", "2 PLAYER  (MAN VS MAN)"]
    for i, it in enumerate(items):
        c = COL_GOLD if i == MENUSEL else (150, 150, 160)
        pre = "> " if i == MENUSEL else "  "
        text(screen, pre + it, 24, c, center=(SW // 2, 258 + i * 44))
    if len(PADS) < 2:
        text(screen, "PAD 2 NOT FOUND — P2 = ARROW KEYS", 14,
             (120, 120, 140), center=(SW // 2, 366))
    text(screen, "FIRE OR START = ENGAGE COMBAT", 16,
         (220, 220, 220), center=(SW // 2, 400))
    text(screen, "(c) 199X KINGDOMCOM LTD. ALL RIGHT RESERVED", 13,
         (110, 110, 125), center=(SW // 2, 444))
    text(screen, "A GAME KING EXCLUSIVE  *  LICENSED BY NOBODY", 13,
         (110, 110, 125), center=(SW // 2, 462))

def draw_over(t):
    screen.fill((10, 8, 16))
    w = WINNER
    text(screen, w.name() + " IS WINNER !!", 44, w.col, center=(SW // 2, 140))
    if int(t * 2) % 2:
        text(screen, "CONGRATURATION !!", 40, COL_GOLD, center=(SW // 2, 210))
    text(screen, "%d — %d" % (P1.score, P2.score), 30, (230, 230, 230),
         center=(SW // 2, 280))
    text(screen, "FIRE = REVENGE MATCH      START = TITLE", 18,
         (200, 200, 210), center=(SW // 2, 360))

# ----------------------------------------------------------------- main loop
def main():
    global STATE, MENUSEL, NAVT, WINNER
    t_state = 0.0
    paused = False
    frames = 0
    fps_acc = 0.0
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
        in1 = read_input(1, keys)
        in2 = read_input(2, keys)

        if AUTOTEST and STATE == "play":
            in1 = {"mx": 0.0, "my": 0.7, "turn": 0.4, "fire": True, "start": False}

        f1 = edge(1, "fire", in1["fire"]); s1 = edge(1, "start", in1["start"])
        f2 = edge(2, "fire", in2["fire"]); s2 = edge(2, "start", in2["start"])

        # select+start exit combo (start held while fire-cluster gives no exit;
        # we use: start held > 1.2 s together with any face button)
        for pid, inp in ((1, in1), (2, in2)):
            pl = P1 if pid == 1 else P2
            if inp["start"] and inp["fire"]:
                pl.quit_hold += dt
                if pl.quit_hold > 1.2:
                    running = False
            else:
                pl.quit_hold = 0.0

        if STATE == "title":
            NAVT = max(0.0, NAVT - dt)
            nav = 0
            for inp in (in1, in2):
                if inp["my"] > 0.5: nav = -1
                if inp["my"] < -0.5: nav = 1
            if keys[pygame.K_UP] or keys[pygame.K_w]: nav = -1
            if keys[pygame.K_DOWN] or keys[pygame.K_s]: nav = 1
            if nav and NAVT <= 0:
                MENUSEL = (MENUSEL + nav) % 2
                NAVT = 0.22
                play("ui")
            if f1 or f2 or s1 or s2:
                start_match(MENUSEL + 1)
                t_state = 0.0
            if AUTOTEST and frames == 30:
                start_match(1)
            draw_title(t_state)

        elif STATE == "play":
            if s1 or s2:
                paused = not paused
                play("ui")
            if not paused:
                if P2.is_bot:
                    in2 = update_bot(P2, P1, dt)
                update_player(P1, in1, dt)
                if STATE == "play":
                    update_player(P2, in2, dt)
                separate_players()
                for m in FEED:
                    m[1] -= dt
                FEED[:] = [m for m in FEED if m[1] > 0]
            render_view(1, P1, P2)
            render_view(2, P2, P1)
            draw_hud(1, P1, P2, t_state)
            draw_hud(2, P2, P1, t_state)
            pygame.draw.rect(screen, (0, 0, 0), (VW - 2, 0, 4, SH))
            for i, m in enumerate(FEED[-3:]):
                text(screen, m[0], 16, (250, 230, 120),
                     center=(SW // 2, 30 + i * 22))
            if paused:
                text(screen, "PAUSE !!", 40, COL_GOLD, center=(SW // 2, SH // 2))

        elif STATE == "over":
            draw_over(t_state)
            if f1 or f2:
                start_match(MODE)
                t_state = 0.0
            elif s1 or s2:
                STATE = "title"
                t_state = 0.0

        if SHOWFPS and fps_acc > 0:
            text(screen, "%d FPS" % int(frames / max(fps_acc, 1e-6)), 14,
                 (120, 250, 120), topleft=(6, SH - 20))

        pygame.display.flip()

        if AUTOTEST:
            if frames == 520 and STATE != "over":
                WINNER = P1
                STATE = "over"
            if frames >= 580:
                print("AUTOTEST OK  frames=%d  avg_fps=%.1f  score=%d-%d"
                      % (frames, frames / fps_acc, P1.score, P2.score))
                running = False

    pygame.quit()

if __name__ == "__main__":
    main()
