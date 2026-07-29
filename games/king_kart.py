#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
===============================================================================
  KING KART : GRAND PRIX OF KINGDOM
  A GAME KING exclusive   (c) 199X KINGDOMCOM LTD.  ALL RIGHT RESERVED
  "DRIVE FAST. BECOME KING."
===============================================================================

Splitscreen top-down kart racing for the Game King (Raspberry Pi, 800x480).
Pure pygame, single file. 3 laps. Item boxes contain: TURBO BOTTLE,
HOMING MISSILE, OIL PUDDLE. Cutting the grass is legal but the grass is slow
and the checkpoints are watching you.

NEEDS:   python3 -m pip install pygame
RUN:     python3 king_kart.py                (fullscreen - console mode)
         python3 king_kart.py --windowed     (bench testing)
         python3 king_kart.py --fps

PADS:    8BitDo pads in X-INPUT mode (power on with START+X).
           Left stick / d-pad ...... steer
           A  or  R2 ............... accelerate
           B  or  L2 ............... brake / reverse
           X / Y / L1 / R1 ......... use item
           START ................... confirm / pause
           START + A held .......... exit to Game King menu

KEYBOARD:  P1: A/D steer, W gas, S brake, E item      P2: arrows, RSHIFT item

SELF-TEST:  GK_AUTOTEST=1 python3 king_kart.py --windowed
===============================================================================
"""

import math, os, sys, random, array

try:
    import pygame
except ImportError:
    sys.exit("pygame missing — run:  python3 -m pip install pygame")

# ----------------------------------------------------------------- constants
SW, SH   = 800, 480
VW, VH   = SW // 2, SH
WORLD_W, WORLD_H = 1280, 960
ROAD_R   = 58
LAPS     = 3
COL_P1   = (235, 122, 40)
COL_P2   = (72, 132, 235)
COL_GOLD = (222, 178, 44)

AUTOTEST = bool(os.environ.get("GK_AUTOTEST"))
WINDOWED = "--windowed" in sys.argv or AUTOTEST
SHOWFPS  = "--fps" in sys.argv

# racing line / waypoints (also the checkpoints, in racing order)
TP = [(640, 810), (900, 800), (1090, 700), (1130, 520), (1040, 360),
      (880, 300), (760, 380), (640, 430), (500, 360), (330, 280),
      (180, 360), (140, 540), (200, 700), (380, 790)]
NWP = len(TP)

def wrap(a):
    return (a + math.pi) % (2 * math.pi) - math.pi

# ----------------------------------------------------------------- init
pygame.mixer.pre_init(22050, -16, 1, 256)
pygame.init()
flags = 0 if WINDOWED else pygame.FULLSCREEN | pygame.SCALED
try:
    screen = pygame.display.set_mode((SW, SH), flags)
except pygame.error:
    screen = pygame.display.set_mode((SW, SH))
pygame.display.set_caption("KING KART — KINGDOMCOM")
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
        SND["beep"]   = _tone(440, 440, 0.14, 0.4)
        SND["go"]     = _tone(880, 880, 0.3, 0.45)
        SND["pick"]   = _tone(500, 900, 0.1, 0.35)
        SND["turbo"]  = _tone(200, 950, 0.35, 0.4, "saw")
        SND["fire"]   = _noise(0.18, 0.5)
        SND["crash"]  = _noise(0.3, 0.6)
        SND["ui"]     = _tone(600, 600, 0.05, 0.3)
        SND["lap"]    = _tone(660, 990, 0.2, 0.4)
        SND["win"]    = _tone(523, 784, 0.5, 0.45)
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

# ----------------------------------------------------------------- track
def seg_points(a, b, step=10):
    ax, ay = a; bx, by = b
    d = math.hypot(bx - ax, by - ay)
    n = max(1, int(d / step))
    return [(ax + (bx - ax) * i / n, ay + (by - ay) * i / n) for i in range(n + 1)]

MASKC = 8
MCOLS, MROWS = WORLD_W // MASKC, WORLD_H // MASKC
ROADMASK = [[False] * MCOLS for _ in range(MROWS)]

def stamp_mask(x, y, r):
    c0, c1 = int((x - r) / MASKC), int((x + r) / MASKC)
    r0, r1 = int((y - r) / MASKC), int((y + r) / MASKC)
    for gy in range(max(0, r0), min(MROWS, r1 + 1)):
        for gx in range(max(0, c0), min(MCOLS, c1 + 1)):
            if (gx * MASKC + 4 - x) ** 2 + (gy * MASKC + 4 - y) ** 2 < r * r:
                ROADMASK[gy][gx] = True

def on_road(x, y):
    gx, gy = int(x / MASKC), int(y / MASKC)
    if 0 <= gx < MCOLS and 0 <= gy < MROWS:
        return ROADMASK[gy][gx]
    return False

# boost pad + item box placement (computed along segments)
def lerp_pt(a, b, t):
    return (a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t)

BOOSTS = [lerp_pt(TP[13], TP[0], 0.45), lerp_pt(TP[13], TP[0], 0.6),
          lerp_pt(TP[2], TP[3], 0.4), lerp_pt(TP[2], TP[3], 0.6)]
BOXSPOTS = [lerp_pt(TP[0], TP[1], 0.5), lerp_pt(TP[4], TP[5], 0.5),
            lerp_pt(TP[8], TP[9], 0.5), lerp_pt(TP[11], TP[12], 0.5)]

def build_track():
    t = pygame.Surface((WORLD_W, WORLD_H))
    # grass checker
    g1, g2 = (52, 118, 48), (46, 106, 42)
    for gy in range(0, WORLD_H, 64):
        for gx in range(0, WORLD_W, 64):
            t.fill(g1 if ((gx + gy) // 64) % 2 == 0 else g2, (gx, gy, 64, 64))
    pts = []
    for i in range(NWP):
        pts += seg_points(TP[i], TP[(i + 1) % NWP])
    for p in pts:                               # white edge
        pygame.draw.circle(t, (225, 225, 230), (int(p[0]), int(p[1])), ROAD_R + 7)
    for p in pts:                               # asphalt
        pygame.draw.circle(t, (72, 72, 80), (int(p[0]), int(p[1])), ROAD_R)
        stamp_mask(p[0], p[1], ROAD_R + 4)
    # start / finish checker line, perpendicular at TP[0]
    sx, sy = TP[0]
    dx, dy = TP[1][0] - sx, TP[1][1] - sy
    dl = math.hypot(dx, dy)
    dx, dy = dx / dl, dy / dl
    px_, py_ = -dy, dx
    for i in range(-5, 5):
        for j in range(2):
            c = (245, 245, 245) if (i + j) % 2 == 0 else (20, 20, 20)
            cxp = sx + px_ * i * 12 + dx * j * 12
            cyp = sy + py_ * i * 12 + dy * j * 12
            pygame.draw.rect(t, c, (int(cxp) - 6, int(cyp) - 6, 12, 12))
    # boost chevrons
    for bx, by in BOOSTS:
        pygame.draw.circle(t, (150, 120, 20), (int(bx), int(by)), 26)
        pygame.draw.polygon(t, (255, 220, 60),
                            [(bx - 12, by + 10), (bx + 14, by), (bx - 12, by - 10)])
    return t.convert()

TRACK = build_track()
MINIMAP = pygame.transform.smoothscale(TRACK, (104, 78)).convert()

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
    steer = 0.0
    accel = brake = item = start = False
    js = PADS[pid - 1] if len(PADS) >= pid else None
    if js:
        n = js.get_numaxes()
        def ax(i):
            if i >= n: return 0.0
            v = js.get_axis(i)
            return v if abs(v) > 0.18 else 0.0
        steer += ax(0)
        if n >= 6:
            if js.get_axis(5) > 0.35: accel = True     # RT
            if js.get_axis(2) > 0.35: brake = True     # LT
        if js.get_numhats():
            hx, _ = js.get_hat(0)
            steer += hx
        nb = js.get_numbuttons()
        if 0 < nb and js.get_button(0): accel = True   # A
        if 1 < nb and js.get_button(1): brake = True   # B
        for b in (2, 3, 4, 5):
            if b < nb and js.get_button(b): item = True
        for b in (6, 7, 8, 9, 10, 11):
            if b < nb and js.get_button(b): start = True
    if pid == 1:
        if keys[pygame.K_a]: steer -= 1
        if keys[pygame.K_d]: steer += 1
        if keys[pygame.K_w]: accel = True
        if keys[pygame.K_s]: brake = True
        if keys[pygame.K_e] or keys[pygame.K_SPACE]: item = True
        if keys[pygame.K_RETURN]: start = True
    else:
        if keys[pygame.K_LEFT]: steer -= 1
        if keys[pygame.K_RIGHT]: steer += 1
        if keys[pygame.K_UP]: accel = True
        if keys[pygame.K_DOWN]: brake = True
        if keys[pygame.K_RSHIFT]: item = True
        if keys[pygame.K_RCTRL]: start = True
    return {"steer": max(-1, min(1, steer)), "accel": accel, "brake": brake,
            "item": item, "start": start}

PREV = {}
def edge(pid, key, val):
    k = (pid, key)
    p = PREV.get(k, False)
    PREV[k] = val
    return val and not p

# ----------------------------------------------------------------- sprites
def make_kart(col):
    s = pygame.Surface((36, 24), pygame.SRCALPHA)
    for wx, wy in ((3, 1), (3, 17), (25, 1), (25, 17)):
        pygame.draw.rect(s, (15, 15, 15), (wx, wy, 9, 6))
    pygame.draw.rect(s, (10, 10, 10), (4, 4, 30, 16), border_radius=5)
    pygame.draw.rect(s, col, (6, 6, 26, 12), border_radius=4)
    pygame.draw.rect(s, (25, 25, 30), (14, 8, 9, 8), border_radius=3)   # seat
    pygame.draw.rect(s, (240, 240, 240), (28, 8, 5, 8))                 # nose
    return s.convert_alpha()

KSPR = {1: make_kart(COL_P1), 2: make_kart(COL_P2)}

def make_icon(kind):
    s = pygame.Surface((30, 30), pygame.SRCALPHA)
    if kind == "turbo":
        pygame.draw.rect(s, (90, 200, 90), (10, 8, 10, 18), border_radius=3)
        pygame.draw.rect(s, (200, 240, 200), (12, 3, 6, 6))
    elif kind == "missile":
        pygame.draw.rect(s, (220, 60, 50), (4, 11, 18, 8), border_radius=3)
        pygame.draw.polygon(s, (240, 240, 240), [(22, 8), (29, 15), (22, 22)])
        pygame.draw.polygon(s, (255, 180, 40), [(4, 11), (-1, 15), (4, 19)])
    else:  # oil
        pygame.draw.ellipse(s, (30, 25, 40), (3, 12, 24, 13))
        pygame.draw.circle(s, (60, 50, 80), (11, 17), 3)
    return s.convert_alpha()

ICONS = {k: make_icon(k) for k in ("turbo", "missile", "oil")}
VIEW = {1: pygame.Surface((VW, VH)).convert(), 2: pygame.Surface((VW, VH)).convert()}

# ----------------------------------------------------------------- karts
class Kart:
    def __init__(self, pid):
        self.pid = pid
        self.col = COL_P1 if pid == 1 else COL_P2
        self.is_bot = False
        sx, sy = TP[0]
        dx, dy = TP[1][0] - sx, TP[1][1] - sy
        dl = math.hypot(dx, dy)
        dx, dy = dx / dl, dy / dl
        off = -22 if pid == 1 else 22
        self.x = sx - dx * 50 + (-dy) * off
        self.y = sy - dy * 50 + dx * off
        self.ang = math.atan2(dy, dx)
        self.spd = 0.0
        self.wp = 0                  # next waypoint index (start line first)
        self.lap = 0
        self.item = None
        self.boost_t = 0.0
        self.spin_t = 0.0
        self.wrong_t = 0.0
        self.finish_t = None
        self.item_delay = 0.0
        self.progress = 0.0

    def name(self):
        return "CPU RIVAL" if self.is_bot else "PLAYER %d" % self.pid

def kart_update(k, inp, dt, race_t, other):
    if k.finish_t is not None:
        k.spd = max(0.0, k.spd - 200 * dt)
        k.x += math.cos(k.ang) * k.spd * dt
        k.y += math.sin(k.ang) * k.spd * dt
        return
    if k.spin_t > 0:
        k.spin_t -= dt
        k.ang += 11 * dt
        k.spd += (40 - k.spd) * min(1, 4 * dt)
    else:
        onr = on_road(k.x, k.y)
        maxs = 345.0 if k.boost_t > 0 else (265.0 if onr else 118.0)
        if k.is_bot:
            maxs *= 1.06 if k.progress + 0.6 < other.progress else 0.96
        if inp["accel"]:
            k.spd += 300 * dt
        elif inp["brake"]:
            k.spd -= 380 * dt
        else:
            if k.spd > 0: k.spd = max(0.0, k.spd - 150 * dt)
            else: k.spd = min(0.0, k.spd + 150 * dt)
        if k.spd > maxs: k.spd = max(maxs, k.spd - 520 * dt)
        if k.spd < -90: k.spd = -90
        k.ang += inp["steer"] * 2.7 * dt * max(0.25, min(1.0, abs(k.spd) / 220)) \
                 * (1 if k.spd >= 0 else -1)
        if inp["use_item"] and k.item:
            use_item(k)
    k.boost_t = max(0.0, k.boost_t - dt)
    k.x += math.cos(k.ang) * k.spd * dt
    k.y += math.sin(k.ang) * k.spd * dt
    if k.x < 20: k.x, k.spd = 20, k.spd * 0.4
    if k.x > WORLD_W - 20: k.x, k.spd = WORLD_W - 20, k.spd * 0.4
    if k.y < 20: k.y, k.spd = 20, k.spd * 0.4
    if k.y > WORLD_H - 20: k.y, k.spd = WORLD_H - 20, k.spd * 0.4
    # waypoint / lap logic
    tx, ty = TP[k.wp]
    d = math.hypot(tx - k.x, ty - k.y)
    if d < 78:
        if k.wp == 0:
            k.lap += 1
            if k.lap >= LAPS:
                k.finish_t = race_t
                play("win")
            elif k.lap == LAPS - 1:
                play("lap")
            else:
                play("lap")
        k.wp = (k.wp + 1) % NWP
        tx, ty = TP[k.wp]
        d = math.hypot(tx - k.x, ty - k.y)
    order = (k.wp - 1) % NWP
    k.progress = k.lap * NWP + order + (1.0 - min(d, 400) / 400.0) * 0.9
    # wrong way detector
    if k.spd > 70:
        vx, vy = math.cos(k.ang), math.sin(k.ang)
        dot = vx * (tx - k.x) + vy * (ty - k.y)
        if dot < -0.3 * d:
            k.wrong_t += dt
        else:
            k.wrong_t = 0.0
    else:
        k.wrong_t = 0.0

# ----------------------------------------------------------------- items
MISSILES = []
PUDDLES = []
BOXES = [{"pos": p, "t": 0.0} for p in BOXSPOTS]

def use_item(k):
    it = k.item
    k.item = None
    if it == "turbo":
        k.boost_t = 1.0
        k.spd = max(k.spd, 340)
        play("turbo")
    elif it == "missile":
        MISSILES.append({"x": k.x + math.cos(k.ang) * 34,
                         "y": k.y + math.sin(k.ang) * 34,
                         "ang": k.ang, "owner": k.pid, "life": 4.0})
        play("fire")
    elif it == "oil":
        PUDDLES.append({"x": k.x - math.cos(k.ang) * 36,
                        "y": k.y - math.sin(k.ang) * 36,
                        "owner": k.pid, "life": 12.0, "age": 0.0})
        play("ui")

def items_update(dt, karts):
    for b in BOXES:
        b["t"] = max(0.0, b["t"] - dt)
        for k in karts:
            if b["t"] <= 0 and k.item is None and k.finish_t is None and \
                    math.hypot(k.x - b["pos"][0], k.y - b["pos"][1]) < 36:
                k.item = random.choice(("turbo", "turbo", "missile",
                                        "missile", "oil"))
                b["t"] = 4.0
                play("pick")
    for m in MISSILES[:]:
        m["life"] -= dt
        tgt = karts[0] if m["owner"] == 2 else karts[1]
        ta = math.atan2(tgt.y - m["y"], tgt.x - m["x"])
        da = wrap(ta - m["ang"])
        m["ang"] += max(-3.6 * dt, min(3.6 * dt, da))
        m["x"] += math.cos(m["ang"]) * 400 * dt
        m["y"] += math.sin(m["ang"]) * 400 * dt
        if math.hypot(tgt.x - m["x"], tgt.y - m["y"]) < 28 and tgt.spin_t <= 0 \
                and tgt.finish_t is None:
            tgt.spin_t = 1.2
            tgt.item = tgt.item  # keep item
            play("crash")
            MISSILES.remove(m)
        elif m["life"] <= 0 or not (0 < m["x"] < WORLD_W and 0 < m["y"] < WORLD_H):
            MISSILES.remove(m)
    for p in PUDDLES[:]:
        p["life"] -= dt
        p["age"] += dt
        if p["life"] <= 0:
            PUDDLES.remove(p)
            continue
        for k in karts:
            if k.spin_t <= 0 and k.finish_t is None and \
                    (k.pid != p["owner"] or p["age"] > 1.0) and \
                    math.hypot(k.x - p["x"], k.y - p["y"]) < 28:
                k.spin_t = 1.1
                play("crash")
                if p in PUDDLES:
                    PUDDLES.remove(p)
                break

def separate_karts(a, b):
    dx, dy = b.x - a.x, b.y - a.y
    d = math.hypot(dx, dy)
    if 1e-6 < d < 32:
        push = (32 - d) / 2
        ux, uy = dx / d, dy / d
        a.x -= ux * push; a.y -= uy * push
        b.x += ux * push; b.y += uy * push

# ----------------------------------------------------------------- cpu rival
def bot_input(k, other, dt):
    tx, ty = TP[k.wp]
    ta = math.atan2(ty - k.y, tx - k.x)
    da = wrap(ta - k.ang)
    steer = max(-1.0, min(1.0, da * 2.6))
    accel = abs(da) < 1.5
    use = False
    if k.item:
        k.item_delay += dt
        if k.item_delay > random.uniform(0.8, 1.6):
            if k.item == "missile":
                use = math.hypot(other.x - k.x, other.y - k.y) < 560
            elif k.item == "turbo":
                use = abs(da) < 0.35
            else:
                use = True
            if use:
                k.item_delay = 0.0
    return {"steer": steer, "accel": accel, "brake": False,
            "item": use, "start": False, "use_item": use}

# ----------------------------------------------------------------- rendering
def render_view(pid, me, other, race_t, cd):
    v = VIEW[pid]
    camx = max(0, min(WORLD_W - VW, int(me.x) - VW // 2))
    camy = max(0, min(WORLD_H - VH, int(me.y) - VH // 2))
    v.blit(TRACK, (0, 0), (camx, camy, VW, VH))
    def scr(wx, wy):
        return int(wx - camx), int(wy - camy)
    for p in PUDDLES:
        x, y = scr(p["x"], p["y"])
        pygame.draw.ellipse(v, (28, 24, 40), (x - 24, y - 14, 48, 28))
        pygame.draw.circle(v, (58, 50, 84), (x - 6, y - 3), 5)
    for b in BOXES:
        if b["t"] <= 0:
            x, y = scr(*b["pos"])
            pulse = 3 * math.sin(race_t * 6 + x)
            r = pygame.Rect(0, 0, 26 + pulse, 26 + pulse)
            r.center = (x, y)
            pygame.draw.rect(v, (250, 210, 60), r, border_radius=6)
            pygame.draw.rect(v, (120, 90, 10), r, 2, border_radius=6)
            text(v, "?", 16, (90, 60, 0), center=(x, y), shadow=None)
    for k in (me, other):
        x, y = scr(k.x, k.y)
        if -60 < x < VW + 60 and -60 < y < VH + 60:
            if k.boost_t > 0:
                fx = x - math.cos(k.ang) * 22
                fy = y - math.sin(k.ang) * 22
                pygame.draw.circle(v, (255, 190, 60), (int(fx), int(fy)),
                                   random.randint(6, 10))
            img = pygame.transform.rotate(KSPR[k.pid], -math.degrees(k.ang))
            v.blit(img, img.get_rect(center=(x, y)))
            if k.spin_t > 0:
                for i in range(3):
                    a = race_t * 9 + i * 2.09
                    pygame.draw.circle(v, (255, 240, 130),
                                       (int(x + math.cos(a) * 24),
                                        int(y + math.sin(a) * 24)), 4)
    for m in MISSILES:
        x, y = scr(m["x"], m["y"])
        img = pygame.transform.rotate(ICONS["missile"], -math.degrees(m["ang"]))
        v.blit(img, img.get_rect(center=(x, y)))
    # HUD
    place = 1 if (me.finish_t is not None and (other.finish_t is None or
                  me.finish_t <= other.finish_t)) or \
                 (me.finish_t is None and other.finish_t is None and
                  me.progress >= other.progress) else 2
    text(v, "LAP %d/%d" % (min(me.lap + 1, LAPS), LAPS), 18,
         (240, 240, 240), topleft=(10, 8))
    text(v, "1ST" if place == 1 else "2ND", 30,
         COL_GOLD if place == 1 else (190, 190, 200), topleft=(10, 32))
    pygame.draw.rect(v, (0, 0, 0), (VW - 46, 8, 38, 38), border_radius=6)
    pygame.draw.rect(v, (200, 200, 210), (VW - 46, 8, 38, 38), 2, border_radius=6)
    if me.item:
        v.blit(ICONS[me.item], (VW - 42, 12))
    v.blit(MINIMAP, (VW - 112, VH - 86))
    for k in (other, me):
        mx = VW - 112 + int(k.x * 104 / WORLD_W)
        my = VH - 86 + int(k.y * 78 / WORLD_H)
        pygame.draw.circle(v, (10, 10, 10), (mx, my), 4)
        pygame.draw.circle(v, k.col, (mx, my), 3)
    if me.wrong_t > 0.8 and int(race_t * 4) % 2:
        text(v, "WRONG WAY !!", 26, (240, 60, 50), center=(VW // 2, 120))
    if me.lap == LAPS - 1 and me.finish_t is None and race_t - LAPFLASH[me.pid] < 2.0:
        text(v, "FINAL LAP !!", 24, COL_GOLD, center=(VW // 2, 160))
    if me.finish_t is not None:
        text(v, "FINISH !!", 30, COL_GOLD, center=(VW // 2, VH // 2 - 40))
    screen.blit(v, (0 if pid == 1 else VW, 0))

LAPFLASH = {1: -99.0, 2: -99.0}

# ----------------------------------------------------------------- screens
def draw_title(t, menusel):
    screen.fill((14, 12, 22))
    for i in range(6):
        pygame.draw.rect(screen, (24 + i * 3, 18, 34), (0, 300 + i * 30, SW, 16))
    text(screen, "KING KART", 68, COL_GOLD, center=(SW // 2, 84))
    text(screen, "GRAND PRIX OF KINGDOM", 26, (220, 220, 230), center=(SW // 2, 140))
    if int(t * 1.6) % 2:
        text(screen, "DRIVE FAST. BECOME KING.", 17, (200, 80, 70),
             center=(SW // 2, 180))
    items = ["1 PLAYER  (VS CPU RIVAL)", "2 PLAYER  (MAN VS MAN)"]
    for i, it in enumerate(items):
        c = COL_GOLD if i == menusel else (150, 150, 160)
        pre = "> " if i == menusel else "  "
        text(screen, pre + it, 24, c, center=(SW // 2, 252 + i * 44))
    if len(PADS) < 2:
        text(screen, "PAD 2 NOT FOUND — P2 = ARROW KEYS", 14,
             (120, 120, 140), center=(SW // 2, 360))
    text(screen, "GAS OR START = ENGINE ON", 16, (220, 220, 220),
         center=(SW // 2, 398))
    text(screen, "(c) 199X KINGDOMCOM LTD. ALL RIGHT RESERVED", 13,
         (110, 110, 125), center=(SW // 2, 444))
    text(screen, "A GAME KING EXCLUSIVE  *  LICENSED BY NOBODY", 13,
         (110, 110, 125), center=(SW // 2, 462))

def draw_over(t, k1, k2):
    screen.fill((10, 8, 16))
    if k1.finish_t is not None and (k2.finish_t is None or k1.finish_t <= k2.finish_t):
        w = k1
    else:
        w = k2
    text(screen, w.name() + " IS WINNER !!", 42, w.col, center=(SW // 2, 120))
    if int(t * 2) % 2:
        text(screen, "DRIVE KING OF KINGDOM !!", 30, COL_GOLD,
             center=(SW // 2, 186))
    for i, k in enumerate(sorted((k1, k2),
                          key=lambda q: q.finish_t if q.finish_t is not None else 9e9)):
        ft = "%.1f SEC" % k.finish_t if k.finish_t is not None else "DID NOT FINISH"
        text(screen, "%s.  %s   %s" % ("12"[i], k.name(), ft), 22,
             (230, 230, 230), center=(SW // 2, 262 + i * 36))
    text(screen, "GAS = REVENGE RACE      START = TITLE", 18,
         (200, 200, 210), center=(SW // 2, 386))

# ----------------------------------------------------------------- main
def main():
    state = "title"
    menusel = 0
    navt = 0.0
    mode = 1
    t_state = 0.0
    cd = 0.0
    race_t = 0.0
    grace = 0.0
    paused = False
    k1 = Kart(1)
    k2 = Kart(2)
    frames = 0
    fps_acc = 0.0

    def start_race(m):
        nonlocal k1, k2, cd, race_t, grace, paused
        MISSILES.clear(); PUDDLES.clear()
        for b in BOXES: b["t"] = 0.0
        k1 = Kart(1); k2 = Kart(2)
        k2.is_bot = (m == 1)
        cd = 3.6 if not AUTOTEST else 0.2
        race_t = 0.0
        grace = 0.0
        paused = False
        LAPFLASH[1] = LAPFLASH[2] = -99.0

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
        s1 = edge(1, "start", in1["start"]); s2 = edge(2, "start", in2["start"])
        i1 = edge(1, "item", in1["item"]);   i2 = edge(2, "item", in2["item"])
        a1 = edge(1, "accel", in1["accel"]); a2 = edge(2, "accel", in2["accel"])
        in1["use_item"] = i1
        in2["use_item"] = i2

        # exit combo: start + accel held
        for pid, inp, k in ((1, in1, k1), (2, in2, k2)):
            if inp["start"] and inp["accel"]:
                k.__dict__.setdefault("qh", 0.0)
                k.qh += dt
                if k.qh > 1.2:
                    running = False
            else:
                k.qh = 0.0

        if state == "title":
            navt = max(0.0, navt - dt)
            nav = 0
            for inp in (in1, in2):
                if inp["steer"] < -0.5 or inp["brake"]: nav = 1
                if inp["steer"] > 0.5: nav = 1
            if keys[pygame.K_UP] or keys[pygame.K_DOWN]: nav = 1
            if nav and navt <= 0:
                menusel = (menusel + 1) % 2
                navt = 0.25
                play("ui")
            if a1 or a2 or s1 or s2 or (AUTOTEST and frames == 20):
                mode = menusel + 1 if not AUTOTEST else 1
                start_race(mode)
                state = "race"
                t_state = 0.0
            draw_title(t_state, menusel)

        elif state == "race":
            if s1 or s2:
                paused = not paused
                play("ui")
            if not paused:
                if cd > 0:
                    ncd = cd - dt
                    if int(ncd) < int(cd):
                        play("go" if ncd < 1 else "beep")
                    cd = ncd
                else:
                    race_t += dt
                    if k2.is_bot:
                        in2 = bot_input(k2, k1, dt)
                    if AUTOTEST:
                        in1 = bot_input(k1, k2, dt)
                    lap_before = (k1.lap, k2.lap)
                    kart_update(k1, in1, dt, race_t, k2)
                    kart_update(k2, in2, dt, race_t, k1)
                    if k1.lap == LAPS - 1 and lap_before[0] == LAPS - 2:
                        LAPFLASH[1] = race_t
                    if k2.lap == LAPS - 1 and lap_before[1] == LAPS - 2:
                        LAPFLASH[2] = race_t
                    separate_karts(k1, k2)
                    items_update(dt, (k1, k2))
                    if k1.finish_t is not None or k2.finish_t is not None:
                        grace += dt
                    if (k1.finish_t is not None and k2.finish_t is not None) \
                            or grace > 6.0:
                        state = "over"
                        t_state = 0.0
            render_view(1, k1, k2, race_t, cd)
            render_view(2, k2, k1, race_t, cd)
            pygame.draw.rect(screen, (0, 0, 0), (VW - 2, 0, 4, SH))
            if cd > 0.6:
                text(screen, str(max(1, int(cd))), 90, COL_GOLD,
                     center=(SW // 2, SH // 2))
            elif cd > 0:
                text(screen, "GO !!", 80, (120, 240, 120), center=(SW // 2, SH // 2))
            if paused:
                text(screen, "PAUSE !!", 40, COL_GOLD, center=(SW // 2, SH // 2))

        elif state == "over":
            draw_over(t_state, k1, k2)
            if a1 or a2 or i1 or i2:
                start_race(mode)
                state = "race"
                t_state = 0.0
            elif s1 or s2:
                state = "title"
                t_state = 0.0

        if SHOWFPS and fps_acc > 0:
            text(screen, "%d FPS" % int(frames / max(fps_acc, 1e-6)), 14,
                 (120, 250, 120), topleft=(6, SH - 20))
        pygame.display.flip()

        if AUTOTEST:
            if frames == 400:
                pygame.image.save(screen, "/home/claude/kart_race.png")
            if frames >= 900:
                print("AUTOTEST OK frames=%d avg_fps=%.1f p1(lap=%d wp=%d prog=%.1f) "
                      "p2(lap=%d wp=%d prog=%.1f) state=%s"
                      % (frames, frames / fps_acc, k1.lap, k1.wp, k1.progress,
                         k2.lap, k2.wp, k2.progress, state))
                assert k1.progress > 3, "P1 made no progress"
                assert k2.progress > 3, "CPU made no progress"
                running = False

    pygame.quit()

if __name__ == "__main__":
    main()
