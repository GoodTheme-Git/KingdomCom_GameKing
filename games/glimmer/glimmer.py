#!/usr/bin/env python3
"""
GLIMMER
British Innovation Electrical  ·  Game King / GS1  ·  KDS

A quiet co-op sky-lighting game for 1-2 pads.
No timer. No fail state. Nothing you can lose.

  left stick / d-pad   drift
  A                    gather pulse
  START                finish (and see your sky)

Run:  python3 glimmer.py            (fullscreen, console)
      python3 glimmer.py --window   (1280x720, laptop)
"""

import math
import os
import random
import sys

import pygame

# console dev overlay shim, if it happens to be on the path
try:
    import gkchipset  # noqa: F401
except Exception:
    pass


# ----------------------------------------------------------------- palette --
BG_TOP = (8, 10, 26)
BG_BOT = (34, 20, 48)
GLIM_COL = (255, 200, 112)
BEACON_COL = (140, 214, 255)
LANTERN_COLS = [(120, 232, 255), (255, 138, 190)]
INK = (222, 230, 255)
DIM = (120, 132, 170)

TRAIL_DIV = 2          # trail/glow layer runs at 1/2 res, then upscales
MAX_CARRY = 6
TARGET_GLIMS = 26
GATHER_RADIUS = 210.0
GATHER_COOLDOWN = 1.1
GATHER_TIME = 0.4

DEADZONE = 0.28
GATHER_BUTTONS = (0, 1)          # A on either pad layout, no config needed
START_BUTTONS = (6, 7, 9, 11)


# ------------------------------------------------------------------ glows ---
_GLOW_CACHE = {}


def glow(radius, colour):
    """Pre-rendered radial glow, blitted with BLEND_ADD."""
    radius = max(2, int(radius))
    key = (radius, colour)
    surf = _GLOW_CACHE.get(key)
    if surf is not None:
        return surf
    surf = pygame.Surface((radius * 2, radius * 2))
    steps = 16
    for i in range(steps, 0, -1):
        t = i / steps
        f = (1.0 - t) ** 2
        col = (int(colour[0] * f), int(colour[1] * f), int(colour[2] * f))
        pygame.draw.circle(surf, col, (radius, radius), max(1, int(radius * t)))
    pygame.draw.circle(surf, colour, (radius, radius), max(1, radius // 6))
    _GLOW_CACHE[key] = surf
    return surf


def blit_glow(dest, radius, colour, pos):
    g = glow(radius, colour)
    dest.blit(g, (pos[0] - g.get_width() // 2, pos[1] - g.get_height() // 2),
              special_flags=pygame.BLEND_ADD)


def blit_glow_t(dest, radius, colour, pos, div=1):
    """Glow into the reduced-resolution trail layer."""
    blit_glow(dest, radius / div, colour, (int(pos[0] / div), int(pos[1] / div)))


def load_font(size):
    here = os.path.dirname(os.path.abspath(__file__))
    for name in ("Dotrice-Bold-Expanded.otf", "Dotrice.otf"):
        path = os.path.join(here, name)
        if os.path.exists(path):
            try:
                return pygame.font.Font(path, size)
            except Exception:
                pass
    return pygame.font.Font(None, int(size * 1.15))


# ----------------------------------------------------------------- actors ---
class Glim:
    __slots__ = ("x", "y", "vx", "vy", "phase", "held_by", "orbit")

    def __init__(self, w, h):
        edge = random.random()
        if edge < 0.5:
            self.x = random.uniform(-40, w + 40)
            self.y = -30 if random.random() < 0.5 else h + 30
        else:
            self.x = -30 if random.random() < 0.5 else w + 30
            self.y = random.uniform(-40, h + 40)
        self.vx = random.uniform(-18, 18)
        self.vy = random.uniform(-18, 18)
        self.phase = random.uniform(0, math.tau)
        self.held_by = None
        self.orbit = 0.0

    def update(self, dt, w, h):
        self.phase += dt * 1.7
        self.x += (self.vx + math.cos(self.phase) * 14) * dt
        self.y += (self.vy + math.sin(self.phase * 0.8) * 14) * dt
        return -90 < self.x < w + 90 and -90 < self.y < h + 90


class Lantern:
    def __init__(self, index, pos, joy, scale):
        self.index = index
        self.colour = LANTERN_COLS[index % len(LANTERN_COLS)]
        self.x, self.y = pos
        self.vx = self.vy = 0.0
        self.joy = joy
        self.scale = scale
        self.carried = []
        self.cool = 0.0
        self.pulse = 0.0
        self.bob = random.uniform(0, math.tau)

    # -- input -------------------------------------------------------------
    def read_axes(self, keys):
        dx = dy = 0.0
        if self.joy is not None:
            try:
                ax = self.joy.get_axis(0)
                ay = self.joy.get_axis(1)
                if abs(ax) > DEADZONE:
                    dx += ax
                if abs(ay) > DEADZONE:
                    dy += ay
                if self.joy.get_numhats():
                    hx, hy = self.joy.get_hat(0)
                    dx += hx
                    dy -= hy
            except Exception:
                pass
        elif keys is not None:
            dx += keys[pygame.K_d] or keys[pygame.K_RIGHT]
            dx -= keys[pygame.K_a] or keys[pygame.K_LEFT]
            dy += keys[pygame.K_s] or keys[pygame.K_DOWN]
            dy -= keys[pygame.K_w] or keys[pygame.K_UP]
        mag = math.hypot(dx, dy)
        if mag > 1.0:
            dx, dy = dx / mag, dy / mag
        return dx, dy

    def gather(self):
        if self.cool <= 0.0:
            self.cool = GATHER_COOLDOWN
            self.pulse = GATHER_TIME
            return True
        return False

    # -- sim ---------------------------------------------------------------
    def update(self, dt, w, h, keys):
        dx, dy = self.read_axes(keys)
        speed = 1150.0 * self.scale
        self.vx += dx * speed * dt
        self.vy += dy * speed * dt
        damp = 0.86 ** (dt * 60)
        self.vx *= damp
        self.vy *= damp
        self.x += self.vx * dt
        self.y += self.vy * dt

        pad = 24 * self.scale
        self.x = min(max(self.x, pad), w - pad)
        self.y = min(max(self.y, pad), h - pad)

        self.bob += dt * 2.2
        self.cool = max(0.0, self.cool - dt)
        self.pulse = max(0.0, self.pulse - dt)

        for i, g in enumerate(self.carried):
            g.orbit += dt * 2.4
            r = (30 + i * 4) * self.scale
            a = g.orbit + i * (math.tau / MAX_CARRY)
            g.x = self.x + math.cos(a) * r
            g.y = self.y + math.sin(a) * r * 0.7

    @property
    def full(self):
        return len(self.carried) >= MAX_CARRY


class Spark:
    __slots__ = ("x", "y", "vx", "vy", "life", "max_life", "colour", "size")

    def __init__(self, x, y, colour, scale, spread=170.0):
        a = random.uniform(0, math.tau)
        s = random.uniform(0.25, 1.0) * spread * scale
        self.x, self.y = x, y
        self.vx = math.cos(a) * s
        self.vy = math.sin(a) * s
        self.max_life = self.life = random.uniform(0.4, 1.1)
        self.colour = colour
        self.size = random.uniform(3, 8) * scale

    def update(self, dt):
        self.life -= dt
        self.x += self.vx * dt
        self.y += self.vy * dt
        self.vx *= 0.94
        self.vy *= 0.94
        return self.life > 0


# ------------------------------------------------------------------- game ---
class Glimmer:
    def __init__(self, screen):
        self.screen = screen
        self.w, self.h = screen.get_size()
        self.scale = self.h / 720.0
        self.tw, self.th = self.w // TRAIL_DIV, self.h // TRAIL_DIV
        self.trail = pygame.Surface((self.tw, self.th))
        self.trail_up = pygame.Surface((self.w, self.h))
        self.sky = self.build_gradient()          # gradient + baked stars
        self.font_big = load_font(int(44 * self.scale))
        self.font = load_font(int(24 * self.scale))
        self.font_small = load_font(int(18 * self.scale))

        self.beacon = (self.w * 0.5, self.h * 0.78)
        self.beacon_r = 46 * self.scale
        self.beacon_pulse = 0.0
        self.t = 0.0
        self.stars = 0
        self.flash = 0.0
        self.rings = []          # (x, y, radius, max_radius, colour)

        self.glims = [Glim(self.w, self.h) for _ in range(TARGET_GLIMS)]
        for g in self.glims:
            g.x = random.uniform(0, self.w)
            g.y = random.uniform(0, self.h)
        self.sparks = []

        self.lanterns = self.make_lanterns()
        self.finishing = False
        self.fade = 0.0

    # -- setup -------------------------------------------------------------
    def build_gradient(self):
        surf = pygame.Surface((self.w, self.h))
        for y in range(self.h):
            t = y / max(1, self.h - 1)
            col = (int(BG_TOP[0] + (BG_BOT[0] - BG_TOP[0]) * t),
                   int(BG_TOP[1] + (BG_BOT[1] - BG_TOP[1]) * t),
                   int(BG_TOP[2] + (BG_BOT[2] - BG_TOP[2]) * t))
            pygame.draw.line(surf, col, (0, y), (self.w, y))
        return surf

    def make_lanterns(self):
        pygame.joystick.init()
        joys = []
        for i in range(min(2, pygame.joystick.get_count())):
            j = pygame.joystick.Joystick(i)
            try:
                j.init()
            except Exception:
                pass
            joys.append(j)
        if not joys:
            joys = [None]          # keyboard fallback
        spots = [(self.w * 0.38, self.h * 0.5), (self.w * 0.62, self.h * 0.5)]
        return [Lantern(i, spots[i], j, self.scale) for i, j in enumerate(joys)]

    # -- events ------------------------------------------------------------
    def handle(self, ev):
        if ev.type == pygame.QUIT:
            return False
        if ev.type == pygame.KEYDOWN:
            if ev.key in (pygame.K_ESCAPE, pygame.K_RETURN):
                self.finishing = True
            elif ev.key == pygame.K_SPACE:
                self.do_gather(self.lanterns[0])
        if ev.type == pygame.JOYBUTTONDOWN:
            if ev.button in START_BUTTONS:
                self.finishing = True
            elif ev.button in GATHER_BUTTONS:
                for lan in self.lanterns:
                    if lan.joy is not None and lan.joy.get_instance_id() == ev.instance_id:
                        self.do_gather(lan)
        return True

    def do_gather(self, lan):
        if lan.gather():
            self.rings.append([lan.x, lan.y, 0.0,
                               GATHER_RADIUS * self.scale, lan.colour])

    # -- sim ---------------------------------------------------------------
    def update(self, dt):
        self.t += dt
        self.beacon_pulse = (self.beacon_pulse + dt * 1.4) % math.tau
        self.flash = max(0.0, self.flash - dt * 2.2)
        keys = pygame.key.get_pressed()

        for lan in self.lanterns:
            lan.update(dt, self.w, self.h, keys if lan.joy is None else None)

        # rings
        for r in self.rings:
            r[2] += r[3] * 3.2 * dt
        self.rings = [r for r in self.rings if r[2] < r[3]]

        # free glims
        alive = []
        for g in self.glims:
            if g.held_by is not None:
                continue
            if not g.update(dt, self.w, self.h):
                continue
            alive.append(g)

        # gather pull + pickup
        catch = 34 * self.scale
        for lan in self.lanterns:
            pulling = lan.pulse > 0.0
            for g in alive:
                if g.held_by is not None:
                    continue
                dx, dy = lan.x - g.x, lan.y - g.y
                d = math.hypot(dx, dy) or 1.0
                if pulling and d < GATHER_RADIUS * self.scale and not lan.full:
                    pull = (1.0 - d / (GATHER_RADIUS * self.scale)) * 1500 * self.scale
                    g.x += dx / d * pull * dt
                    g.y += dy / d * pull * dt
                if d < catch and not lan.full:
                    g.held_by = lan
                    g.orbit = random.uniform(0, math.tau)
                    lan.carried.append(g)
                    for _ in range(6):
                        self.sparks.append(Spark(g.x, g.y, GLIM_COL, self.scale, 90))

        self.glims = alive + [g for lan in self.lanterns for g in lan.carried]

        while len([g for g in self.glims if g.held_by is None]) < TARGET_GLIMS:
            self.glims.append(Glim(self.w, self.h))

        # deposit
        for lan in self.lanterns:
            if not lan.carried:
                continue
            d = math.hypot(lan.x - self.beacon[0], lan.y - self.beacon[1])
            if d < self.beacon_r + 30 * self.scale:
                self.deposit(lan)

        self.sparks = [s for s in self.sparks if s.update(dt)]

        if self.finishing:
            self.fade = min(1.0, self.fade + dt * 0.9)

    def deposit(self, lan):
        n = len(lan.carried)
        for g in lan.carried:
            for _ in range(4):
                self.sparks.append(Spark(g.x, g.y, GLIM_COL, self.scale, 220))
            if g in self.glims:
                self.glims.remove(g)
        lan.carried = []
        self.stars += n
        self.bake_stars(n)
        self.flash = 0.5
        self.rings.append([self.beacon[0], self.beacon[1], 0.0,
                           320 * self.scale, BEACON_COL])
        for _ in range(18):
            self.sparks.append(Spark(self.beacon[0], self.beacon[1],
                                     BEACON_COL, self.scale, 300))

    def bake_stars(self, n):
        tints = ((255, 255, 255), (198, 224, 255), (255, 226, 176))
        for _ in range(n):
            x = random.uniform(self.w * 0.04, self.w * 0.96)
            y = random.uniform(self.h * 0.04, self.h * 0.62)
            col = random.choice(tints)
            r = random.uniform(5, 13) * self.scale
            blit_glow(self.sky, r, col, (int(x), int(y)))

    # -- draw --------------------------------------------------------------
    def draw(self):
        sc = self.screen
        sc.blit(self.sky, (0, 0))

        if self.fade >= 1.0:
            return

        veil = 1.0 - self.fade
        self.trail.fill((7, 7, 9), special_flags=pygame.BLEND_RGB_SUB)

        # beacon
        bp = 1.0 + math.sin(self.beacon_pulse) * 0.12
        D = TRAIL_DIV
        blit_glow_t(self.trail, self.beacon_r * 2.6 * bp, BEACON_COL, self.beacon, D)

        for s in self.sparks:
            f = s.life / s.max_life
            col = (int(s.colour[0] * f), int(s.colour[1] * f), int(s.colour[2] * f))
            blit_glow_t(self.trail, s.size, col, (s.x, s.y), D)

        for g in self.glims:
            r = (9 + math.sin(g.phase * 2) * 2) * self.scale
            blit_glow_t(self.trail, r * 2.2, GLIM_COL, (g.x, g.y), D)

        for lan in self.lanterns:
            r = (26 + len(lan.carried) * 3 + math.sin(lan.bob) * 2) * self.scale
            blit_glow_t(self.trail, r * 2.4, lan.colour, (lan.x, lan.y), D)

        if veil < 1.0:
            self.trail.fill((int(255 * (1 - veil)),) * 3,
                            special_flags=pygame.BLEND_RGB_SUB)
        pygame.transform.scale(self.trail, (self.w, self.h), self.trail_up)
        sc.blit(self.trail_up, (0, 0), special_flags=pygame.BLEND_ADD)

        # rings
        for x, y, r, mx, col in self.rings:
            f = max(0.0, 1.0 - r / mx) * veil
            c = (int(col[0] * f * 0.7), int(col[1] * f * 0.7), int(col[2] * f * 0.7))
            if r > 2:
                pygame.draw.circle(sc, c, (int(x), int(y)), int(r),
                                   max(1, int(2 * self.scale)))

        # beacon core
        pygame.draw.circle(sc, BEACON_COL,
                           (int(self.beacon[0]), int(self.beacon[1])),
                           int(self.beacon_r * bp), max(2, int(3 * self.scale)))

        # lantern cores + carry pips
        for lan in self.lanterns:
            pygame.draw.circle(sc, (255, 255, 255),
                               (int(lan.x), int(lan.y)), int(7 * self.scale))
            for i in range(MAX_CARRY):
                on = i < len(lan.carried)
                px = lan.x - (MAX_CARRY - 1) * 5 * self.scale + i * 10 * self.scale
                py = lan.y + 46 * self.scale
                pygame.draw.circle(sc, lan.colour if on else (60, 66, 92),
                                   (int(px), int(py)),
                                   int(3 * self.scale), 0 if on else 1)

        if self.flash > 0:
            f = int(self.flash * 40)
            sc.fill((f, f, f), special_flags=pygame.BLEND_ADD)

        self.draw_hud(veil)

    def draw_hud(self, veil):
        if veil < 0.4:
            return
        sc = self.screen
        pad = int(28 * self.scale)
        label = self.font.render("STARS", True, DIM)
        count = self.font_big.render(str(self.stars), True, INK)
        sc.blit(label, (pad, pad))
        sc.blit(count, (pad, pad + label.get_height() + int(4 * self.scale)))

        hint_y = self.h - pad - int(26 * self.scale)
        x = pad
        x = self.badge(x, hint_y, "A", "gather")
        self.badge(x + int(24 * self.scale), hint_y, "START", "finish")

    def badge(self, x, y, letter, caption):
        sc = self.screen
        f = self.font_small
        txt = f.render(letter, True, (16, 18, 32))
        w = txt.get_width() + int(16 * self.scale)
        h = txt.get_height() + int(8 * self.scale)
        rect = pygame.Rect(x, y, w, h)
        pygame.draw.rect(sc, INK, rect, border_radius=int(6 * self.scale))
        sc.blit(txt, (x + int(8 * self.scale), y + int(4 * self.scale)))
        cap = f.render(caption, True, DIM)
        sc.blit(cap, (x + w + int(8 * self.scale), y + int(4 * self.scale)))
        return x + w + int(12 * self.scale) + cap.get_width()

    # -- outro -------------------------------------------------------------
    def draw_outro(self, alpha):
        sc = self.screen
        lines = [
            (self.font_big, "GLIMMER", INK),
            (self.font_small, "British Innovation Electrical", DIM),
            (self.font_small, "Game King  ·  GS1  ·  KDS", DIM),
            (None, "", None),
            (self.font, "You lit %d stars." % self.stars, INK),
            (self.font_small, "The sky keeps them.", DIM),
        ]
        total = sum((f.get_height() if f else int(18 * self.scale)) + int(8 * self.scale)
                    for f, _, _ in lines)
        y = self.h * 0.5 - total * 0.5
        for f, text, col in lines:
            if not f:
                y += int(26 * self.scale)
                continue
            surf = f.render(text, True, col)
            surf.set_alpha(int(255 * alpha))
            sc.blit(surf, (self.w * 0.5 - surf.get_width() * 0.5, y))
            y += surf.get_height() + int(8 * self.scale)

        tip = self.font_small.render("A  to leave the sky", True, DIM)
        tip.set_alpha(int(180 * alpha))
        sc.blit(tip, (self.w * 0.5 - tip.get_width() * 0.5, self.h - 70 * self.scale))


def main(argv):
    windowed = "--window" in argv or "-w" in argv
    frames = 0
    if "--frames" in argv:
        frames = int(argv[argv.index("--frames") + 1])

    pygame.init()
    pygame.display.set_caption("GLIMMER")
    if windowed:
        screen = pygame.display.set_mode((1280, 720))
    else:
        try:
            screen = pygame.display.set_mode((0, 0), pygame.FULLSCREEN)
        except pygame.error:
            screen = pygame.display.set_mode((1280, 720))
    pygame.mouse.set_visible(False)

    game = Glimmer(screen)
    clock = pygame.time.Clock()
    running = True
    outro = 0.0
    n = 0

    while running:
        dt = min(clock.tick(60) / 1000.0, 0.05)
        settled = game.finishing and game.fade >= 1.0

        for ev in pygame.event.get():
            if settled and outro > 0.6:
                if ev.type in (pygame.KEYDOWN, pygame.JOYBUTTONDOWN, pygame.QUIT):
                    running = False
            elif not game.handle(ev):
                running = False

        game.update(dt)
        game.draw()

        if settled:
            outro = min(1.0, outro + dt * 1.4)
            game.draw_outro(outro)

        pygame.display.flip()

        n += 1
        if frames and n >= frames:
            running = False

    pygame.quit()
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
