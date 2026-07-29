#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
GAME KING — DEVELOPER/CHIPSET overlay for running GamePaks.

Games own the display while they run, so the launcher can't draw on top of
them (on kmsdrm only one process holds DRM master at a time). Instead the
launcher starts them through this shim, which hooks pygame's flip/update and
paints the HUD from inside the game's own render loop.

    python3 gkchipset.py <game.py> [args...]

Runs the game unchanged if anything here fails — the overlay is never
allowed to take a Pak down with it.
"""

import os, sys, time, runpy

os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")

BASE_DIR  = os.path.dirname(os.path.abspath(__file__))
DEV_FONT  = "Dotrice-Bold-Expanded.otf"
REFRESH   = 0.25          # seconds between panel re-renders
GRN, YEL, CYN, MAG, WHT = ((110, 255, 130), (255, 235, 90), (120, 220, 255),
                           (255, 130, 240), (245, 245, 245))


def _find_font():
    import glob
    names, dirs = [DEV_FONT, os.path.splitext(DEV_FONT)[0] + ".ttf"], \
                  [BASE_DIR, os.path.join(BASE_DIR, "assets")]
    for d in dirs:
        for n in names:
            p = os.path.join(d, n)
            if os.path.isfile(p):
                return p
        for p in sorted(glob.glob(os.path.join(d, "*"))):
            if "dotrice" in os.path.basename(p).lower() and \
                    p.lower().endswith((".otf", ".ttf")):
                return p
    return None


class InGameChipset:
    """Builds four corner panels every REFRESH, blits them every frame."""

    def __init__(self, pygame, title, script):
        self.pg = pygame
        self.title = (title or os.path.basename(script))[:22].upper()
        self.script = os.path.basename(script)
        self.pid = os.getpid()
        self.t0 = time.time()
        self.frames = 0
        self.times = []
        self.next_build = 0.0
        self.panels = []
        self.slow = {}
        self.next_slow = 0.0
        self.font = None
        self.joys = None
        self.pads_ok = True
        self.f3_was = False
        self.on = True

    # --- data ---
    def _font(self):
        if self.font is None:
            path = _find_font()
            try:
                self.font = self.pg.font.Font(path, 12) if path else \
                            self.pg.font.SysFont("dejavusansmono", 12, bold=True)
            except Exception:
                self.font = self.pg.font.Font(None, 14)
        return self.font

    def _fps(self):
        if len(self.times) < 2:
            return 0.0
        span = self.times[-1] - self.times[0]
        return (len(self.times) - 1) / span if span > 0 else 0.0

    def _refresh_slow(self):
        s = {}
        try:
            for line in open("/proc/self/status"):
                if line.startswith("VmRSS"):
                    s["rss"] = "%dM" % (int(line.split()[1]) // 1024)
                    break
        except Exception:
            s["rss"] = "n/a"
        try:
            s["load"] = "%.2f" % os.getloadavg()[0]
        except Exception:
            s["load"] = "n/a"
        try:
            t = int(open("/sys/class/thermal/thermal_zone0/temp").read().strip())
            s["temp"] = "%.1fC" % (t / 1000.0)
        except Exception:
            s["temp"] = "n/a"
        self.slow = s

    def _pads(self):
        if not self.pads_ok:
            return ["PAD n/a"]
        try:
            if self.joys is None:
                if not self.pg.joystick.get_init():
                    self.pg.joystick.init()
                self.joys = [self.pg.joystick.Joystick(i)
                             for i in range(self.pg.joystick.get_count())]
            if not self.joys:
                return ["PAD NONE"]
            out = []
            for ji, j in enumerate(self.joys[:2]):
                hat = j.get_hat(0) if j.get_numhats() else (0, 0)
                held = " ".join(str(b) for b in range(j.get_numbuttons())
                                if j.get_button(b)) or "-"
                ax = " ".join("%+.1f" % j.get_axis(a)
                              for a in range(min(2, j.get_numaxes())))
                out.append("J%d HAT %+d%+d AX %s" % (ji, hat[0], hat[1], ax))
                out.append("   BTN %s" % held[:18])
            return out
        except Exception:
            self.pads_ok = False
            return ["PAD n/a"]

    # --- rendering ---
    def _panel(self, lines, color):
        f = self._font()
        imgs = [(f.render(s, True, color), f.render(s, True, (0, 0, 0)))
                for s in lines if s]
        if not imgs:
            return None
        w = max(i.get_width() for i, _ in imgs) + 2
        h = sum(i.get_height() + 1 for i, _ in imgs) + 2
        surf = self.pg.Surface((w, h), self.pg.SRCALPHA)
        y = 0
        for img, shadow in imgs:
            surf.blit(shadow, (1, y + 1))
            surf.blit(img, (0, y))
            y += img.get_height() + 1
        return surf

    def _build(self, screen):
        now = time.time()
        if now >= self.next_slow:
            self.next_slow = now + 1.0
            self._refresh_slow()
        w, h = screen.get_size()
        sl = self.slow
        tl = self._panel(["DEVELOPER/CHIPSET \u2014 IN GAME",
                          "PAK %s" % self.title,
                          "SRC %s  PID %d" % (self.script[:18], self.pid)], GRN)
        tr = self._panel(["FPS %5.1f" % self._fps(),
                          "F%07d" % self.frames,
                          "%dx%d" % (w, h),
                          "RUN %ds" % int(now - self.t0)], YEL)
        bl = self._panel(["RSS %s  LOAD %s" % (sl.get("rss", "?"), sl.get("load", "?")),
                          "TEMP %s" % sl.get("temp", "?"),
                          "DRV %s" % self.pg.display.get_driver()], CYN)
        br = self._panel(self._pads(), MAG)
        self.panels = []
        if tl: self.panels.append((tl, (4, 4)))
        if tr: self.panels.append((tr, (w - tr.get_width() - 4, 4)))
        if bl: self.panels.append((bl, (4, h - bl.get_height() - 4)))
        if br: self.panels.append((br, (w - br.get_width() - 4,
                                        h - br.get_height() - 4)))

    def _check_toggle(self):
        """F3 toggles in-game. get_pressed() peeks without eating events."""
        try:
            keys = self.pg.key.get_pressed()
            down = bool(keys[self.pg.K_F3])
            if down and not self.f3_was:
                self.on = not self.on
            self.f3_was = down
        except Exception:
            pass

    def draw(self):
        now = time.time()
        self.frames += 1
        self.times.append(now)
        del self.times[:-45]
        self._check_toggle()
        if not self.on:
            return
        screen = self.pg.display.get_surface()
        if screen is None:
            return
        if now >= self.next_build:
            self.next_build = now + REFRESH
            self._build(screen)
        for surf, pos in self.panels:
            screen.blit(surf, pos)


def install(title=None, script=None):
    """Hook pygame's presentation calls. Safe to call before pygame exists."""
    try:
        import pygame
    except Exception:
        return False
    if getattr(pygame.display, "_gk_chipset", None):
        return True
    hud = InGameChipset(pygame, title or os.environ.get("GK_TITLE"),
                        script or os.environ.get("GK_SCRIPT", "?"))
    real_flip, real_update = pygame.display.flip, pygame.display.update

    def flip():
        try:
            hud.draw()
        except Exception:
            pass
        real_flip()

    def update(*args):
        try:
            hud.draw()
        except Exception:
            pass
        # Partial updates would clip the overlay away, so present the lot.
        if args and hud.on:
            real_update()
        else:
            real_update(*args)

    pygame.display.flip = flip
    pygame.display.update = update
    pygame.display._gk_chipset = hud
    return True


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        sys.exit(2)
    script = sys.argv[1]
    sys.argv = sys.argv[1:]
    os.environ.setdefault("GK_SCRIPT", script)
    # A game run normally has its own folder first on sys.path; preserve that.
    sys.path[0] = os.path.dirname(os.path.abspath(script))
    try:
        install(script=script)
    except Exception:
        pass
    runpy.run_path(script, run_name="__main__")


if __name__ == "__main__":
    main()
