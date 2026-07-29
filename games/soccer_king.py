#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
===============================================================================
  SOCCER KING : GOAL FEVER '9X
  A GAME KING exclusive   (c) 199X KINGDOMCOM LTD.  ALL RIGHT RESERVED
  "THE GOAL IS DESTINY !!"
===============================================================================

One-on-one indoor soccer for the Game King (Raspberry Pi, 800x480).
Pure pygame, single file. 90 seconds of destiny. Walls are legal (STREET
RULE). Tie at full time = GOLDEN GOAL until somebody cries.

NEEDS:   python3 -m pip install pygame
RUN:     python3 soccer_king.py               (fullscreen - console mode)
         python3 soccer_king.py --windowed    (bench testing)

PADS:    8BitDo pads in X-INPUT mode (power on with START+X).
           Left stick / d-pad ..... run
           A / B / R1 / R2 ........ KICK (in the direction you run/face)
           START .................. confirm / pause
           START + KICK held ...... exit to Game King menu

KEYBOARD:  P1 = WASD + SPACE          P2 = arrows + RSHIFT

P1 defends the LEFT goal and shoots at the RIGHT one.

SELF-TEST:  GK_AUTOTEST=1 python3 soccer_king.py --windowed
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
MATCH_T  = 90.0
FIELD    = pygame.Rect(30, 60, SW - 60, SH - 100)
GOAL_Y0, GOAL_Y1 = 210, 330
PR, BR   = 15, 9          # player / ball radius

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
pygame.display.set_caption("SOCCER KING — KINGDOMCOM")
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
        SND["kick"]    = _noise(0.09, 0.5)
        SND["wall"]    = _tone(220, 160, 0.06, 0.3)
        SND["whistle"] = _tone(1500, 1500, 0.3, 0.4)
        SND["goal1"]   = _tone(523, 523, 0.15, 0.45)
        SND["goal2"]   = _tone(659, 659, 0.15, 0.45)
        SND["goal3"]   = _tone(784, 1046, 0.4, 0.5)
        SND["ui"]      = _tone(600, 600, 0.05, 0.3)
        SND["win"]     = _tone(523, 784, 0.6, 0.5)
    except pygame.error:
        AUDIO = False

def play(k):
    if AUDIO and k in SND:
        SND[k].play()

def play_goal():
    play("goal1"); play("goal2"); play("goal3")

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

# ----------------------------------------------------------------- entities
class Footballer:
    def __init__(self, pid):
        self.pid = pid
        self.col = COL_P1 if pid == 1 else COL_P2
        self.is_bot = False
        self.x = self.y = 0.0
        self.vx = self.vy = 0.0
        self.fx, self.fy = (1.0, 0.0) if pid == 1 else (-1.0, 0.0)
        self.kick_cd = 0.0
        self.hes = 0.0        # bot hesitation timer

    def name(self):
        return "CPU KEEPER" if self.is_bot else "PLAYER %d" % self.pid

    def reset(self):
        self.x = FIELD.centerx - 160 if self.pid == 1 else FIELD.centerx + 160
        self.y = FIELD.centery
        self.vx = self.vy = 0.0
        self.fx, self.fy = (1.0, 0.0) if self.pid == 1 else (-1.0, 0.0)
        self.kick_cd = 0.0

class Ball:
    def __init__(self):
        self.reset()

    def reset(self):
        self.x, self.y = FIELD.centerx, FIELD.centery
        self.vx = self.vy = 0.0

def clamp_player(p):
    p.x = max(FIELD.left + PR, min(FIELD.right - PR, p.x))
    p.y = max(FIELD.top + PR, min(FIELD.bottom - PR, p.y))

def update_player(p, inp, dt, ball, kick_edge):
    tx, ty = inp["mx"] * 250, inp["my"] * 250
    p.vx += (tx - p.vx) * min(1, 9 * dt)
    p.vy += (ty - p.vy) * min(1, 9 * dt)
    p.x += p.vx * dt
    p.y += p.vy * dt
    clamp_player(p)
    if abs(inp["mx"]) > 0.2 or abs(inp["my"]) > 0.2:
        l = math.hypot(inp["mx"], inp["my"]) or 1
        p.fx, p.fy = inp["mx"] / l, inp["my"] / l
    p.kick_cd = max(0.0, p.kick_cd - dt)
    d = math.hypot(ball.x - p.x, ball.y - p.y)
    if kick_edge and p.kick_cd <= 0 and d < PR + BR + 14:
        ball.vx = p.fx * 470 + p.vx * 0.4
        ball.vy = p.fy * 470 + p.vy * 0.4
        p.kick_cd = 0.3
        play("kick")

def collide_ball(p, ball):
    dx, dy = ball.x - p.x, ball.y - p.y
    d = math.hypot(dx, dy)
    if d < PR + BR and d > 1e-6:
        nx, ny = dx / d, dy / d
        ball.x = p.x + nx * (PR + BR)
        ball.y = p.y + ny * (PR + BR)
        ball.vx += (p.vx - ball.vx) * 0.6 + nx * 60
        ball.vy += (p.vy - ball.vy) * 0.6 + ny * 60

def update_ball(ball, dt):
    """Returns 1 if ball enters right goal (P1 point), 2 for left goal."""
    ball.vx -= ball.vx * min(1, 1.1 * dt)
    ball.vy -= ball.vy * min(1, 1.1 * dt)
    sp = math.hypot(ball.vx, ball.vy)
    if sp > 700:
        ball.vx, ball.vy = ball.vx / sp * 700, ball.vy / sp * 700
    ball.x += ball.vx * dt
    ball.y += ball.vy * dt
    in_mouth = GOAL_Y0 < ball.y < GOAL_Y1
    if ball.x < FIELD.left + BR:
        if in_mouth:
            if ball.x < FIELD.left - 14:
                return 2
        else:
            ball.x = FIELD.left + BR
            ball.vx = abs(ball.vx) * 0.75
            play("wall")
    if ball.x > FIELD.right - BR:
        if in_mouth:
            if ball.x > FIELD.right + 14:
                return 1
        else:
            ball.x = FIELD.right - BR
            ball.vx = -abs(ball.vx) * 0.75
            play("wall")
    if ball.y < FIELD.top + BR:
        ball.y = FIELD.top + BR
        ball.vy = abs(ball.vy) * 0.75
        play("wall")
    if ball.y > FIELD.bottom - BR:
        ball.y = FIELD.bottom - BR
        ball.vy = -abs(ball.vy) * 0.75
        play("wall")
    return 0

def separate(a, b):
    dx, dy = b.x - a.x, b.y - a.y
    d = math.hypot(dx, dy)
    if 1e-6 < d < 2 * PR:
        push = (2 * PR - d) / 2
        ux, uy = dx / d, dy / d
        a.x -= ux * push; a.y -= uy * push
        b.x += ux * push; b.y += uy * push
        clamp_player(a); clamp_player(b)

# ----------------------------------------------------------------- cpu keeper
def bot_input(bot, foe, ball, dt):
    """Bot defends RIGHT goal? No — bot is P2: defends RIGHT, attacks LEFT."""
    own_goal = (FIELD.right, (GOAL_Y0 + GOAL_Y1) / 2)
    tgt_goal = (FIELD.left, (GOAL_Y0 + GOAL_Y1) / 2)
    bot.hes = max(0.0, bot.hes - dt)
    d_ball = math.hypot(ball.x - bot.x, ball.y - bot.y)
    foe_d_ball = math.hypot(ball.x - foe.x, ball.y - foe.y)
    kick = False
    if bot.hes > 0:
        tx, ty = bot.x, bot.y
    elif d_ball < PR + BR + 12:
        ga = math.atan2(tgt_goal[1] - bot.y, tgt_goal[0] - bot.x) + random.gauss(0, 0.12)
        bot.fx, bot.fy = math.cos(ga), math.sin(ga)
        kick = bot.kick_cd <= 0
        tx, ty = ball.x, ball.y
        if random.random() < 0.02:
            bot.hes = random.uniform(0.15, 0.4)
    elif foe_d_ball < d_ball and ball.x > FIELD.centerx - 60:
        # defend: stand between ball and own goal
        tx = ball.x + (own_goal[0] - ball.x) * 0.55
        ty = ball.y + (own_goal[1] - ball.y) * 0.55
    else:
        tx, ty = ball.x, ball.y
    dx, dy = tx - bot.x, ty - bot.y
    d = math.hypot(dx, dy)
    if d < 6:
        mx = my = 0.0
    else:
        mx, my = dx / d * 0.93, dy / d * 0.93
    return {"mx": mx, "my": my, "fire": kick, "start": False}, kick

# ----------------------------------------------------------------- drawing
def draw_pitch():
    screen.fill((30, 90, 40))
    for i, gx in enumerate(range(FIELD.left, FIELD.right, 74)):
        c = (36, 104, 46) if i % 2 == 0 else (30, 90, 40)
        pygame.draw.rect(screen, c, (gx, FIELD.top, 74, FIELD.height))
    pygame.draw.rect(screen, (240, 240, 240), FIELD, 3)
    pygame.draw.line(screen, (240, 240, 240), (FIELD.centerx, FIELD.top),
                     (FIELD.centerx, FIELD.bottom), 3)
    pygame.draw.circle(screen, (240, 240, 240), (FIELD.centerx, FIELD.centery), 58, 3)
    for side in (0, 1):
        gx = FIELD.left if side == 0 else FIELD.right
        bx = 6 if side == 0 else FIELD.right + 2
        pygame.draw.rect(screen, (200, 200, 210), (bx, GOAL_Y0, 22, GOAL_Y1 - GOAL_Y0), 0)
        for yy in range(GOAL_Y0, GOAL_Y1, 8):
            pygame.draw.line(screen, (120, 120, 130), (bx, yy), (bx + 22, yy))
        for xx in range(bx, bx + 22, 8):
            pygame.draw.line(screen, (120, 120, 130), (xx, GOAL_Y0), (xx, GOAL_Y1))
        pygame.draw.line(screen, (250, 250, 250), (gx, GOAL_Y0), (gx, GOAL_Y1), 5)
        box = pygame.Rect(0, 0, 86, 190)
        box.centery = (GOAL_Y0 + GOAL_Y1) // 2
        if side == 0: box.left = FIELD.left
        else: box.right = FIELD.right
        pygame.draw.rect(screen, (240, 240, 240), box, 3)

def draw_footballer(p):
    pygame.draw.ellipse(screen, (20, 50, 25),
                        (int(p.x) - 14, int(p.y) + 8, 28, 10))
    pygame.draw.circle(screen, (10, 10, 10), (int(p.x), int(p.y)), PR + 2)
    pygame.draw.circle(screen, p.col, (int(p.x), int(p.y)), PR)
    pygame.draw.circle(screen, (212, 168, 138), (int(p.x), int(p.y) - 4), 6)
    fx, fy = int(p.x + p.fx * (PR + 5)), int(p.y + p.fy * (PR + 5))
    pygame.draw.circle(screen, (250, 250, 250), (fx, fy), 3)

def draw_ball(ball, t):
    pygame.draw.ellipse(screen, (20, 50, 25),
                        (int(ball.x) - 8, int(ball.y) + 6, 16, 7))
    pygame.draw.circle(screen, (245, 245, 245), (int(ball.x), int(ball.y)), BR)
    pygame.draw.circle(screen, (20, 20, 20), (int(ball.x), int(ball.y)), BR, 1)
    a = t * 4
    pygame.draw.circle(screen, (30, 30, 30),
                       (int(ball.x + math.cos(a) * 4), int(ball.y + math.sin(a) * 4)), 3)

def draw_hud(sc1, sc2, mt, mode, golden):
    text(screen, "P1  %d" % sc1, 26, COL_P1, topleft=(40, 12))
    nm2 = "CPU" if mode == 1 else "P2"
    r = font(26).render("%d  %s" % (sc2, nm2), True, COL_P2)
    screen.blit(font(26).render("%d  %s" % (sc2, nm2), True, (0, 0, 0)),
                (SW - r.get_width() - 38, 14))
    screen.blit(r, (SW - r.get_width() - 40, 12))
    if golden:
        if int(mt * 3) % 2:
            text(screen, "GOLDEN GOAL !!", 24, COL_GOLD, center=(SW // 2, 26))
    else:
        text(screen, "%d" % max(0, math.ceil(mt)), 30, (245, 245, 245),
             center=(SW // 2, 26))

def draw_title(t, menusel):
    screen.fill((14, 22, 16))
    pygame.draw.circle(screen, (24, 40, 26), (SW // 2, 560), 340)
    text(screen, "SOCCER KING", 66, COL_GOLD, center=(SW // 2, 84))
    text(screen, "GOAL FEVER '9X", 26, (220, 220, 230), center=(SW // 2, 140))
    if int(t * 1.6) % 2:
        text(screen, "THE GOAL IS DESTINY !!", 17, (120, 220, 120),
             center=(SW // 2, 180))
    items = ["1 PLAYER  (VS CPU KEEPER)", "2 PLAYER  (MAN VS MAN)"]
    for i, it in enumerate(items):
        c = COL_GOLD if i == menusel else (150, 150, 160)
        pre = "> " if i == menusel else "  "
        text(screen, pre + it, 24, c, center=(SW // 2, 252 + i * 44))
    if len(PADS) < 2:
        text(screen, "PAD 2 NOT FOUND — P2 = ARROW KEYS", 14,
             (130, 140, 130), center=(SW // 2, 360))
    text(screen, "KICK OR START = KICK OFF", 16, (220, 220, 220),
         center=(SW // 2, 398))
    text(screen, "(c) 199X KINGDOMCOM LTD. ALL RIGHT RESERVED", 13,
         (110, 120, 110), center=(SW // 2, 444))
    text(screen, "A GAME KING EXCLUSIVE  *  LICENSED BY NOBODY", 13,
         (110, 120, 110), center=(SW // 2, 462))

# ----------------------------------------------------------------- main
def main():
    state = "title"
    menusel = 0
    navt = 0.0
    mode = 1
    t_state = 0.0
    p1, p2 = Footballer(1), Footballer(2)
    ball = Ball()
    sc1 = sc2 = 0
    mt = MATCH_T
    golden = False
    kickoff = 0.0
    goal_t = 0.0
    goal_who = 0
    paused = False
    frames = 0
    fps_acc = 0.0
    qh = {1: 0.0, 2: 0.0}

    def setup_match(m):
        nonlocal mode, sc1, sc2, mt, golden, paused
        mode = m
        sc1 = sc2 = 0
        mt = MATCH_T
        golden = False
        paused = False
        p2.is_bot = (m == 1)
        do_kickoff()

    def do_kickoff():
        nonlocal kickoff
        p1.reset()
        p2.reset()
        ball.reset()
        kickoff = 1.4 if not AUTOTEST else 0.1
        play("whistle")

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

        if AUTOTEST and state == "play":
            # scripted P1: chase ball, kick toward right goal
            dx, dy = ball.x - p1.x, ball.y - p1.y
            d = math.hypot(dx, dy) or 1
            i1 = {"mx": dx / d, "my": dy / d,
                  "fire": d < PR + BR + 12 and frames % 6 == 0, "start": False}

        f1 = edge(1, "fire", i1["fire"]); s1 = edge(1, "start", i1["start"])
        f2 = edge(2, "fire", i2["fire"]); s2 = edge(2, "start", i2["start"])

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
            if nav and navt <= 0:
                menusel = (menusel + 1) % 2
                navt = 0.25
                play("ui")
            if f1 or f2 or s1 or s2 or (AUTOTEST and frames == 20):
                setup_match(menusel + 1 if not AUTOTEST else 1)
                state = "play"
                t_state = 0.0
            else:
                draw_title(t_state, menusel)

        elif state == "play":
            if s1 or s2:
                paused = not paused
                play("ui")
            if not paused:
                if goal_t > 0:
                    goal_t -= dt
                    if goal_t <= 0:
                        if golden:
                            state = "over"
                            t_state = 0.0
                            play("win")
                        else:
                            do_kickoff()
                elif kickoff > 0:
                    kickoff -= dt
                else:
                    if not golden:
                        mt -= dt
                    if p2.is_bot:
                        i2, bot_kick = bot_input(p2, p1, ball, dt)
                        f2 = bot_kick
                    update_player(p1, i1, dt, ball, f1)
                    update_player(p2, i2, dt, ball, f2)
                    separate(p1, p2)
                    collide_ball(p1, ball)
                    collide_ball(p2, ball)
                    g = update_ball(ball, dt)
                    if AUTOTEST and frames == 300:
                        ball.x, ball.y = FIELD.right - 4, (GOAL_Y0 + GOAL_Y1) / 2
                        ball.vx, ball.vy = 500, 0
                    if g:
                        goal_who = g
                        if g == 1: sc1 += 1
                        else: sc2 += 1
                        goal_t = 2.2
                        play_goal()
                    elif mt <= 0:
                        if sc1 == sc2:
                            golden = True
                        else:
                            state = "over"
                            t_state = 0.0
                            play("win")
            draw_pitch()
            draw_footballer(p1)
            draw_footballer(p2)
            draw_ball(ball, t_state)
            draw_hud(sc1, sc2, mt, mode, golden)
            if kickoff > 0 and goal_t <= 0:
                text(screen, "KICK OFF !!", 36, (245, 245, 245),
                     center=(SW // 2, SH // 2 - 60))
            if goal_t > 0:
                who = "PLAYER 1" if goal_who == 1 else \
                      ("CPU KEEPER" if mode == 1 else "PLAYER 2")
                text(screen, "G O O O O A L !!", 56, COL_GOLD,
                     center=(SW // 2, SH // 2 - 40))
                text(screen, who + " SCORE THE DESTINY !!", 22, (245, 245, 245),
                     center=(SW // 2, SH // 2 + 14))
            if paused:
                text(screen, "PAUSE !!", 40, COL_GOLD, center=(SW // 2, SH // 2))

        elif state == "over":
            screen.fill((10, 14, 10))
            if sc1 > sc2:
                wn, wc = "PLAYER 1", COL_P1
            else:
                wn = "CPU KEEPER" if mode == 1 else "PLAYER 2"
                wc = COL_P2
            text(screen, wn + " IS WINNER !!", 42, wc, center=(SW // 2, 120))
            if int(t_state * 2) % 2:
                text(screen, "CONGRATURATION !! GOAL KING !!", 30, COL_GOLD,
                     center=(SW // 2, 188))
            text(screen, "%d — %d" % (sc1, sc2), 36, (235, 235, 235),
                 center=(SW // 2, 262))
            text(screen, "KICK = REVENGE MATCH      START = TITLE", 18,
                 (200, 200, 210), center=(SW // 2, 380))
            if f1 or f2:
                setup_match(mode)
                state = "play"
                t_state = 0.0
            elif s1 or s2:
                state = "title"
                t_state = 0.0

        if SHOWFPS and fps_acc > 0:
            text(screen, "%d FPS" % int(frames / max(fps_acc, 1e-6)), 14,
                 (120, 250, 120), topleft=(6, SH - 20))
        pygame.display.flip()

        if AUTOTEST:
            if frames == 340:
                pygame.image.save(screen, "/home/claude/soccer_goal.png")
            if frames >= 700:
                print("AUTOTEST OK frames=%d avg_fps=%.1f score=%d-%d "
                      "ball=(%.0f,%.0f) state=%s"
                      % (frames, frames / fps_acc, sc1, sc2, ball.x, ball.y, state))
                assert sc1 + sc2 >= 1, "goal path never triggered"
                running = False

    pygame.quit()

if __name__ == "__main__":
    main()
