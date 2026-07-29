#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
GAME KING — first-time setup (OOBE)

A graphical wizard for a console with no keyboard: language, timezone, owner,
password, wi-fi, update server, autostart. Driven by pad, touch or keyboard.

    python3 oobe.py                 normal run (fullscreen, scaled 800x480)
    python3 oobe.py --windowed      development window
    python3 oobe.py --dry-run       walk the whole thing, change nothing
    python3 oobe.py --smoke         headless scripted self-test

Standalone by design: it must run before the firmware is known-good, so it
imports nothing from gameking.py.
"""

import os, sys, json, glob, time, shutil, socket, argparse, subprocess, threading

os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")
import pygame

BASE_DIR      = os.path.dirname(os.path.abspath(__file__))
SETTINGS_PATH = os.path.join(BASE_DIR, "settings.json")
LOGICAL       = (800, 480)

OK_BUTTONS    = {0, 1}            # A confirms in either 8BitDo lettering
BACK_BUTTONS  = {2, 3}            # X/Y back — pad layout isn't chosen yet
START_BUTTONS = {6, 7, 9, 11}

BG_TOP, BG_BOT = (6, 14, 34), (18, 62, 110)
WHITE, DIM, ACCENT = (240, 246, 255), (150, 168, 200), (120, 200, 255)
GOOD, BAD, AMBER = (120, 235, 150), (255, 110, 110), (255, 200, 110)

LANGUAGES = [
    ("English (UK)",      "en_GB.UTF-8", "gb"),
    ("English (US)",      "en_US.UTF-8", "us"),
    ("English (Ireland)", "en_IE.UTF-8", "ie"),
    ("Fran\u00e7ais",     "fr_FR.UTF-8", "fr"),
    ("Deutsch",           "de_DE.UTF-8", "de"),
    ("Espa\u00f1ol",      "es_ES.UTF-8", "es"),
]
ZONES = [
    "Europe/London", "Europe/Dublin", "Europe/Paris", "Europe/Berlin",
    "Europe/Madrid", "UTC", "America/New_York", "America/Chicago",
    "America/Denver", "America/Los_Angeles", "Australia/Sydney", "Asia/Tokyo",
]

# ------------------------------------------------------------------ chrome ---
_FONTS = {}

def font(size, bold=False):
    key = (size, bold)
    if key not in _FONTS:
        try:
            _FONTS[key] = pygame.font.SysFont("dejavusans", size, bold=bold)
        except Exception:
            _FONTS[key] = pygame.font.Font(None, size + 4)
    return _FONTS[key]

def brand_font(size):
    key = ("brand", size)
    if key not in _FONTS:
        f = None
        for name in ("Dotrice-Bold-Expanded.otf", "Dotrice-Bold-Expanded.ttf"):
            p = os.path.join(BASE_DIR, name)
            if os.path.isfile(p):
                try:
                    f = pygame.font.Font(p, size)
                    break
                except Exception:
                    pass
        _FONTS[key] = f or font(size, True)
    return _FONTS[key]

def text(surf, s, size, color, pos, bold=False, anchor="topleft", f=None):
    img = (f or font(size, bold)).render(s, True, color)
    r = img.get_rect(**{anchor: pos})
    surf.blit(img, r)
    return r

def ellipsize(s, size, max_w, bold=False):
    f = font(size, bold)
    if f.size(s)[0] <= max_w:
        return s
    while s and f.size(s + "\u2026")[0] > max_w:
        s = s[:-1]
    return s + "\u2026"

def badge(surf, cx, cy, r, label, color):
    pygame.draw.circle(surf, color, (cx, cy), r, 2)
    img = font(int(r * 1.4), True).render(label, True, color)
    surf.blit(img, img.get_rect(center=(cx, cy + 1)))

class Backdrop:
    def __init__(self, size):
        self.w, self.h = size
        col = pygame.Surface((1, self.h))
        for y in range(self.h):
            k = y / max(1, self.h - 1)
            col.set_at((0, y), tuple(int(BG_TOP[i] + (BG_BOT[i] - BG_TOP[i]) * k)
                                     for i in range(3)))
        self.grad = pygame.transform.scale(col, (self.w, self.h))
        self.t = 0.0

    def draw(self, surf, dt):
        self.t += dt
        surf.blit(self.grad, (0, 0))
        import math
        band = pygame.Surface((self.w, self.h), pygame.SRCALPHA)
        for i, (amp, base, alpha) in enumerate(((14, 0.62, 20), (10, 0.74, 14))):
            pts = []
            for x in range(0, self.w + 20, 20):
                k = x / self.w
                y = self.h * base + math.sin(k * 5 + self.t * (0.5 + i * 0.3)) * amp
                pts.append((x, y))
            pts += [(self.w, self.h), (0, self.h)]
            pygame.draw.polygon(band, (255, 255, 255, alpha), pts)
        surf.blit(band, (0, 0))

# --------------------------------------------------------------- keyboard ---
class OnScreenKeyboard:
    """Because the console has a touch panel and two pads, and no keys."""

    LOWER = ["1234567890", "qwertyuiop", "asdfghjkl", "zxcvbnm"]
    UPPER = ["1234567890", "QWERTYUIOP", "ASDFGHJKL", "ZXCVBNM"]
    SYMS  = ["1234567890", "!@#$%^&*()", ":/.-_~+=?", ",;'\"\\|<>"]

    def __init__(self, w, h):
        self.w, self.h = w, h
        self.mode = "lower"
        self.row = self.col = 0
        self.keys = []

    def _rows(self):
        base = {"lower": self.LOWER, "upper": self.UPPER}.get(self.mode, self.SYMS)
        return list(base) + [["SHIFT", "SYM", "SPACE", "DEL", "DONE"]]

    def layout(self, top):
        self.keys = []
        rows = self._rows()
        kw, kh, gap = 58, 40, 6
        for ri, row in enumerate(rows):
            items = list(row) if isinstance(row, str) else row
            widths = [kw if len(k) == 1 else (150 if k == "SPACE" else 96) for k in items]
            total = sum(widths) + gap * (len(items) - 1)
            x = (self.w - total) // 2
            y = top + ri * (kh + gap)
            line = []
            for k, kwid in zip(items, widths):
                line.append((k, pygame.Rect(x, y, kwid, kh)))
                x += kwid + gap
            self.keys.append(line)
        return top + len(rows) * (kh + gap)

    def move(self, dx, dy):
        self.row = max(0, min(len(self.keys) - 1, self.row + dy))
        self.col = max(0, min(len(self.keys[self.row]) - 1, self.col + dx))

    def current(self):
        return self.keys[self.row][self.col][0]

    def press(self, key, value):
        if key == "SHIFT":
            self.mode = "lower" if self.mode == "upper" else "upper"
        elif key == "SYM":
            self.mode = "sym" if self.mode != "sym" else "lower"
        elif key == "SPACE":
            value += " "
        elif key == "DEL":
            value = value[:-1]
        elif key == "DONE":
            return value, True
        else:
            value += key
            if self.mode == "upper":
                self.mode = "lower"
        return value, False

    def hit(self, pos):
        for ri, line in enumerate(self.keys):
            for ci, (k, rect) in enumerate(line):
                if rect.collidepoint(pos):
                    self.row, self.col = ri, ci
                    return k
        return None

    def draw(self, surf):
        for ri, line in enumerate(self.keys):
            for ci, (k, rect) in enumerate(line):
                on = (ri == self.row and ci == self.col)
                pygame.draw.rect(surf, (36, 62, 104) if on else (18, 32, 60),
                                 rect, border_radius=6)
                pygame.draw.rect(surf, ACCENT if on else (60, 84, 128), rect, 1,
                                 border_radius=6)
                label = {"SPACE": "space", "DEL": "\u232b", "DONE": "done",
                         "SHIFT": "\u21e7", "SYM": "?!#"}.get(k, k)
                text(surf, label, 17 if len(k) == 1 else 14,
                     WHITE if on else DIM, rect.center, anchor="center")

# ------------------------------------------------------------------ system ---
def run(cmd, dry, log, timeout=90, shell=False, input_text=None):
    """Run a privileged step. Returns True on success; never raises."""
    pretty = cmd if isinstance(cmd, str) else " ".join(cmd)
    if dry:
        log("[dry] " + pretty, DIM)
        return True
    try:
        p = subprocess.run(cmd, shell=shell, capture_output=True, text=True,
                           timeout=timeout, input=input_text)
        if p.returncode == 0:
            return True
        err = ((p.stderr or p.stdout or "").strip().splitlines() or [""])[0]
        log("  failed: %s" % err[:60], BAD)
        return False
    except Exception as e:
        log("  failed: %s" % str(e)[:60], BAD)
        return False

def wifi_scan():
    if not shutil.which("nmcli"):
        return []
    try:
        p = subprocess.run(["nmcli", "-t", "-f", "SSID,SIGNAL,SECURITY",
                            "device", "wifi", "list", "--rescan", "yes"],
                           capture_output=True, text=True, timeout=40)
    except Exception:
        return []
    seen, out = set(), []
    for line in (p.stdout or "").splitlines():
        bits = line.split(":")
        if len(bits) >= 3 and bits[0] and bits[0] not in seen:
            seen.add(bits[0])
            try:
                sig = int(bits[1] or 0)
            except ValueError:
                sig = 0
            out.append({"ssid": bits[0], "signal": sig,
                        "secure": bool(bits[2].strip())})
    out.sort(key=lambda n: -n["signal"])
    return out[:12]

def current_user():
    return os.environ.get("SUDO_USER") or os.environ.get("USER") or "pi"

def online():
    try:
        s = socket.create_connection(("1.1.1.1", 53), timeout=2)
        s.close()
        return True
    except Exception:
        return False

# ------------------------------------------------------------------ wizard ---
class Wizard:
    STEPS = ["welcome", "language", "timezone", "owner", "password",
             "network", "wifipass", "server", "options", "confirm",
             "apply", "done"]

    def __init__(self, size, dry, smoke=False):
        self.w, self.h = size
        self.dry = dry
        self.smoke = smoke
        self.i = 0
        self.sel = 0
        self.scroll = 0
        self.kb = OnScreenKeyboard(self.w, self.h)
        self.editing = ""
        self.networks = []
        self.scanning = False
        self.log_lines = []
        self.applying = False
        self.applied = False
        self.reboot = False
        self.cfg = {
            "language": LANGUAGES[0], "zone": "Europe/London",
            "owner": "", "password": "", "ssid": "", "wifipass": "",
            "update_url": "", "autostart": True, "power": True,
            "chipset": False,
        }
        self.opts = [("autostart", "Start the console at boot"),
                     ("power", "Allow sleep, restart and shutdown"),
                     ("chipset", "Developer/Chipset mode on by default")]

    # ---- navigation ----
    @property
    def step(self):
        return self.STEPS[self.i]

    def _skip(self, step, forward=True):
        if step == "wifipass":
            net = next((n for n in self.networks if n["ssid"] == self.cfg["ssid"]), None)
            return not (self.cfg["ssid"] and (not net or net["secure"]))
        return False

    def go(self, delta):
        j = self.i
        while True:
            j += delta
            if j <= 0:
                j = 0
                break
            if j >= len(self.STEPS) - 1:
                j = len(self.STEPS) - 1
                break
            if not self._skip(self.STEPS[j], delta > 0):
                break
        self.i = j
        self.sel = self.scroll = 0
        self.kb.mode, self.kb.row, self.kb.col = "lower", 0, 0
        if self.step == "network" and not self.networks and not self.scanning:
            self.start_scan()
        if self.step == "owner":
            self.editing = self.cfg["owner"]
        elif self.step == "password":
            self.editing = self.cfg["password"]
        elif self.step == "wifipass":
            self.editing = self.cfg["wifipass"]
        elif self.step == "server":
            self.editing = self.cfg["update_url"]
        if self.step == "apply" and not self.applying and not self.applied:
            self.start_apply()

    def start_scan(self):
        self.scanning = True
        def worker():
            nets = wifi_scan()
            self.networks = nets
            self.scanning = False
        threading.Thread(target=worker, daemon=True).start()

    # ---- input ----
    def act(self, a):
        s = self.step
        if s in ("owner", "password", "wifipass", "server"):
            self._act_text(a)
            return
        if s == "apply":
            if a in ("ok", "start") and self.applied:
                self.go(1)
            return
        if a == "back":
            self.go(-1)
            return
        if s == "welcome":
            if a in ("ok", "start"):
                self.go(1)
        elif s in ("language", "timezone", "network"):
            n = self._list_len()
            if a == "up":
                self.sel = max(0, self.sel - 1)
            elif a == "down":
                self.sel = min(n - 1, self.sel + 1)
            elif a in ("ok", "start"):
                self._choose()
        elif s == "options":
            if a == "up":
                self.sel = max(0, self.sel - 1)
            elif a == "down":
                self.sel = min(len(self.opts), self.sel + 1)
            elif a == "ok":
                if self.sel < len(self.opts):
                    key = self.opts[self.sel][0]
                    self.cfg[key] = not self.cfg[key]
                else:
                    self.go(1)
            elif a == "start":
                self.go(1)
        elif s == "confirm":
            if a in ("ok", "start"):
                self.go(1)
        elif s == "done":
            if a in ("ok", "start"):
                self.reboot = True

    def _act_text(self, a):
        if a == "up":
            self.kb.move(0, -1)
        elif a == "down":
            self.kb.move(0, 1)
        elif a == "left":
            self.kb.move(-1, 0)
        elif a == "right":
            self.kb.move(1, 0)
        elif a == "ok":
            self.editing, done = self.kb.press(self.kb.current(), self.editing)
            if done:
                self._commit_text()
        elif a == "start":
            self._commit_text()
        elif a == "back":
            self._store_text()
            self.go(-1)

    def _store_text(self):
        key = {"owner": "owner", "password": "password",
               "wifipass": "wifipass", "server": "update_url"}[self.step]
        self.cfg[key] = self.editing

    def _commit_text(self):
        self._store_text()
        self.go(1)

    def type_key(self, ev):
        """Physical keyboard, for development and USB keyboards."""
        if self.step not in ("owner", "password", "wifipass", "server"):
            return False
        if ev.type == pygame.TEXTINPUT:
            self.editing += ev.text
            return True
        if ev.type == pygame.KEYDOWN:
            if ev.key == pygame.K_BACKSPACE:
                self.editing = self.editing[:-1]
                return True
            if ev.key == pygame.K_RETURN:
                self._commit_text()
                return True
        return False

    def _list_len(self):
        return {"language": len(LANGUAGES), "timezone": len(ZONES),
                "network": len(self.networks) + 1}.get(self.step, 0)

    def _choose(self):
        s = self.step
        if s == "language":
            self.cfg["language"] = LANGUAGES[self.sel]
        elif s == "timezone":
            self.cfg["zone"] = ZONES[self.sel]
        elif s == "network":
            if self.sel >= len(self.networks):
                self.cfg["ssid"] = ""          # skip / stay wired
            else:
                self.cfg["ssid"] = self.networks[self.sel]["ssid"]
        self.go(1)

    def touch(self, pos):
        s = self.step
        if s in ("owner", "password", "wifipass", "server"):
            k = self.kb.hit(pos)
            if k:
                self.editing, done = self.kb.press(k, self.editing)
                if done:
                    self._commit_text()
            return
        if s in ("language", "timezone", "network", "options"):
            idx = int((pos[1] - 120) // 34) + self.scroll
            limit = len(self.opts) if s == "options" else self._list_len() - 1
            if 0 <= idx <= limit:
                if idx == self.sel:
                    self.act("ok")
                else:
                    self.sel = idx
            return
        self.act("ok")

    # ---- apply ----
    def log(self, line, color=WHITE):
        self.log_lines.append((line, color))
        del self.log_lines[:-40]

    def start_apply(self):
        self.applying = True
        threading.Thread(target=self._apply, daemon=True).start()

    def _apply(self):
        cfg, dry = self.cfg, self.dry
        user = current_user()
        log = self.log

        log("Applying settings\u2026", ACCENT)
        label, locale, kbd = cfg["language"]
        log("Language: %s" % label)
        if shutil.which("raspi-config"):
            run(["sudo", "raspi-config", "nonint", "do_change_locale", locale],
                dry, log)
            run(["sudo", "raspi-config", "nonint", "do_configure_keyboard", kbd],
                dry, log)
        elif shutil.which("localectl"):
            run(["sudo", "localectl", "set-locale", "LANG=" + locale], dry, log)
            run(["sudo", "localectl", "set-keymap", kbd], dry, log)
        else:
            log("  no locale tool found, skipped", DIM)

        log("Time zone: %s" % cfg["zone"])
        if shutil.which("timedatectl"):
            run(["sudo", "timedatectl", "set-timezone", cfg["zone"]], dry, log)
        else:
            log("  timedatectl missing, skipped", DIM)

        if cfg["owner"]:
            log("Owner: %s" % cfg["owner"])
            if shutil.which("chfn"):
                run(["sudo", "chfn", "-f", cfg["owner"], user], dry, log)

        if cfg["password"]:
            log("Setting password for %s" % user)
            run(["sudo", "chpasswd"], dry, log,
                input_text="%s:%s\n" % (user, cfg["password"]))

        if cfg["ssid"]:
            log("Wi-fi: %s" % cfg["ssid"])
            if shutil.which("nmcli"):
                cmd = ["sudo", "nmcli", "device", "wifi", "connect", cfg["ssid"]]
                if cfg["wifipass"]:
                    cmd += ["password", cfg["wifipass"]]
                if run(cmd, dry, log, timeout=60):
                    log("  connected", GOOD)
            else:
                log("  nmcli missing, skipped", DIM)
        else:
            log("Network: left as-is")

        log("Writing settings.json")
        try:
            data = {}
            if os.path.isfile(SETTINGS_PATH):
                with open(SETTINGS_PATH, "r", encoding="utf-8") as fh:
                    data = json.load(fh)
            if not isinstance(data, dict):
                data = {}
            data["update_url"] = cfg["update_url"]
            data["chipset"] = bool(cfg["chipset"])
            if cfg["owner"]:
                data["owner"] = cfg["owner"]
            if not self.dry:
                with open(SETTINGS_PATH, "w", encoding="utf-8") as fh:
                    json.dump(data, fh, indent=2)
                if os.geteuid() == 0:
                    import pwd
                    try:
                        rec = pwd.getpwnam(user)
                        os.chown(SETTINGS_PATH, rec.pw_uid, rec.pw_gid)
                    except Exception:
                        pass
            log("  ok", GOOD)
        except Exception as e:
            log("  failed: %s" % e, BAD)

        if cfg["autostart"]:
            log("Autostart at boot")
            unit = os.path.join(BASE_DIR, "extras", "gameking.service")
            if os.path.isfile(unit) and shutil.which("systemctl"):
                tmp = "/tmp/gameking.service"
                try:
                    body = open(unit, "r", encoding="utf-8").read()
                    body = body.replace("User=pi", "User=" + user)
                    body = body.replace("/home/pi/gameking", BASE_DIR)
                    if not dry:
                        open(tmp, "w", encoding="utf-8").write(body)
                except Exception as e:
                    log("  failed: %s" % e, BAD)
                    tmp = None
                if tmp:
                    run(["sudo", "cp", tmp, "/etc/systemd/system/gameking.service"],
                        dry, log)
                    run(["sudo", "systemctl", "daemon-reload"], dry, log)
                    if run(["sudo", "systemctl", "enable", "gameking"], dry, log):
                        log("  enabled", GOOD)
            else:
                log("  no unit file or systemd, skipped", DIM)

        if cfg["power"]:
            log("Power controls (sudoers)")
            rule = ("%s ALL=(ALL) NOPASSWD: /sbin/shutdown, /sbin/reboot, "
                    "/usr/bin/systemctl suspend\n" % user)
            try:
                if not dry:
                    open("/tmp/gameking-sudoers", "w", encoding="utf-8").write(rule)
                ok = run(["sudo", "cp", "/tmp/gameking-sudoers",
                          "/etc/sudoers.d/gameking"], dry, log)
                if ok:
                    run(["sudo", "chmod", "0440", "/etc/sudoers.d/gameking"], dry, log)
                    log("  granted", GOOD)
            except Exception as e:
                log("  failed: %s" % e, BAD)

        log("")
        log("Setup complete." if not dry else "Dry run complete \u2014 nothing changed.",
            GOOD)
        self.applied = True
        self.applying = False

    # ---- drawing ----
    def draw(self, surf):
        s = self.step
        head = {"welcome": "Welcome", "language": "Language",
                "timezone": "Time zone", "owner": "Who owns this console?",
                "password": "Set a password", "network": "Network",
                "wifipass": "Wi-fi password", "server": "Update server",
                "options": "Options", "confirm": "Ready to set up",
                "apply": "Setting up", "done": "All done"}[s]
        text(surf, "GAME KING", 20, WHITE, (30, 22), f=brand_font(20))
        text(surf, "first-time setup", 13, DIM, (30, 48))
        if s not in ("welcome", "apply", "done"):
            text(surf, "Step %d of %d" % (self.i, len(self.STEPS) - 3),
                 13, DIM, (self.w - 30, 26), anchor="topright")
        text(surf, head, 27, WHITE, (30, 74), bold=True)
        pygame.draw.line(surf, (70, 110, 170), (30, 110), (self.w - 30, 110))

        getattr(self, "_draw_" + s)(surf)

        hy = self.h - 22
        if s == "apply":
            hint = "" if not self.applied else "A continues"
        elif s in ("owner", "password", "wifipass", "server"):
            hint = "A types \u00b7 Start accepts \u00b7 X back"
        elif s == "options":
            hint = "A toggles \u00b7 Start continues \u00b7 X back"
        elif s == "done":
            hint = "A reboots into the console"
        elif s == "welcome":
            hint = "A begins"
        else:
            hint = "A selects \u00b7 X back"
        if hint:
            badge(surf, 26, hy, 8, "A", DIM)
            text(surf, hint, 13, DIM, (42, hy), anchor="midleft")

    def _draw_welcome(self, surf):
        lines = [
            "This wizard sets up your console: language, time,",
            "who owns it, wi-fi, and how it starts.",
            "",
            "It takes about two minutes. Nothing is changed",
            "until the summary screen at the end.",
        ]
        for i, ln in enumerate(lines):
            text(surf, ln, 17, WHITE if i < 2 else DIM, (30, 150 + i * 26))
        if self.dry:
            text(surf, "DRY RUN \u2014 no changes will be made", 15, AMBER,
                 (30, self.h - 70))

    def _list(self, surf, rows, sel):
        visible = max(4, (self.h - 170) // 34)
        if sel < self.scroll:
            self.scroll = sel
        if sel >= self.scroll + visible:
            self.scroll = sel - visible + 1
        for i, (label, right) in enumerate(rows[self.scroll:self.scroll + visible]):
            idx = self.scroll + i
            y = 120 + i * 34
            on = idx == sel
            if on:
                pygame.draw.rect(surf, (30, 66, 116), (24, y - 3, self.w - 48, 32),
                                 border_radius=6)
            text(surf, ellipsize(label, 18, self.w - 200, on), 18,
                 WHITE if on else DIM, (40, y), bold=on)
            if right:
                text(surf, right, 14, ACCENT if on else DIM,
                     (self.w - 40, y + 3), anchor="topright")
        if len(rows) > visible:
            text(surf, "%d/%d" % (sel + 1, len(rows)), 12, DIM,
                 (self.w - 30, self.h - 44), anchor="topright")

    def _draw_language(self, surf):
        self._list(surf, [(l[0], l[1].split(".")[0]) for l in LANGUAGES], self.sel)

    def _draw_timezone(self, surf):
        now = time.strftime("%H:%M")
        self._list(surf, [(z, now if z == self.cfg["zone"] else "") for z in ZONES],
                   self.sel)

    def _draw_network(self, surf):
        if self.scanning:
            text(surf, "Scanning for networks%s" % ("." * (int(time.time() * 2) % 4)),
                 18, DIM, (40, 140))
            return
        rows = [(n["ssid"], ("%d%%" % n["signal"]) + (" \u25cf" if n["secure"] else ""))
                for n in self.networks]
        rows.append(("Skip \u2014 wired, or set up later", ""))
        if not self.networks:
            text(surf, "No wi-fi networks found." if shutil.which("nmcli")
                 else "nmcli not installed \u2014 network step unavailable.",
                 15, DIM, (40, 120))
            self._list(surf, rows, self.sel)
            return
        self._list(surf, rows, self.sel)

    def _draw_text_entry(self, surf, value, masked, hint):
        shown = ("\u2022" * len(value)) if masked else value
        box = pygame.Rect(30, 122, self.w - 60, 40)
        pygame.draw.rect(surf, (12, 26, 52), box, border_radius=6)
        pygame.draw.rect(surf, ACCENT, box, 1, border_radius=6)
        caret = "_" if int(time.time() * 2) % 2 else " "
        text(surf, ellipsize(shown + caret, 19, box.w - 24), 19, WHITE,
             (box.x + 12, box.centery), anchor="midleft")
        if not value and hint:
            text(surf, hint, 14, DIM, (box.x + 12, box.bottom + 8))
        self.kb.layout(178)
        self.kb.draw(surf)

    def _draw_owner(self, surf):
        self._draw_text_entry(surf, self.editing, False,
                              "Shown on the console. Leave blank to skip.")

    def _draw_password(self, surf):
        self._draw_text_entry(surf, self.editing, True,
                              "For the %s account. Leave blank to keep the current one."
                              % current_user())

    def _draw_wifipass(self, surf):
        self._draw_text_entry(surf, self.editing, True,
                              "Password for %s" % self.cfg["ssid"])

    def _draw_server(self, surf):
        self._draw_text_entry(surf, self.editing, False,
                              "e.g. http://laptop:8000 \u2014 blank if you have none.")

    def _draw_options(self, surf):
        for i, (key, label) in enumerate(self.opts):
            y = 120 + i * 34
            on = i == self.sel
            if on:
                pygame.draw.rect(surf, (30, 66, 116), (24, y - 3, self.w - 48, 32),
                                 border_radius=6)
            boxr = pygame.Rect(40, y + 2, 20, 20)
            pygame.draw.rect(surf, ACCENT if on else DIM, boxr, 1, border_radius=4)
            if self.cfg[key]:
                pygame.draw.line(surf, GOOD, (boxr.x + 4, boxr.centery),
                                 (boxr.centerx - 1, boxr.bottom - 5), 3)
                pygame.draw.line(surf, GOOD, (boxr.centerx - 1, boxr.bottom - 5),
                                 (boxr.right - 3, boxr.y + 4), 3)
            text(surf, label, 18, WHITE if on else DIM, (72, y), bold=on)
        y = 120 + len(self.opts) * 34 + 10
        on = self.sel == len(self.opts)
        if on:
            pygame.draw.rect(surf, (30, 66, 116), (24, y - 3, self.w - 48, 32),
                             border_radius=6)
        text(surf, "Continue", 18, WHITE if on else DIM, (40, y), bold=on)

    def _draw_confirm(self, surf):
        c = self.cfg
        net = c["ssid"] or "unchanged"
        rows = [("Language", c["language"][0]), ("Time zone", c["zone"]),
                ("Owner", c["owner"] or "not set"),
                ("Password", "will be set" if c["password"] else "unchanged"),
                ("Wi-fi", net),
                ("Update server", c["update_url"] or "none"),
                ("Autostart", "yes" if c["autostart"] else "no"),
                ("Power controls", "yes" if c["power"] else "no"),
                ("Chipset mode", "on" if c["chipset"] else "off")]
        for i, (k, v) in enumerate(rows):
            y = 122 + i * 26
            text(surf, k, 15, DIM, (40, y))
            text(surf, ellipsize(str(v), 15, self.w - 260), 15, WHITE, (250, y))
        text(surf, "Press A to apply." if not self.dry
             else "Press A to walk through it (dry run).", 15, AMBER,
             (40, self.h - 62))

    def _draw_apply(self, surf):
        visible = max(4, (self.h - 170) // 22)
        for i, (line, col) in enumerate(self.log_lines[-visible:]):
            text(surf, ellipsize(line, 15, self.w - 60), 15, col, (40, 122 + i * 22))
        if self.applying:
            text(surf, "working%s" % ("." * (int(time.time() * 2) % 4)), 14, DIM,
                 (40, self.h - 52))

    def _draw_done(self, surf):
        lines = ["Your console is ready.", "",
                 "It will start automatically when the Pi boots."
                 if self.cfg["autostart"] else
                 "Start it with:  python3 gameking.py", "",
                 "Press A to reboot now, or B to stay here."]
        for i, ln in enumerate(lines):
            text(surf, ln, 18 if i == 0 else 16, WHITE if i == 0 else DIM,
                 (30, 150 + i * 28), bold=(i == 0))

# -------------------------------------------------------------------- main ---
SMOKE_SCRIPT = ["ok", "down", "ok", "ok", "ok", "start", "start", "start",
                "start", "down", "ok", "start", "ok", "ok", "ok", "ok"]

def main():
    ap = argparse.ArgumentParser(description="Game King first-time setup")
    ap.add_argument("--windowed", action="store_true")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--smoke", action="store_true")
    args = ap.parse_args()

    if args.smoke:
        os.environ["SDL_VIDEODRIVER"] = "dummy"
        os.environ["SDL_AUDIODRIVER"] = "dummy"

    pygame.init()
    pygame.key.set_repeat(350, 120)
    if args.windowed or args.smoke:
        screen = pygame.display.set_mode(LOGICAL, pygame.SCALED | pygame.RESIZABLE)
    else:
        try:
            screen = pygame.display.set_mode(LOGICAL,
                                             pygame.FULLSCREEN | pygame.SCALED)
        except pygame.error:
            screen = pygame.display.set_mode(LOGICAL)
    pygame.display.set_caption("Game King \u2014 first-time setup")
    pygame.mouse.set_visible(bool(args.windowed))

    joys = []
    for i in range(pygame.joystick.get_count()):
        try:
            joys.append(pygame.joystick.Joystick(i))
        except Exception:
            pass

    wiz = Wizard(LOGICAL, args.dry_run or args.smoke, smoke=args.smoke)
    back = Backdrop(LOGICAL)
    clock = pygame.time.Clock()
    hold, held = 0.0, (0, 0)
    frame, si = 0, 0

    while True:
        dt = min(clock.tick(60) / 1000.0, 0.05)
        frame += 1
        for ev in pygame.event.get():
            if ev.type == pygame.QUIT:
                pygame.quit()
                return 1
            if wiz.type_key(ev):
                continue
            if ev.type == pygame.KEYDOWN:
                m = {pygame.K_LEFT: "left", pygame.K_RIGHT: "right",
                     pygame.K_UP: "up", pygame.K_DOWN: "down",
                     pygame.K_RETURN: "ok", pygame.K_SPACE: "ok",
                     pygame.K_ESCAPE: "back", pygame.K_TAB: "start"}
                if ev.key in m:
                    wiz.act(m[ev.key])
            elif ev.type == pygame.JOYBUTTONDOWN:
                if ev.button in OK_BUTTONS:
                    wiz.act("ok")
                elif ev.button in BACK_BUTTONS:
                    wiz.act("back")
                elif ev.button in START_BUTTONS:
                    wiz.act("start")
            elif ev.type == pygame.MOUSEBUTTONDOWN and ev.button == 1:
                wiz.touch(ev.pos)

        dx = dy = 0
        for j in joys:
            try:
                if j.get_numhats():
                    hx, hy = j.get_hat(0)
                    dx, dy = dx or hx, dy or -hy
                if j.get_numaxes() >= 2:
                    if abs(j.get_axis(0)) > 0.5:
                        dx = dx or (1 if j.get_axis(0) > 0 else -1)
                    if abs(j.get_axis(1)) > 0.5:
                        dy = dy or (1 if j.get_axis(1) > 0 else -1)
            except Exception:
                pass
        if (dx, dy) != held:
            held, hold = (dx, dy), 0.32
            for name, on in (("left", dx < 0), ("right", dx > 0),
                             ("up", dy < 0), ("down", dy > 0)):
                if on:
                    wiz.act(name)
        elif held != (0, 0):
            hold -= dt
            if hold <= 0:
                hold = 0.12
                for name, on in (("left", dx < 0), ("right", dx > 0),
                                 ("up", dy < 0), ("down", dy > 0)):
                    if on:
                        wiz.act(name)

        if args.smoke:
            if wiz.step == "done":
                print("OOBE SMOKE OK \u2014 walked %d screens to 'done'"
                      % len(Wizard.STEPS))
                pygame.quit()
                return 0
            if frame % 12 == 0:
                if si < len(SMOKE_SCRIPT):
                    wiz.act(SMOKE_SCRIPT[si])
                    si += 1
                elif si > len(SMOKE_SCRIPT) + 60:
                    print("OOBE SMOKE FAILED \u2014 stuck on '%s'" % wiz.step)
                    pygame.quit()
                    return 1
                else:
                    si += 1

        back.draw(screen, dt)
        wiz.draw(screen)
        pygame.display.flip()

        if wiz.reboot:
            pygame.quit()
            if not wiz.dry:
                subprocess.call(["sudo", "reboot"])
            return 0

if __name__ == "__main__":
    sys.exit(main())
