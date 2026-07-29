#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
GAME KING — KingdomCom(R) Limited — bootleg console firmware
------------------------------------------------------------
Boot ceremony (towers, chime, wordmark) -> cross-media-bar -> GamePaks.

Drop games into ./games :
    something.py            -> listed as "Something"
    mygame/main.py          -> folder Pak
    mygame/game.json        -> {"title": "...", "desc": "..."}

Run:  python3 gameking.py [--windowed] [--smoke]
"""

import os, sys, json, math, time, random, zlib, argparse, subprocess, datetime, tempfile
import struct, glob, platform, socket, threading, hashlib, shutil
import urllib.request

os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")
import pygame

try:
    import numpy as np
except ImportError:
    np = None

# ----------------------------------------------------------------- config ---
BASE_DIR   = os.path.dirname(os.path.abspath(__file__))
GAMES_DIR  = os.path.join(BASE_DIR, "games")
APPS_DIR   = os.path.join(BASE_DIR, "apps")

# Web Store shelf: built-ins below, plus store.json from the update server
# ([{"title","url"}]) merged in when one is configured.
STORE_CATALOG = [
    {"title": "Google", "url": "https://www.google.com"},
    {"title": "YouTube", "url": "https://www.youtube.com"},
    {"title": "Twitch", "url": "https://www.twitch.tv"},
    {"title": "Wikipedia", "url": "https://en.wikipedia.org"},
    {"title": "Internet Archive", "url": "https://archive.org"},
    {"title": "Radio Garden", "url": "https://radio.garden"},
    {"title": "Lichess", "url": "https://lichess.org"},
    {"title": "BBC News", "url": "https://www.bbc.co.uk/news"},
    {"title": "BBC Weather", "url": "https://www.bbc.co.uk/weather"},
    {"title": "OpenStreetMap", "url": "https://www.openstreetmap.org"},
    {"title": "Photopea", "url": "https://www.photopea.com"},
    {"title": "Excalidraw", "url": "https://excalidraw.com"},
    {"title": "Hacker News", "url": "https://news.ycombinator.com"},
    {"title": "Project Gutenberg", "url": "https://www.gutenberg.org"},
    {"title": "Monkeytype", "url": "https://monkeytype.com"},
]

# Seeded into settings.json "webapps" when absent — chromeless kiosk pages.
WEBAPPS_DEFAULT = [
    {"title": "YouTube", "url": "https://www.youtube.com"},
    {"title": "Wikipedia", "url": "https://en.wikipedia.org"},
    {"title": "Internet Archive", "url": "https://archive.org"},
]

FW_NAME    = "GAME KING"
FW_COMPANY = "KingdomCom\u00ae Limited"
FW_BUILD    = "1.2.3"
FW_CODENAME = "Anywaysies Watch"
# codename record: 1.0.0-1.1.7 "Publice Relishing" \u00b7 1.1.8-1.1.9 "Monking Pillow"
FW_VERSION  = "bootleg firmware %s \u00b7 %s" % (FW_BUILD, FW_CODENAME)
FW_LEGAL   = "\u00a92004\u20132026 KingdomCom\u00ae Limited \u00b7 Torbay"

SETTINGS_PATH = os.path.join(BASE_DIR, "settings.json")

# System -> UI size. The console renders at the chosen logical resolution and
# scales to the display, so smaller numbers mean a bigger interface.
UI_SIZES = [
    ("small",  "Small",       (1000, 600)),
    ("normal", "Normal",      (800, 480)),
    ("large",  "Large",       (700, 420)),
    ("xlarge", "Extra large", (600, 360)),
]

def load_settings():
    try:
        with open(SETTINGS_PATH, "r", encoding="utf-8") as fh:
            s = json.load(fh)
        if not isinstance(s, dict):
            s = {}
    except Exception:
        s = {}
    if s.get("ui_size") not in [k for k, _, _ in UI_SIZES]:
        s["ui_size"] = "normal"
    s["chipset"] = bool(s.get("chipset", False))
    if not isinstance(s.get("update_url"), str):
        s["update_url"] = DEFAULT_UPDATE_URL
    if s.get("pad_layout") not in ("xbox", "nintendo"):
        s["pad_layout"] = "xbox"
    s["disk_autorun"] = bool(s.get("disk_autorun", True))
    if not isinstance(s.get("webapps"), list):
        s["webapps"] = [dict(w) for w in WEBAPPS_DEFAULT]
    return s

def save_settings(s):
    try:
        with open(SETTINGS_PATH, "w", encoding="utf-8") as fh:
            json.dump(s, fh, indent=2)
    except Exception:
        pass

def ui_size_entry(s):
    key = s.get("ui_size", "normal")
    for k, label, size in UI_SIZES:
        if k == key:
            return k, label, size
    return UI_SIZES[1]

# 8BitDo Pro 2 / SN30 Pro: mappings depend on the mode switch.
# If OK/BACK feel swapped on yours, swap these two sets.
OK_BUTTONS    = {0}             # "A" in X-input mode
BACK_BUTTONS  = {1}             # "B"
START_BUTTONS = {6, 7, 9, 11}   # start, across modes

# On-screen hint labels. A confirms, B backs, always — the Pad layout
# setting (System) decides which physical index carries the letter A.
BTN_LABEL_OK   = "A"
BTN_LABEL_BACK = "B"

def pad_buttons(settings):
    """(ok_set, back_set) for the configured layout. Xbox: A at index 0.
    Nintendo (8BitDo Switch/D-input modes): A at index 1."""
    if settings.get("pad_layout") == "nintendo":
        return BACK_BUTTONS, OK_BUTTONS
    return OK_BUTTONS, BACK_BUTTONS

AXIS_DEADZONE    = 0.5
NAV_REPEAT_FIRST = 0.35
NAV_REPEAT       = 0.13

# The pad's home/guide button (heart on the 8BitDo, glowing orb on an Xbox
# pad) kills the running game and returns to the console. Read straight from
# /dev/input as evdev BTN_MODE; add codes here if yours differs (evtest).
GUIDE_CODES = {316}

# Boot audio, looked for next to gameking.py (then ./assets). Missing or
# undecodable -> the synthesized ceremony plays instead.
MUSIC_BOOT     = "start.mp3"
MUSIC_BOOT_DEV = "boot_alt.mp3"

# Firmware update server (overridden by "update_url" in settings.json).
# Serves manifest.json + the firmware file; see extras/make_release.py.
DEFAULT_UPDATE_URL = ""

# Developer/Chipset overlay typeface, looked for next to gameking.py (then
# ./assets). Missing -> falls back to a mono system font.
DEV_FONT = "Dotrice-Bold-Expanded.otf"

# XMB monthly tint (KingdomCom calendar, not Sony's — we lost that memo)
MONTH_THEMES = {
    1:  ((10, 16, 40),  (40, 60, 110)),   # frost
    2:  ((26, 12, 40),  (80, 40, 110)),   # violet
    3:  ((6, 30, 26),   (30, 100, 70)),   # spring
    4:  ((40, 14, 30),  (140, 60, 90)),   # blossom
    5:  ((8, 34, 18),   (40, 120, 60)),   # meadow
    6:  ((6, 26, 44),   (30, 110, 150)),  # shallows
    7:  ((4, 22, 48),   (20, 90, 170)),   # open water
    8:  ((36, 22, 6),   (170, 110, 30)),  # gold
    9:  ((28, 14, 8),   (150, 80, 40)),   # harvest
    10: ((22, 8, 8),    (130, 40, 40)),   # ember
    11: ((14, 14, 22),  (70, 70, 100)),   # fog
    12: ((6, 14, 34),   (60, 40, 130)),   # midwinter
}

# ------------------------------------------------------------------ utils ---
def clamp(v, a, b): return a if v < a else (b if v > b else v)
def lerp(a, b, t):  return a + (b - a) * t

def approach(cur, target, dt, speed=10.0):
    return cur + (target - cur) * clamp(dt * speed, 0.0, 1.0)

def crc_hue(s):
    return (zlib.crc32(s.encode("utf-8")) % 360) / 360.0

def hsv(h, s, v):
    import colorsys
    r, g, b = colorsys.hsv_to_rgb(h % 1.0, s, v)
    return (int(r * 255), int(g * 255), int(b * 255))

def human_size(n):
    for u in ("B", "K", "M", "G", "T"):
        if n < 1024:
            return "%d%s" % (n, u)
        n //= 1024
    return "lots"

def primary_ip():
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("10.255.255.255", 1))   # no packet actually sent
        ip = s.getsockname()[0]
        s.close()
        return ip
    except Exception:
        return "n/a"

_FONT_CACHE = {}
def font(size, bold=False):
    key = (size, bold)
    if key not in _FONT_CACHE:
        try:
            _FONT_CACHE[key] = pygame.font.SysFont("dejavusans", size, bold=bold)
        except Exception:
            _FONT_CACHE[key] = pygame.font.Font(None, size + 4)
    return _FONT_CACHE[key]

DEV_FONT_STATUS = "not resolved yet"

def _dev_font_candidates():
    """Exact names first (otf then ttf twin), then anything dotrice-ish,
    across the launcher dir, ./assets and the cwd. Case-insensitive."""
    stem = os.path.splitext(DEV_FONT)[0]
    names = [DEV_FONT, stem + ".ttf"]
    dirs = [BASE_DIR, os.path.join(BASE_DIR, "assets"), os.getcwd()]
    out = []
    for d in dirs:
        for n in names:
            out.append(os.path.join(d, n))
        try:
            for f in sorted(os.listdir(d)):
                if "dotrice" in f.lower() and f.lower().endswith((".otf", ".ttf")):
                    out.append(os.path.join(d, f))
        except OSError:
            pass
    seen, uniq = set(), []
    for p in out:
        rp = os.path.normpath(p)
        if rp not in seen:
            seen.add(rp)
            uniq.append(rp)
    return uniq

def dev_font(size):
    global DEV_FONT_STATUS
    key = ("dev", size)
    if key not in _FONT_CACHE:
        f = None
        err = None
        for p in _dev_font_candidates():
            if os.path.isfile(p):
                try:
                    f = pygame.font.Font(p, size)
                    DEV_FONT_STATUS = os.path.basename(p)
                    break
                except Exception as e:
                    err = "%s: %s" % (os.path.basename(p), e)
        if f is None:
            DEV_FONT_STATUS = "FALLBACK \u2014 " + (err or "no dotrice file beside gameking.py")
            try:
                f = pygame.font.SysFont("dejavusansmono", size, bold=True)
            except Exception:
                f = pygame.font.Font(None, size + 2)
        _FONT_CACHE[key] = f
    return _FONT_CACHE[key]

def text(surface, s, size, color, pos, bold=False, alpha=255, anchor="topleft"):
    surf = font(size, bold).render(s, True, color)
    if alpha < 255:
        surf.set_alpha(alpha)
    rect = surf.get_rect(**{anchor: pos})
    surface.blit(surf, rect)
    return rect

def wrap_text(s, size, bold, max_w):
    words, lines, cur = s.split(), [], ""
    f = font(size, bold)
    for w in words:
        trial = (cur + " " + w).strip()
        if f.size(trial)[0] <= max_w:
            cur = trial
        else:
            if cur: lines.append(cur)
            cur = w
    if cur: lines.append(cur)
    return lines

# -------------------------------------------------------------------- sfx ---
class Sfx:
    """Runtime-synthesised audio. No numpy or no mixer -> dignified silence."""
    SR = 44100

    def __init__(self):
        self.ok = self.back = self.tick = self.pad = self.chime = None
        if np is None or not pygame.mixer.get_init():
            return
        try:
            self.tick  = self._make(self._blip(1250, 0.03, 0.18))
            self.ok    = self._make(self._twotone())
            self.back  = self._make(self._blip(430, 0.06, 0.20))
            self.pad   = self._make(self._bootpad())
            self.chime = self._make(self._bootchime())
        except Exception:
            pass

    def play(self, name):
        s = getattr(self, name, None)
        if s:
            try: s.play()
            except Exception: pass

    # --- synthesis ---
    def _env(self, n, a, r):
        e = np.ones(n)
        na, nr = max(1, int(n * a)), max(1, int(n * r))
        e[:na] = np.linspace(0, 1, na)
        e[-nr:] *= np.linspace(1, 0, nr)
        return e

    def _blip(self, f, dur, vol):
        t = np.linspace(0, dur, int(self.SR * dur), False)
        w = np.sin(2 * np.pi * f * t) * self._env(len(t), 0.1, 0.6) * vol
        return w

    def _twotone(self):
        return np.concatenate([self._blip(880, 0.05, 0.22), self._blip(1318, 0.09, 0.22)])

    def _bootpad(self):
        dur = 6.5
        t = np.linspace(0, dur, int(self.SR * dur), False)
        w = np.zeros_like(t)
        for f, v in ((110, .30), (165, .22), (220, .20), (275, .10)):
            w += np.sin(2 * np.pi * f * t + np.sin(t * 0.7) * 0.4) * v
        w *= self._env(len(t), 0.45, 0.35) * 0.30
        return w

    def _bootchime(self):
        dur = 2.4
        t = np.linspace(0, dur, int(self.SR * dur), False)
        thump = np.sin(2 * np.pi * 70 * t) * np.exp(-t * 5.0) * 0.6
        bell = np.zeros_like(t)
        for f, v in ((1568, .5), (2350, .25), (3140, .12)):
            bell += np.sin(2 * np.pi * f * t) * v
        bell *= np.exp(-t * 3.2) * 0.35
        return (thump + bell) * 0.8

    def _make(self, w):
        w = np.clip(w, -1, 1)
        pcm = (w * 32767).astype(np.int16)
        stereo = np.ascontiguousarray(np.column_stack([pcm, pcm]))
        return pygame.sndarray.make_sound(stereo)

# ------------------------------------------------------------------ games ---
class Game:
    def __init__(self, title, desc, script, cwd):
        self.title, self.desc, self.script, self.cwd = title, desc, script, cwd

def _prettify(name):
    return name.replace("_", " ").replace("-", " ").strip().title()

def scan_dir(root, default_desc="A KingdomCom GamePak."):
    games = []
    if not os.path.isdir(root):
        os.makedirs(root, exist_ok=True)
    for entry in sorted(os.listdir(root)):
        if entry.startswith(("_", ".")):
            continue
        full = os.path.join(root, entry)
        if os.path.isfile(full) and entry.endswith(".py"):
            games.append(Game(_prettify(entry[:-3]), default_desc, full, root))
        elif os.path.isdir(full):
            title, desc = _prettify(entry), default_desc
            j = {}
            meta = os.path.join(full, "game.json")
            if os.path.isfile(meta):
                try:
                    with open(meta, "r", encoding="utf-8") as fh:
                        j = json.load(fh)
                    title = j.get("title", title)
                    desc = j.get("desc", desc)
                except Exception:
                    j = {}
                    desc = "game.json unreadable. EXEPTION!! adjacent."
            # entry resolution: main.py, then game.json "entry", then a lone .py
            script = None
            if os.path.isfile(os.path.join(full, "main.py")):
                script = os.path.join(full, "main.py")
            elif isinstance(j.get("entry"), str) and \
                    os.path.isfile(os.path.join(full, j["entry"])):
                script = os.path.join(full, j["entry"])
            else:
                pys = [n for n in os.listdir(full)
                       if n.endswith(".py") and not n.startswith(("_", "."))]
                if len(pys) == 1:
                    script = os.path.join(full, pys[0])
            if script:
                games.append(Game(title, desc, script, full))
    games.sort(key=lambda g: g.title.lower())
    return games

def scan_games():
    return scan_dir(GAMES_DIR)

def scan_apps():
    return scan_dir(APPS_DIR, "A KingdomCom applet.")

# ------------------------------------------------------------------ media ---
# A volume is a Game King disk if its label is GAMEKING, or if it carries a
# GAMEKING.DSK marker at its root (for media you can't relabel).
MEDIA_LABEL  = "GAMEKING"
MEDIA_MARKER = "GAMEKING.DSK"

def media_roots():
    env = os.environ.get("GK_MEDIA_ROOTS")
    if env:
        return [p for p in env.split(os.pathsep) if p]
    return ["/media", "/run/media", "/mnt", "/media/" + (os.environ.get("USER") or "pi")]

def _mount_table():
    """{device: mountpoint} from /proc/mounts, octal escapes decoded."""
    out = {}
    try:
        with open("/proc/mounts", "r", encoding="utf-8", errors="replace") as fh:
            for line in fh:
                bits = line.split()
                if len(bits) >= 2:
                    mp = bits[1].replace("\\040", " ").replace("\\011", "\t")
                    out[os.path.realpath(bits[0])] = mp
    except OSError:
        pass
    return out

def _is_disk_volume(path):
    if os.path.basename(path).upper() == MEDIA_LABEL:
        return True
    try:
        return any(n.upper() == MEDIA_MARKER for n in os.listdir(path))
    except OSError:
        return False

def try_automount():
    """Mount a labelled volume the desktop stack hasn't picked up.

    /dev/disk/by-label/GAMEKING covers USB and ISO9660 alike, so optical and
    flash take the same path. udisksctl handles removable media unprivileged
    via polkit; failures are simply not our disk today.
    """
    link = "/dev/disk/by-label/" + MEDIA_LABEL
    if not os.path.exists(link):
        return None
    dev = os.path.realpath(link)
    mounted = _mount_table()
    if dev in mounted:
        return mounted[dev]
    udisks = shutil.which("udisksctl")
    if not udisks:
        return None
    try:
        p = subprocess.run([udisks, "mount", "-b", dev], capture_output=True,
                           text=True, timeout=25)
    except Exception:
        return None
    if p.returncode == 0:
        for token in (p.stdout or "").strip().rstrip(".").split():
            if token.startswith("/") and os.path.isdir(token):
                return token
    return _mount_table().get(dev)

def find_disks():
    """Mounted Game King volumes, deduplicated, most recent mounts first."""
    found, seen = [], set()
    auto = try_automount()
    if auto and os.path.isdir(auto):
        found.append(auto)
        seen.add(os.path.realpath(auto))
    for mp in _mount_table().values():
        rp = os.path.realpath(mp)
        if rp not in seen and os.path.isdir(mp) and _is_disk_volume(mp):
            found.append(mp)
            seen.add(rp)
    for root in media_roots():
        for pattern in ("*", "*/*"):
            try:
                cands = glob.glob(os.path.join(root, pattern))
            except OSError:
                continue
            for p in cands:
                rp = os.path.realpath(p)
                if rp not in seen and os.path.isdir(p) and _is_disk_volume(p):
                    found.append(p)
                    seen.add(rp)
    return found

def scan_disk(path):
    """(title, games, autorun) for a Game King disk.

    Layouts, in order: games/ folder (a compilation disk), disk.json entry,
    autorun.py, main.py, or a lone .py at the root.
    """
    title, autorun = "Game King Disk", True
    meta = {}
    mpath = os.path.join(path, "disk.json")
    if os.path.isfile(mpath):
        try:
            with open(mpath, "r", encoding="utf-8") as fh:
                meta = json.load(fh)
            title = str(meta.get("title", title))
            autorun = bool(meta.get("autorun", True))
        except Exception:
            meta = {}
    desc = str(meta.get("desc", "A KingdomCom KDS Disk."))

    sub = os.path.join(path, "games")
    if os.path.isdir(sub):
        games = scan_dir(sub, desc)
        if games:
            return title, games, (autorun and len(games) == 1)

    script = None
    entry = meta.get("entry")
    if isinstance(entry, str) and os.path.isfile(os.path.join(path, entry)):
        script = os.path.join(path, entry)
    else:
        for name in ("autorun.py", "main.py"):
            if os.path.isfile(os.path.join(path, name)):
                script = os.path.join(path, name)
                break
        else:
            try:
                pys = [n for n in os.listdir(path)
                       if n.endswith(".py") and not n.startswith(("_", "."))]
            except OSError:
                pys = []
            if len(pys) == 1:
                script = os.path.join(path, pys[0])
    if script:
        if not meta.get("title") and os.path.basename(script) not in ("autorun.py", "main.py"):
            title = _prettify(os.path.basename(script)[:-3])
        return title, [Game(title, desc, script, path)], autorun
    return title, [], False

def eject_disk(path):
    """Unmount and, for optical media, open the tray. Best effort."""
    dev = None
    for d, mp in _mount_table().items():
        if os.path.realpath(mp) == os.path.realpath(path):
            dev = d
            break
    udisks = shutil.which("udisksctl")
    try:
        if udisks and dev:
            subprocess.run([udisks, "unmount", "-b", dev], capture_output=True,
                           timeout=20)
            if os.path.basename(dev).startswith("sr"):
                subprocess.run([udisks, "power-off", "-b", dev],
                               capture_output=True, timeout=20)
        elif dev and shutil.which("eject"):
            subprocess.run(["eject", dev], capture_output=True, timeout=20)
        else:
            return False, "nothing to eject"
    except Exception as e:
        return False, str(e)
    return True, "ejected"

class MediaWatcher:
    """Polls for Game King disks off the main thread. Never blocks a frame."""

    def __init__(self, interval=2.0):
        self.interval = interval
        self.disks = []          # [{"path","title","games","autorun"}]
        self.generation = 0      # bumps whenever the disk set changes
        self._paths = ()
        self._stop = threading.Event()
        self._thread = None

    def start(self):
        if self._thread:
            return
        self._thread = threading.Thread(target=self._loop, daemon=True)
        self._thread.start()

    def stop(self):
        self._stop.set()

    def poll_once(self):
        found = []
        for p in find_disks():
            title, games, autorun = scan_disk(p)
            found.append({"path": p, "title": title, "games": games,
                          "autorun": autorun})
        paths = tuple(d["path"] for d in found)
        if paths != self._paths:
            self._paths = paths
            self.disks = found
            self.generation += 1
        else:
            self.disks = found
        return found

    def _loop(self):
        while not self._stop.wait(self.interval):
            try:
                self.poll_once()
            except Exception:
                pass

def browser_cmd(url=None, chromeless=False):
    """argv for the system browser, or None (no browser) / "nodisplay"."""
    path = None
    for b in ("chromium-browser", "chromium", "firefox"):
        path = shutil.which(b)
        if path:
            break
    if not path:
        return None
    if "firefox" in path:
        argv = [path] + (["--kiosk", url] if (chromeless and url)
                         else ([url] if url else []))
    else:
        argv = [path, "--noerrdialogs", "--disable-session-crashed-bubble"]
        if chromeless and url:
            argv += ["--kiosk", "--app=" + url]
        elif url:
            argv.append(url)
    if not (os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY")):
        cage = shutil.which("cage")
        if not cage:
            return "nodisplay"
        argv = [cage, "--"] + argv
    return argv

# ------------------------------------------------------------------ icons ---
def draw_pad_icon(surf, cx, cy, r, color, alpha):
    s = pygame.Surface((r * 4, r * 3), pygame.SRCALPHA)
    w, h = s.get_size()
    body = pygame.Rect(0, h // 4, w, h // 2)
    pygame.draw.rect(s, (*color, alpha), body, border_radius=h // 4)
    pygame.draw.circle(s, (*color, alpha), (h // 3, h // 2), h // 3)
    pygame.draw.circle(s, (*color, alpha), (w - h // 3, h // 2), h // 3)
    dk = (10, 20, 40, alpha)
    pygame.draw.rect(s, dk, (h // 3 - r // 6, h // 2 - r // 2, r // 3, r), border_radius=2)
    pygame.draw.rect(s, dk, (h // 3 - r // 2, h // 2 - r // 6, r, r // 3), border_radius=2)
    pygame.draw.circle(s, dk, (w - h // 3 + r // 3, h // 2), r // 5)
    pygame.draw.circle(s, dk, (w - h // 3 - r // 3, h // 2), r // 5)
    surf.blit(s, s.get_rect(center=(cx, cy)))

def draw_gear_icon(surf, cx, cy, r, color, alpha):
    s = pygame.Surface((r * 3, r * 3), pygame.SRCALPHA)
    c = (r * 3 // 2, r * 3 // 2)
    for i in range(8):
        a = i * math.pi / 4
        x2, y2 = c[0] + math.cos(a) * r * 1.35, c[1] + math.sin(a) * r * 1.35
        pygame.draw.line(s, (*color, alpha), c, (x2, y2), max(3, r // 3))
    pygame.draw.circle(s, (*color, alpha), c, r)
    pygame.draw.circle(s, (0, 0, 0, 0), c, max(2, r // 2))
    surf.blit(s, s.get_rect(center=(cx, cy)))

def draw_power_icon(surf, cx, cy, r, color, alpha):
    s = pygame.Surface((r * 3, r * 3), pygame.SRCALPHA)
    c = (r * 3 // 2, r * 3 // 2)
    pygame.draw.circle(s, (*color, alpha), c, r, max(3, r // 4))
    pygame.draw.rect(s, (0, 0, 0, 0), (c[0] - r // 3, 0, r * 2 // 3, r))
    pygame.draw.line(s, (*color, alpha), (c[0], c[1] - r - r // 3), (c[0], c[1] - r // 4), max(3, r // 4))
    surf.blit(s, s.get_rect(center=(cx, cy)))

def draw_apps_icon(surf, cx, cy, r, color, alpha):
    s = pygame.Surface((r * 3, r * 3), pygame.SRCALPHA)
    q = r * 3 // 2
    for dx in (0, 1):
        for dy in (0, 1):
            rect = pygame.Rect(q - r + dx * (r + r // 4) - r // 8,
                               q - r + dy * (r + r // 4) - r // 8,
                               r - r // 8, r - r // 8)
            pygame.draw.rect(s, (*color, alpha), rect, border_radius=r // 4)
    surf.blit(s, s.get_rect(center=(cx, cy)))

def draw_tile_icon(surf, cx, cy, r, title, alpha):
    col = hsv(crc_hue(title), 0.55, 0.95)
    s = pygame.Surface((r * 2, r * 2), pygame.SRCALPHA)
    pygame.draw.rect(s, (*col, alpha), (0, 0, r * 2, r * 2), border_radius=r // 2)
    pygame.draw.rect(s, (255, 255, 255, alpha // 3), (0, 0, r * 2, r * 2), 2, border_radius=r // 2)
    letter = (title[:1] or "?").upper()
    f = font(int(r * 1.2), bold=True).render(letter, True, (15, 20, 35))
    if alpha < 255:
        f.set_alpha(alpha)
    s.blit(f, f.get_rect(center=(r, r)))
    surf.blit(s, s.get_rect(center=(cx, cy)))

def draw_disc_icon(surf, cx, cy, r, color, alpha):
    s = pygame.Surface((r * 3, r * 3), pygame.SRCALPHA)
    c = (r * 3 // 2, r * 3 // 2)
    pygame.draw.circle(s, (*color, alpha), c, r)
    pygame.draw.circle(s, (*color, max(0, alpha // 3)), c, r, 2)
    pygame.draw.circle(s, (0, 0, 0, 0), c, max(2, r // 3))
    pygame.draw.arc(s, (*color, alpha), (c[0] - r + 3, c[1] - r + 3,
                                         (r - 3) * 2, (r - 3) * 2),
                    0.6, 2.2, max(2, r // 5))
    surf.blit(s, s.get_rect(center=(cx, cy)))

def draw_icon(kind, surf, cx, cy, r, alpha, title=""):
    white = (235, 242, 255)
    if kind == "pad":    draw_pad_icon(surf, cx, cy, r, white, alpha)
    elif kind == "apps": draw_apps_icon(surf, cx, cy, r, white, alpha)
    elif kind == "gear": draw_gear_icon(surf, cx, cy, r, white, alpha)
    elif kind == "power":draw_power_icon(surf, cx, cy, r, white, alpha)
    elif kind == "disc": draw_disc_icon(surf, cx, cy, r, white, alpha)
    else:                draw_tile_icon(surf, cx, cy, r, title, alpha)

def draw_button_badge(surf, cx, cy, r, label, color):
    pygame.draw.circle(surf, color, (cx, cy), r, 2)
    f = font(int(r * 1.5), bold=True).render(label, True, color)
    surf.blit(f, f.get_rect(center=(cx, cy + 1)))

# ------------------------------------------------------------- background ---
class Background:
    def __init__(self, size):
        self.w, self.h = size
        month = datetime.date.today().month
        self.top, self.bottom = MONTH_THEMES.get(month, MONTH_THEMES[7])
        self.grad = self._gradient()
        self.t = 0.0
        self.hw, self.hh = self.w // 2, self.h // 2
        self.wavesurf = pygame.Surface((self.hw, self.hh), pygame.SRCALPHA)
        rng = random.Random(1904)
        self.sparks = [[rng.uniform(0, self.w), rng.uniform(0, self.h),
                        rng.uniform(8, 26), rng.uniform(0, 6.28),
                        rng.uniform(1.0, 2.4)] for _ in range(42)]

    def _gradient(self):
        col = pygame.Surface((1, self.h))
        for y in range(self.h):
            k = y / max(1, self.h - 1)
            c = tuple(int(lerp(self.top[i], self.bottom[i], k)) for i in range(3))
            col.set_at((0, y), c)
        return pygame.transform.scale(col, (self.w, self.h))

    def update(self, dt):
        self.t += dt
        for p in self.sparks:
            p[1] -= p[2] * dt
            p[3] += dt * 2.2
            if p[1] < -4:
                p[1] = self.h + 4
                p[0] = random.uniform(0, self.w)

    def _ribbon(self, base_y, amp, thick, speed, alpha, phase):
        pts_top, pts_bot = [], []
        step = 16
        for x in range(0, self.hw + step, step):
            k = x / self.hw
            y = base_y + math.sin(k * 4.2 + self.t * speed + phase) * amp \
                       + math.sin(k * 9.1 - self.t * speed * 0.6 + phase * 2) * amp * 0.35
            pts_top.append((x, y))
            pts_bot.append((x, y + thick + math.sin(k * 5.0 + self.t * speed * 0.8) * amp * 0.3))
        pygame.draw.polygon(self.wavesurf, (255, 255, 255, alpha), pts_top + pts_bot[::-1])

    def draw(self, surf):
        surf.blit(self.grad, (0, 0))
        self.wavesurf.fill((0, 0, 0, 0))
        self._ribbon(self.hh * 0.52, 14, 44, 0.9, 22, 0.0)
        self._ribbon(self.hh * 0.60, 18, 30, 0.6, 16, 2.1)
        surf.blit(pygame.transform.smoothscale(self.wavesurf, (self.w, self.h)), (0, 0))
        for x, y, spd, ph, sz in self.sparks:
            a = clamp(int(90 + 80 * math.sin(ph)), 10, 170)
            s = pygame.Surface((8, 8), pygame.SRCALPHA)
            pygame.draw.circle(s, (255, 255, 255, a), (4, 4), max(1, int(sz)))
            surf.blit(s, (int(x) - 4, int(y) - 4))

def play_music(name):
    """Start an mp3 from the launcher folder (or ./assets). True if playing."""
    if not pygame.mixer.get_init():
        return False
    for p in (os.path.join(BASE_DIR, name), os.path.join(BASE_DIR, "assets", name)):
        if os.path.isfile(p):
            try:
                pygame.mixer.music.load(p)
                pygame.mixer.music.set_volume(0.85)
                pygame.mixer.music.play()
                return True
            except Exception:
                return False
    return False

# ------------------------------------------------------------- boot scene ---
class BootScene:
    T_SPLASH_END = 2.3
    T_TOWERS_END = 8.3
    T_LOGO_END   = 12.2
    T_FADE_END   = 13.2

    def __init__(self, size, games, sfx, speed=1.0, dev=False, quiet=False):
        self.w, self.h = size
        self.sfx = sfx
        self.speed = speed
        self.dev = dev          # service boot: amber, and lands in the dev menu
        self.quiet = quiet      # external music playing: skip synth pad/chime
        self.col_tower = (255, 206, 140) if dev else (205, 222, 255)
        self.col_glow  = (230, 170, 90) if dev else (90, 130, 220)
        self.t = 0.0
        self.done = False
        self._pad_played = self._chime_played = False
        seedsrc = ",".join(g.title for g in games) or "empty library"
        rng = random.Random(zlib.crc32(seedsrc.encode("utf-8")))
        n = 24 + min(len(games) * 4, 36)
        self.towers = [(rng.uniform(-16, 16), rng.uniform(3, 70),
                        1.2 + rng.random() * (4.5 + min(len(games), 8)),
                        0.5 + rng.random() * 0.8) for _ in range(n)]
        self.parts = [[rng.uniform(-16, 16), rng.uniform(-6.0, 0.0), rng.uniform(2, 60),
                       rng.uniform(0.2, 0.9)] for _ in range(80)]

    def skip(self):
        if self.t < self.T_TOWERS_END:
            self.t = self.T_TOWERS_END - 0.25
        else:
            self.done = True

    def update(self, dt):
        self.t += dt * self.speed
        for p in self.parts:
            p[1] -= p[3] * dt * self.speed
            if p[1] < -7:
                p[1] = 0.2
        if self.t >= self.T_SPLASH_END and not self._pad_played:
            self._pad_played = True
            if not self.quiet:
                self.sfx.play("pad")
        if self.t >= self.T_TOWERS_END and not self._chime_played:
            self._chime_played = True
            if not self.quiet:
                self.sfx.play("chime")
        if self.t >= self.T_FADE_END:
            self.done = True

    # simple perspective projection onto a dark plain
    def _project(self, x, y, z, camz, camx):
        dz = z - camz
        if dz < 0.6:
            return None
        f = self.w * 0.42
        scale = f / dz
        sx = self.w / 2 + (x - camx) * scale
        horizon = self.h * 0.62
        sy = horizon + (y + 1.6) * scale
        return sx, sy, scale, dz

    def draw(self, surf):
        t = self.t
        surf.fill((2, 3, 10))
        if t < self.T_SPLASH_END:
            k = t / self.T_SPLASH_END
            a = int(255 * clamp(math.sin(k * math.pi) * 1.4, 0, 1))
            text(surf, FW_COMPANY, 30, (225, 230, 245), (self.w // 2, self.h // 2 - 8),
                 bold=True, alpha=a, anchor="center")
            text(surf, "presents", 16, (150, 158, 180), (self.w // 2, self.h // 2 + 26),
                 alpha=a, anchor="center")
            return

        if t < self.T_TOWERS_END + 0.4:
            k = clamp((t - self.T_SPLASH_END) / 0.8, 0, 1)
            fade_out = clamp((self.T_TOWERS_END - t) / 0.5, 0, 1)
            vis = k * clamp(fade_out + 0.0, 0, 1) if t < self.T_TOWERS_END else 0
            camz = (t - self.T_SPLASH_END) * 1.6
            camx = math.sin(t * 0.35) * 1.4
            # horizon glow
            glow = pygame.Surface((self.w, self.h // 3), pygame.SRCALPHA)
            for i in range(glow.get_height()):
                a = int(38 * vis * (1 - i / glow.get_height()))
                pygame.draw.line(glow, (*self.col_glow, a), (0, i), (self.w, i))
            surf.blit(pygame.transform.flip(glow, False, True), (0, int(self.h * 0.62) - glow.get_height()))
            # towers, far to near
            order = sorted(self.towers, key=lambda tw: -(tw[1]))
            for x, z, h, w in order:
                zz = ((z - camz) % 70) + camz  # recycle behind camera
                p = self._project(x, 0, zz, camz, camx)
                if not p:
                    continue
                sx, sy, scale, dz = p
                depth = clamp(1 - dz / 70, 0, 1)
                a = int(140 * vis * (0.25 + 0.75 * depth))
                tw_w = max(2, int(w * scale * 0.5))
                tw_h = max(3, int(h * scale * 0.8))
                r = pygame.Rect(int(sx - tw_w / 2), int(sy - tw_h), tw_w, tw_h)
                s = pygame.Surface((r.w, r.h), pygame.SRCALPHA)
                for yy in range(r.h):
                    aa = int(a * (0.35 + 0.65 * (yy / max(1, r.h - 1))))
                    pygame.draw.line(s, (*self.col_tower, aa), (0, yy), (r.w, yy))
                surf.blit(s, r.topleft)
                gl = pygame.Surface((tw_w * 3, tw_w * 3), pygame.SRCALPHA)
                pygame.draw.circle(gl, (*self.col_tower, int(a * 0.5)),
                                   (gl.get_width() // 2, gl.get_height() // 2), gl.get_width() // 2)
                surf.blit(gl, gl.get_rect(center=(int(sx), int(sy - tw_h))))
            # drifting motes
            for x, y, z, spd in self.parts:
                zz = ((z - camz) % 66) + camz
                p = self._project(x, y, zz, camz, camx)
                if not p:
                    continue
                sx, sy, scale, dz = p
                a = int(150 * vis * clamp(1 - dz / 66, 0, 1))
                rr = max(1, int(scale * 0.05))
                s = pygame.Surface((rr * 2 + 2, rr * 2 + 2), pygame.SRCALPHA)
                pygame.draw.circle(s, (255, 255, 255, a), (rr + 1, rr + 1), rr)
                surf.blit(s, (int(sx) - rr, int(sy) - rr))

        # white flash into wordmark
        if self.T_TOWERS_END - 0.3 <= t <= self.T_TOWERS_END + 0.5:
            k = 1 - abs(t - self.T_TOWERS_END) / 0.5
            fl = pygame.Surface((self.w, self.h))
            fl.fill((255, 255, 255))
            fl.set_alpha(int(200 * clamp(k, 0, 1)))
            surf.blit(fl, (0, 0))

        if t >= self.T_TOWERS_END:
            k = clamp((t - self.T_TOWERS_END) / 0.7, 0, 1)
            a = int(255 * k)
            cy = self.h // 2 - 20
            shadow = (200, 120, 30) if self.dev else (40, 90, 200)
            for off, col in ((3, shadow), (0, (240, 246, 255))):
                text(surf, FW_NAME, 74, col, (self.w // 2 + off, cy + off),
                     bold=True, alpha=a, anchor="center")
            text(surf, FW_VERSION, 18, (170, 185, 215), (self.w // 2, cy + 58),
                 alpha=a, anchor="center")
            if self.dev:
                text(surf, "SERVICE MODE", 20, (255, 200, 110), (self.w // 2, cy + 86),
                     bold=True, alpha=a, anchor="center")
            text(surf, FW_LEGAL, 14, (120, 132, 160), (self.w // 2, self.h - 34),
                 alpha=a, anchor="center")

        if t >= self.T_LOGO_END:
            k = clamp((t - self.T_LOGO_END) / (self.T_FADE_END - self.T_LOGO_END), 0, 1)
            fl = pygame.Surface((self.w, self.h))
            fl.fill((0, 0, 0))
            fl.set_alpha(int(255 * k))
            surf.blit(fl, (0, 0))

# ---------------------------------------------------------------- updater ---
def parse_build(s):
    out = []
    for part in str(s).strip().split("."):
        num = ""
        for ch in part:
            if ch.isdigit():
                num += ch
            else:
                break
        out.append(int(num or 0))
    return tuple(out) or (0,)

class Updater:
    """Talks to the laptop. manifest.json -> {"build","file","sha256"}."""

    def __init__(self, settings):
        self.settings = settings
        self.busy = None       # "check" | "install" | None
        self.result = None     # ("uptodate", b) ("available", b, man)
                               # ("installed", b) ("error", msg)

    def url(self):
        return (self.settings.get("update_url") or DEFAULT_UPDATE_URL).strip().rstrip("/")

    def start_check(self):
        self.busy, self.result = "check", None
        threading.Thread(target=self._check, daemon=True).start()

    def _check(self):
        try:
            with urllib.request.urlopen(self.url() + "/manifest.json", timeout=6) as r:
                man = json.load(r)
            remote = str(man.get("build", "0"))
            if parse_build(remote) > parse_build(FW_BUILD):
                self.result = ("available", remote, man)
            else:
                self.result = ("uptodate", remote)
        except Exception as e:
            self.result = ("error", str(e))
        self.busy = None

    def start_install(self, man):
        self.busy, self.result = "install", None
        threading.Thread(target=self._install, args=(man,), daemon=True).start()

    def _install(self, man):
        """Download every file in the manifest, verify, then swap as one.

        Firmware is more than one file (gameking.py + gkchipset.py), so a
        half-applied update is a real risk — everything lands in .new and is
        checksummed before a single live file is touched.
        """
        staged = []
        try:
            files = man.get("files")
            if not isinstance(files, list) or not files:
                # older single-file manifest
                files = [{"name": str(man.get("file", "gameking.py")),
                          "sha256": man.get("sha256")}]
            for spec in files:
                if isinstance(spec, str):
                    spec = {"name": spec}
                name = os.path.basename(str(spec.get("name", "")).strip())
                if not name or name.startswith("."):
                    raise ValueError("bad filename in manifest")
                with urllib.request.urlopen(self.url() + "/" + name, timeout=60) as r:
                    data = r.read()
                want = spec.get("sha256")
                if want and hashlib.sha256(data).hexdigest() != str(want):
                    raise ValueError("sha256 mismatch on " + name)
                if name == "gameking.py" and (len(data) < 1000 or
                                              b"GAME KING" not in data[:4000]):
                    raise ValueError("gameking.py does not look like firmware")
                if not data:
                    raise ValueError("empty file: " + name)
                target = os.path.join(BASE_DIR, name)
                tmp = target + ".new"
                with open(tmp, "wb") as fh:
                    fh.write(data)
                staged.append((tmp, target))
            for tmp, target in staged:      # nothing live has moved until here
                if os.path.exists(target):
                    shutil.copy2(target, target + ".bak")
                os.replace(tmp, target)
            self.result = ("installed", str(man.get("build", "?")), len(staged))
        except Exception as e:
            for tmp, _ in staged:
                try:
                    os.unlink(tmp)
                except OSError:
                    pass
            self.result = ("error", str(e))
        self.busy = None

# -------------------------------------------------------------------- XMB ---
class Item:
    def __init__(self, label, desc, kind, payload=None):
        self.label, self.desc, self.kind, self.payload = label, desc, kind, payload

class Category:
    def __init__(self, name, icon, items):
        self.name, self.icon, self.items = name, icon, items

class XMB:
    CAT_X, CAT_SPACING, CAT_Y = 150, 112, 92
    ITEM_Y, ITEM_SPACING = 232, 62

    def __init__(self, size, sfx, games, toast=None, settings=None, restore=None):
        self.w, self.h = size
        self.sfx = sfx
        self.games = games
        self.settings = settings if settings is not None else {}
        self.ci = 0
        self.acx = 0.0
        self.sel = {}       # cat index -> item index
        self.aiy = {}       # cat index -> animated float
        self.overlay = None
        self.toast_msg, self.toast_t = None, 0.0
        self.request = None  # ("launch", Game) | ("restart", state) | ("quit",)
        self.dry = False
        self.disks = []
        self.updater = Updater(self.settings)
        self._build()
        if restore:
            self.ci = clamp(int(restore.get("ci", 0)), 0, len(self.cats) - 1)
            for k, v in restore.get("sel", {}).items():
                k = int(k)
                if 0 <= k < len(self.cats):
                    self.sel[k] = clamp(int(v), 0, len(self.cats[k].items) - 1)
            self.acx = float(self.ci)
            for i in self.sel:
                self.aiy[i] = float(self.sel[i])
        if toast:
            self.toast(toast)

    # --- structure ---
    def _build(self):
        game_items = [Item(g.title, g.desc, "game", g) for g in self.games] or \
                     [Item("No Paks found", "Drop .py files (or folders with main.py) into ./games", "noop")]
        app_items = [
            Item("Web Browser", "Chromium, curtains open.", "app", ("browse", None)),
            Item("Files", "The service-mode folder browser, promoted.", "svc", "browser"),
            Item("Pad Tester", "Live raw button indices. Settles arguments.", "svc", "pads"),
            Item("Web Store", "Free web apps. Chromium does the heavy lifting.", "svc", "store"),
        ]
        for w in self.settings.get("webapps", []):
            try:
                app_items.append(Item(str(w["title"]),
                                      str(w.get("desc", w["url"])),
                                      "app", ("webapp", str(w["url"]))))
            except Exception:
                pass
        for g in scan_apps():
            app_items.append(Item(g.title, g.desc, "game", g))
        power_items = [
            Item("Sleep", "sudo systemctl suspend \u2014 the console naps where it stands.",
                 "sleep"),
            Item("Restart console", "sudo reboot", "confirm",
                 ("Restart the console?", ["sudo", "reboot"])),
            Item("Shut down", "sudo shutdown -h now", "confirm",
                 ("Shut down the console?", ["sudo", "shutdown", "-h", "now"])),
        ]
        if self.settings.get("chipset"):
            power_items.append(Item("CLI",
                                    "On-console command line. The firmware stays up.",
                                    "svc", "cli"))
        disk_cats = []
        for d in self.disks:
            items = [Item(g.title, g.desc, "game", g) for g in d["games"]]
            if not items:
                items = [Item("Unreadable disk",
                              "No autorun.py, main.py or games/ folder found.",
                              "noop")]
            items.append(Item("Eject", d["path"], "eject", d["path"]))
            disk_cats.append(Category(d["title"], "disc", items))
        self.cats = disk_cats + [
            Category("GamePaks", "pad", game_items),
            Category("Apps", "apps", app_items),
            Category("System", "gear", [
                Item("UI size: %s" % ui_size_entry(self.settings)[1],
                     "Cycles Small \u2192 Normal \u2192 Large \u2192 Extra large. Applies immediately.",
                     "uisize"),
                Item("Pad layout: %s" % self.settings.get("pad_layout", "xbox").title(),
                     "Which physical button carries the letter A. A selects either way.",
                     "layout"),
                Item("Firmware update",
                     "Checks " + (self.settings.get("update_url")
                                  or "\u2014 set update_url in settings.json"),
                     "update"),
                Item("Rescan library", "Re-read the games folder without a console funeral.", "rescan"),
                Item("About", FW_VERSION, "about"),
            ]),
            Category("Power", "power", power_items),
        ]
        for i in range(len(self.cats)):
            self.sel.setdefault(i, 0)
            self.aiy.setdefault(i, 0.0)
            self.sel[i] = clamp(self.sel[i], 0, len(self.cats[i].items) - 1)
        self.ci = clamp(self.ci, 0, len(self.cats) - 1)

    def set_disks(self, disks):
        """Called when the watcher sees media come or go."""
        was = {d["path"] for d in self.disks}
        now = {d["path"] for d in disks}
        self.disks = list(disks)
        keep_cat = self.cats[self.ci].name if self.cats else None
        self._build()
        inserted = [d for d in disks if d["path"] not in was]
        if inserted:
            self.ci = 0                      # the new disk leads the bar
            self.acx = 0.0
            self.sel.setdefault(0, 0)
            self.sel[0] = 0
            self.aiy[0] = 0.0
            d = inserted[0]
            self.sfx.play("ok")
            if d["games"] and d["autorun"] and self.settings.get("disk_autorun", True):
                self.overlay = {"kind": "boot", "game": d["games"][0],
                                "title": d["title"], "t": 4.0}
            else:
                self.toast("Disk inserted: " + d["title"])
        else:
            for i, c in enumerate(self.cats):
                if c.name == keep_cat:
                    self.ci = i
                    break
            else:
                self.ci = clamp(self.ci, 0, len(self.cats) - 1)
            self.acx = float(self.ci)
            if was - now:
                self.toast("Disk removed.")
                if self.overlay and self.overlay.get("kind") == "boot":
                    self.overlay = None
        for i in list(self.sel):
            if i < len(self.cats):
                self.sel[i] = clamp(self.sel[i], 0, len(self.cats[i].items) - 1)

    def refresh(self):
        self._build()
        for i in self.sel:
            if i < len(self.cats):
                self.sel[i] = clamp(self.sel[i], 0, len(self.cats[i].items) - 1)
                self.aiy[i] = float(min(self.aiy.get(i, 0.0), self.sel[i]))

    def rescan(self):
        self.games = scan_games()
        cur = self.sel.get(0, 0)
        self._build()
        self.sel[0] = clamp(cur, 0, len(self.cats[0].items) - 1)
        self.toast("Library rescanned \u2014 %d Pak%s." %
                   (len(self.games), "" if len(self.games) == 1 else "s"))

    def toast(self, msg):
        self.toast_msg, self.toast_t = msg, 3.2

    # --- input ---
    def act(self, a):
        if self.overlay:
            self._overlay_act(a)
            return
        cat = self.cats[self.ci]
        if a == "left" and self.ci > 0:
            self.ci -= 1; self.sfx.play("tick")
        elif a == "right" and self.ci < len(self.cats) - 1:
            self.ci += 1; self.sfx.play("tick")
        elif a == "up" and self.sel[self.ci] > 0:
            self.sel[self.ci] -= 1; self.sfx.play("tick")
        elif a == "down" and self.sel[self.ci] < len(cat.items) - 1:
            self.sel[self.ci] += 1; self.sfx.play("tick")
        elif a in ("ok", "start"):
            self._activate(cat.items[self.sel[self.ci]])
        elif a == "back":
            self.sfx.play("back")

    def _activate(self, item):
        if item.kind == "game":
            self.sfx.play("ok")
            if self.dry:
                self.toast("[dry] would launch: " + item.payload.title)
            else:
                self.request = ("launch", item.payload)
        elif item.kind == "uisize":
            self.sfx.play("ok")
            keys = [k for k, _, _ in UI_SIZES]
            cur = self.settings.get("ui_size", "normal")
            nxt = keys[(keys.index(cur) + 1) % len(keys)] if cur in keys else "normal"
            self.settings["ui_size"] = nxt
            if not self.dry:
                save_settings(self.settings)
            self.request = ("restart", {"ci": self.ci, "sel": dict(self.sel),
                                        "toast": "UI size: " + ui_size_entry(self.settings)[1]})
        elif item.kind == "app":
            self.sfx.play("ok")
            if self.dry:
                self.toast("[dry] would open: " + item.label)
                return
            mode, url = item.payload
            argv = browser_cmd(url, chromeless=(mode == "webapp"))
            if argv is None:
                self.overlay = {"kind": "notice",
                                "lines": ["No browser found.",
                                          "sudo apt install chromium-browser"]}
            elif argv == "nodisplay":
                self.overlay = {"kind": "notice",
                                "lines": ["No display session for a browser.",
                                          "sudo apt install cage \u2014 kiosk mode",
                                          "will ride on top of the console."]}
            else:
                self.request = ("spawn", argv, item.label)
        elif item.kind == "svc":
            self.sfx.play("ok")
            self.request = ("service", item.payload)
        elif item.kind == "layout":
            self.sfx.play("ok")
            cur = self.settings.get("pad_layout", "xbox")
            self.settings["pad_layout"] = "nintendo" if cur == "xbox" else "xbox"
            if not self.dry:
                save_settings(self.settings)
            self._build()
            self.toast("Pad layout: %s \u2014 A selects, B backs"
                       % self.settings["pad_layout"].title())
        elif item.kind == "update":
            self.sfx.play("ok")
            if not self.updater.url():
                self.overlay = {"kind": "notice",
                                "lines": ["No update server configured.",
                                          'Set "update_url" in settings.json,',
                                          "e.g. http://brainpad:8434"]}
            elif not self.updater.busy:
                self.updater.start_check()
                self.overlay = {"kind": "busy",
                                "text": "Checking " + self.updater.url()}
        elif item.kind == "rescan":
            self.sfx.play("ok"); self.rescan()
        elif item.kind == "about":
            self.sfx.play("ok")
            self.overlay = {"kind": "about"}
        elif item.kind == "eject":
            self.sfx.play("ok")
            if self.dry:
                self.toast("[dry] would eject " + item.payload)
                return
            ok, msg = eject_disk(item.payload)
            self.toast("Disk ejected." if ok else "EXEPTION!! eject: %s" % msg)
        elif item.kind == "sleep":
            self.sfx.play("ok")
            if self.dry:
                self.toast("[dry] would suspend")
                return
            try:
                rc = subprocess.call(["sudo", "systemctl", "suspend"])
                if rc != 0:
                    self.toast("EXEPTION!! suspend returned %d (sudoers? see README)" % rc)
            except Exception as e:
                self.toast("EXEPTION!! %s" % e)
        elif item.kind == "confirm":
            self.sfx.play("ok")
            q, cmd = item.payload
            self.overlay = {"kind": "confirm", "text": q, "cmd": cmd, "sel": 1}
        elif item.kind == "quit":
            self.sfx.play("ok")
            self.overlay = {"kind": "confirm", "text": "Quit to desktop?", "cmd": "quit", "sel": 1}
        else:
            self.sfx.play("back")

    def _overlay_act(self, a):
        ov = self.overlay
        if ov["kind"] == "busy":
            return
        if ov["kind"] == "boot":
            if a in ("ok", "start"):
                self.sfx.play("ok")
                game = ov["game"]
                self.overlay = None
                if self.dry:
                    self.toast("[dry] would boot: " + game.title)
                else:
                    self.request = ("launch", game)
            elif a == "back":
                self.sfx.play("back")
                self.overlay = None
                self.toast("Boot cancelled \u2014 disk stays on the bar.")
            return
        if ov["kind"] in ("about", "notice"):
            if a in ("ok", "back", "start"):
                self.sfx.play("back"); self.overlay = None
                if ov.get("on_ok") == "exec":
                    self.request = ("update_exec",)
            return
        if a in ("left", "right"):
            ov["sel"] = 1 - ov["sel"]; self.sfx.play("tick")
        elif a == "back":
            self.sfx.play("back"); self.overlay = None
        elif a in ("ok", "start"):
            if ov["sel"] == 0:  # Yes
                self.sfx.play("ok")
                cmd = ov["cmd"]
                self.overlay = None
                if cmd == "quit":
                    self.request = ("quit",)
                elif callable(cmd):
                    cmd()
                elif self.dry:
                    self.toast("[dry] would run: " + " ".join(cmd))
                else:
                    try:
                        rc = subprocess.call(cmd)
                        if rc != 0:
                            self.toast("EXEPTION!! command returned %d (sudoers? see README)" % rc)
                    except Exception as e:
                        self.toast("EXEPTION!! %s" % e)
            else:
                self.sfx.play("back"); self.overlay = None

    def touch(self, pos):
        x, y = pos
        if self.overlay:
            ov = self.overlay
            if ov["kind"] == "busy":
                return
            if ov["kind"] == "boot":
                self._overlay_act("ok")
                return
            if ov["kind"] in ("about", "notice"):
                self._overlay_act("back")
            else:
                bw, bh = 420, 160
                bx, by = (self.w - bw) // 2, (self.h - bh) // 2
                yes = pygame.Rect(bx + 50, by + bh - 56, 130, 40)
                no = pygame.Rect(bx + bw - 180, by + bh - 56, 130, 40)
                if yes.collidepoint(x, y):
                    ov["sel"] = 0; self._overlay_act("ok")
                elif no.collidepoint(x, y):
                    ov["sel"] = 1; self._overlay_act("ok")
            return
        if y < self.ITEM_Y - self.ITEM_SPACING // 2 and abs(y - self.CAT_Y) < 70:
            idx = round(self.acx + (x - self.CAT_X) / self.CAT_SPACING)
            idx = clamp(int(idx), 0, len(self.cats) - 1)
            if idx != self.ci:
                self.ci = idx; self.sfx.play("tick")
            return
        rel = round((y - self.ITEM_Y) / self.ITEM_SPACING + self.aiy[self.ci])
        rel = clamp(int(rel), 0, len(self.cats[self.ci].items) - 1)
        if rel == self.sel[self.ci]:
            self._activate(self.cats[self.ci].items[rel])
        else:
            self.sel[self.ci] = rel; self.sfx.play("tick")

    # --- frame ---
    def _begin_install(self, man):
        self.updater.start_install(man)
        self.overlay = {"kind": "busy", "text": "Downloading firmware"}

    def update(self, dt):
        ov = self.overlay
        if ov and ov.get("kind") == "boot":
            ov["t"] -= dt
            if ov["t"] <= 0:
                game = ov["game"]
                self.overlay = None
                if self.dry:
                    self.toast("[dry] would boot: " + game.title)
                else:
                    self.request = ("launch", game)
        up = self.updater
        if up.result and self.overlay and self.overlay.get("kind") == "busy":
            res, up.result = up.result, None
            if res[0] == "uptodate":
                self.overlay = {"kind": "notice",
                                "lines": ["Up To Date.",
                                          "Firmware %s is current (server has %s)."
                                          % (FW_BUILD, res[1])]}
            elif res[0] == "available":
                man = res[2]
                self.overlay = {"kind": "confirm",
                                "text": "Firmware %s available \u2014 install?" % res[1],
                                "cmd": (lambda m=man: self._begin_install(m)),
                                "sel": 0}
            elif res[0] == "installed":
                n = res[2] if len(res) > 2 else 1
                self.overlay = {"kind": "notice",
                                "lines": ["Installed %s \u2014 %d file%s."
                                          % (res[1], n, "" if n == 1 else "s"),
                                          "Press Select to restart the console."],
                                "on_ok": "exec"}
            else:
                self.overlay = {"kind": "notice",
                                "lines": ["EXEPTION!! update failed.",
                                          str(res[1])[:56]]}
        self.acx = approach(self.acx, self.ci, dt)
        for i in self.aiy:
            self.aiy[i] = approach(self.aiy[i], self.sel[i], dt)
        if self.toast_t > 0:
            self.toast_t -= dt
            if self.toast_t <= 0:
                self.toast_msg = None

    def draw(self, surf):
        now = datetime.datetime.now().strftime("%a %d %b  %H:%M")
        text(surf, now, 17, (215, 224, 245), (self.w - 16, 14), anchor="topright")
        text(surf, FW_NAME, 15, (150, 165, 200), (16, 14), bold=True)

        # categories
        for i, cat in enumerate(self.cats):
            cx = self.CAT_X + (i - self.acx) * self.CAT_SPACING
            if cx < -60 or cx > self.w + 60:
                continue
            k = clamp(1 - abs(i - self.acx), 0, 1)
            r = int(17 + 9 * k)
            a = int(110 + 145 * k)
            draw_icon(cat.icon, surf, int(cx), self.CAT_Y, r, a)
            if k > 0.5:
                text(surf, cat.name, 15, (225, 232, 250), (int(cx), self.CAT_Y + 34),
                     bold=True, alpha=int(255 * (k - 0.5) * 2), anchor="midtop")

        # items of near-selected categories
        for i, cat in enumerate(self.cats):
            k = clamp(1 - abs(i - self.acx), 0, 1)
            if k <= 0.05:
                continue
            cx = int(self.CAT_X + (i - self.acx) * self.CAT_SPACING)
            for j, item in enumerate(cat.items):
                iy = self.ITEM_Y + (j - self.aiy[i]) * self.ITEM_SPACING
                if iy < self.CAT_Y + 40 or iy > self.h - 40:
                    continue
                closeness = clamp(1 - abs(j - self.aiy[i]) * 0.30, 0.18, 1)
                a = int(255 * closeness * k)
                selected = (j == self.sel[i]) and (i == self.ci)
                r = int(15 + 8 * clamp(1 - abs(j - self.aiy[i]), 0, 1))
                if item.kind == "game" or cat.icon == "pad":
                    icon_kind = "tile"
                elif cat.icon == "power":
                    icon_kind = "power"
                else:
                    icon_kind = "gear"
                draw_icon(icon_kind, surf, cx, int(iy), r, a, title=item.label)
                text(surf, item.label, 21 if selected else 17,
                     (245, 249, 255) if selected else (200, 210, 235),
                     (cx + 42, int(iy)), bold=selected, alpha=a, anchor="midleft")
                if selected and item.desc:
                    lines = wrap_text(item.desc, 14, False, self.w - cx - 220)
                    for li, line in enumerate(lines[:2]):
                        text(surf, line, 14, (170, 182, 210),
                             (cx + 44, int(iy) + 18 + li * 16), alpha=int(a * 0.9))

        # hint bar
        hy = self.h - 22
        draw_button_badge(surf, 20, hy, 8, BTN_LABEL_OK, (220, 228, 250))
        text(surf, "Select", 14, (200, 210, 235), (34, hy), anchor="midleft")
        draw_button_badge(surf, 104, hy, 8, BTN_LABEL_BACK, (220, 228, 250))
        text(surf, "Back", 14, (200, 210, 235), (118, hy), anchor="midleft")

        # toast
        if self.toast_msg:
            a = int(255 * clamp(self.toast_t / 0.4, 0, 1))
            f = font(15).render(self.toast_msg, True, (240, 244, 255))
            pad = 12
            box = pygame.Surface((f.get_width() + pad * 2, f.get_height() + pad), pygame.SRCALPHA)
            pygame.draw.rect(box, (10, 16, 34, int(a * 0.85)), box.get_rect(), border_radius=8)
            f.set_alpha(a)
            box.blit(f, (pad, pad // 2))
            surf.blit(box, box.get_rect(midbottom=(self.w // 2, self.h - 40)))

        # overlay
        if self.overlay:
            dim = pygame.Surface((self.w, self.h), pygame.SRCALPHA)
            dim.fill((0, 0, 0, 150))
            surf.blit(dim, (0, 0))
            bw, bh = 420, 160
            bx, by = (self.w - bw) // 2, (self.h - bh) // 2
            pygame.draw.rect(surf, (16, 24, 48), (bx, by, bw, bh), border_radius=12)
            pygame.draw.rect(surf, (90, 120, 190), (bx, by, bw, bh), 2, border_radius=12)
            if self.overlay["kind"] == "boot":
                ov = self.overlay
                text(surf, "GAME KING DISK", 14, (150, 200, 255),
                     (self.w // 2, by + 26), bold=True, anchor="center")
                text(surf, ov["title"][:34], 22, (240, 246, 255),
                     (self.w // 2, by + 54), bold=True, anchor="center")
                text(surf, "Booting in %d\u2026" % max(1, int(ov["t"] + 0.99)),
                     16, (185, 196, 225), (self.w // 2, by + 88), anchor="center")
                text(surf, "%s boots now \u00b7 %s cancels"
                     % (BTN_LABEL_OK, BTN_LABEL_BACK), 13, (150, 162, 195),
                     (self.w // 2, by + bh - 26), anchor="center")
            elif self.overlay["kind"] == "busy":
                dots = "." * (1 + int(time.time() * 2.5) % 3)
                text(surf, self.overlay["text"] + dots, 17, (240, 246, 255),
                     (self.w // 2, by + bh // 2), bold=True, anchor="center")
            elif self.overlay["kind"] == "notice":
                for i, ln in enumerate(self.overlay["lines"][:3]):
                    text(surf, ln, 17 if i == 0 else 15,
                         (240, 246, 255) if i == 0 else (185, 196, 225),
                         (self.w // 2, by + 40 + i * 28),
                         bold=(i == 0), anchor="center")
            elif self.overlay["kind"] == "about":
                text(surf, FW_NAME, 26, (240, 246, 255), (self.w // 2, by + 34), bold=True, anchor="center")
                text(surf, FW_VERSION, 16, (185, 196, 225), (self.w // 2, by + 64), anchor="center")
                text(surf, FW_LEGAL, 14, (150, 162, 195), (self.w // 2, by + 90), anchor="center")
                text(surf, "It plays Python. It boots like it means it.", 14, (150, 162, 195),
                     (self.w // 2, by + 116), anchor="center")
            else:
                text(surf, self.overlay["text"], 19, (240, 246, 255),
                     (self.w // 2, by + 44), bold=True, anchor="center")
                for idx, (label, xoff) in enumerate((("Yes", 50), ("No", bw - 180))):
                    r = pygame.Rect(bx + xoff, by + bh - 56, 130, 40)
                    on = self.overlay["sel"] == idx
                    pygame.draw.rect(surf, (60, 100, 190) if on else (28, 40, 72), r, border_radius=8)
                    text(surf, label, 17, (245, 249, 255), r.center, bold=on, anchor="center")

# ------------------------------------------------------------ service menu ---
class DevMenu:
    """PS2-browser-flavoured service mode. Black, amber, unhurried."""

    MAIN = [
        ("Folder browser",  "browser"),
        ("Gamepad tester",  "pads"),
        ("Command line",    "cli"),
        ("System info",     "info"),
        ("Library report",  "library"),
        ("Developer/Chipset mode", "chipset"),
        ("Reset settings",  "reset"),
        ("Boot console",    "boot"),
        ("Quit to desktop", "quit"),
    ]
    AMBER, DIM, WHITE = (255, 200, 110), (150, 148, 150), (240, 240, 238)

    def __init__(self, size, sfx, settings, games):
        self.w, self.h = size
        self.sfx = sfx
        self.settings = settings if settings is not None else {}
        self.games = games
        self.joys = []
        self.request = None
        self.dry = False
        self.screen = "menu"
        self.solo_screen = None    # launched as an app from the bar
        self.msel = 0
        self.confirm_reset = 0.0
        self.toast_msg, self.toast_t = None, 0.0
        self.cube_t = 0.0
        self.scroll = 0
        self.path = BASE_DIR
        self.entries, self.bsel, self.bscroll = [], 0, 0
        self.preview = None
        self.info_lines = None
        self.store_rows = []
        self.ssel = 0
        self.sscroll = 0
        self.store_state = "local"
        self.store_fetched = False
        self.cli_lines = []
        self.cli_input = ""
        self.cli_hist = []
        self.cli_hi = -1
        self.cli_scroll = 0
        self.cli_cwd = os.path.expanduser("~")
        self.cli_busy = False
        rng = random.Random(2004)
        self.motes = [[rng.uniform(0, self.w), rng.uniform(0, self.h),
                       rng.uniform(4, 12)] for _ in range(18)]

    # ---- helpers ----
    def toast(self, msg):
        self.toast_msg, self.toast_t = msg, 3.0

    def _leave_screen(self):
        self.sfx.play("back")
        if self.solo_screen == self.screen:
            self.solo_screen = None
            self.request = ("boot_xmb",)
        else:
            self.screen = "menu"

    def _installed(self, url):
        return any(w.get("url") == url
                   for w in self.settings.get("webapps", []))

    def _store_open(self):
        self.screen = "store"
        if not self.store_rows:
            self.store_rows = [dict(w, src="built-in") for w in STORE_CATALOG]
        self.ssel = self.sscroll = 0
        base = (self.settings.get("update_url") or "").strip().rstrip("/")
        if base and not self.store_fetched:
            self.store_fetched = True
            self.store_state = "checking server\u2026"

            def worker():
                try:
                    with urllib.request.urlopen(base + "/store.json", timeout=6) as r:
                        rows = json.load(r)
                    have = {w["url"] for w in self.store_rows}
                    add = [{"title": str(w["title"]), "url": str(w["url"]),
                            "src": "server"}
                           for w in rows
                           if isinstance(w, dict) and w.get("title")
                           and w.get("url") and w["url"] not in have]
                    self.store_rows[0:0] = add
                    self.store_state = "+%d from server" % len(add)
                except Exception:
                    self.store_state = "built-in shelf only"
            threading.Thread(target=worker, daemon=True).start()

    def _store_toggle(self):
        if not self.store_rows:
            return
        row = self.store_rows[self.ssel]
        apps = self.settings.setdefault("webapps", [])
        if self._installed(row["url"]):
            self.settings["webapps"] = [w for w in apps
                                        if w.get("url") != row["url"]]
            self.toast("Removed from Apps: " + row["title"])
        else:
            apps.append({"title": row["title"], "url": row["url"]})
            self.toast("Installed to Apps: " + row["title"])
        if not self.dry:
            save_settings(self.settings)
        self.sfx.play("ok")

    def _cli_print(self, s):
        f = dev_font(12)
        limit = max(120, self.w - 120)
        s = s.replace("\t", "    ")
        while True:
            if f.size(s)[0] <= limit or len(s) < 8:
                self.cli_lines.append(s)
                break
            cut = len(s)
            while cut > 8 and f.size(s[:cut])[0] > limit:
                cut -= 4
            self.cli_lines.append(s[:cut])
            s = s[cut:]
        del self.cli_lines[:-400]
        self.cli_scroll = 0

    def _cli_run(self):
        cmd = self.cli_input.strip()
        self.cli_input = ""
        self.cli_hi = -1
        prompt = os.path.basename(self.cli_cwd) or "/"
        self._cli_print("%s> %s" % (prompt, cmd))
        if not cmd:
            return
        self.cli_hist.append(cmd)
        del self.cli_hist[:-50]
        if cmd in ("exit", "quit"):
            self._leave_screen()
            return
        if cmd == "clear":
            self.cli_lines = []
            return
        if cmd == "cd" or cmd.startswith("cd "):
            target = os.path.expanduser(cmd[2:].strip() or "~")
            new = os.path.normpath(os.path.join(self.cli_cwd, target))
            if os.path.isdir(new):
                self.cli_cwd = new
            else:
                self._cli_print("cd: no such directory: %s" % target)
            return
        if self.cli_busy:
            self._cli_print("[busy \u2014 previous command still running]")
            return
        self.cli_busy = True

        def worker(c=cmd, cwd=self.cli_cwd):
            try:
                p = subprocess.run(c, shell=True, capture_output=True,
                                   text=True, timeout=30, cwd=cwd)
                out = ((p.stdout or "") + (p.stderr or "")).rstrip("\n")
                for ln in (out.splitlines() or ["(no output)"]):
                    self._cli_print(ln)
                if p.returncode:
                    self._cli_print("[exit %d]" % p.returncode)
            except subprocess.TimeoutExpired:
                self._cli_print("[timeout after 30s]")
            except Exception as e:
                self._cli_print("EXEPTION!! %s" % e)
            self.cli_busy = False
        threading.Thread(target=worker, daemon=True).start()

    def cli_key(self, ev):
        """Keyboard input while the CLI screen is up. True = consumed."""
        if self.screen != "cli":
            return False
        if ev.type == pygame.TEXTINPUT:
            self.cli_input += ev.text
            return True
        k = ev.key
        if k == pygame.K_RETURN:
            self._cli_run()
        elif k == pygame.K_BACKSPACE:
            self.cli_input = self.cli_input[:-1]
        elif k == pygame.K_ESCAPE:
            self._leave_screen()
        elif k == pygame.K_UP:
            if self.cli_hist:
                self.cli_hi = min(self.cli_hi + 1, len(self.cli_hist) - 1)
                self.cli_input = self.cli_hist[-1 - self.cli_hi]
        elif k == pygame.K_DOWN:
            if self.cli_hi > 0:
                self.cli_hi -= 1
                self.cli_input = self.cli_hist[-1 - self.cli_hi]
            else:
                self.cli_hi = -1
                self.cli_input = ""
        elif k == pygame.K_PAGEUP:
            self.cli_scroll = min(self.cli_scroll + 5, max(0, len(self.cli_lines) - 5))
        elif k == pygame.K_PAGEDOWN:
            self.cli_scroll = max(0, self.cli_scroll - 5)
        return True

    def _load_dir(self, path):
        self.path = os.path.abspath(path)
        try:
            names = sorted(os.listdir(self.path), key=str.lower)
        except OSError as e:
            self.entries = [("..", True, -1), ("(unreadable: %s)" % e.strerror, None, 0)]
            self.bsel = self.bscroll = 0
            return
        full = lambda n: os.path.join(self.path, n)
        dirs = [(n, True, 0) for n in names if os.path.isdir(full(n))]
        files = []
        for n in names:
            if not os.path.isdir(full(n)):
                try:
                    files.append((n, False, os.path.getsize(full(n))))
                except OSError:
                    files.append((n, False, 0))
        self.entries = [("..", True, -1)] + dirs + files
        self.bsel = self.bscroll = 0

    def _make_preview(self, path):
        lines = []
        try:
            with open(path, "rb") as fh:
                chunk = fh.read(4096)
            if b"\x00" in chunk:
                lines = ["<binary file>", human_size(os.path.getsize(path))]
            else:
                for raw in chunk.decode("utf-8", "replace").splitlines():
                    for wl in (wrap_text(raw, 13, False, self.w - 160) or [" "]):
                        lines.append(wl)
                        if len(lines) >= 17:
                            break
                    if len(lines) >= 17:
                        lines.append("\u2026")
                        break
                if not lines:
                    lines = ["(empty file)"]
        except OSError as e:
            lines = ["(unreadable: %s)" % e]
        self.preview = [os.path.basename(path)] + lines

    def _build_info(self):
        dev_font(11)   # resolve the dev font so its status is truthful
        L = [("Firmware", FW_VERSION),
             ("Python", platform.python_version()),
             ("pygame / SDL", "%s / %s" % (pygame.version.ver,
                                           ".".join(map(str, pygame.get_sdl_version())))),
             ("Platform", platform.platform(terse=True)),
             ("Hostname", socket.gethostname()),
             ("IP", primary_ip()),
             ("UI size", "%s (%dx%d logical)" % (ui_size_entry(self.settings)[1],
                                                 self.w, self.h)),
             ("Dev font", DEV_FONT_STATUS[:40]),
             ("Paks", str(len(self.games)))]
        try:
            d = pygame.display.get_desktop_sizes()[0]
            L.insert(7, ("Display", "%dx%d" % d))
        except Exception:
            pass
        try:
            t = int(open("/sys/class/thermal/thermal_zone0/temp").read().strip()) / 1000.0
            L.append(("CPU temp", "%.1f\u00b0C" % t))
        except Exception:
            pass
        return L

    def _open(self, key):
        self.sfx.play("ok")
        if key == "cli":
            self.screen = "cli"
            if not self.cli_lines:
                self._cli_print("GAME KING CLI \u2014 %s" % FW_VERSION)
                self._cli_print("cd / clear / exit are built in. 30s command timeout.")
        elif key == "browser":
            self.screen = "browser"
            self._load_dir(self.path)
        elif key == "pads":
            self.screen = "pads"
        elif key == "info":
            self.screen = "info"
            self.scroll = 0
            self.info_lines = self._build_info()
        elif key == "library":
            self.screen = "library"
            self.scroll = 0
        elif key == "chipset":
            self.settings["chipset"] = not self.settings.get("chipset", False)
            if not self.dry:
                save_settings(self.settings)
            self.toast("Chipset mode: %s" % ("ON" if self.settings["chipset"] else "OFF"))
        elif key == "reset":
            if self.confirm_reset > 0:
                self.confirm_reset = 0.0
                if not self.dry:
                    try:
                        os.unlink(SETTINGS_PATH)
                    except OSError:
                        pass
                self.settings["ui_size"] = "normal"
                self.toast("Settings reset \u2014 UI size applies from next boot")
            else:
                self.confirm_reset = 4.0
        elif key == "boot":
            self.request = ("boot_xmb",)
        elif key == "quit":
            self.request = ("quit",)

    # ---- input ----
    def act(self, a):
        s = self.screen
        if a not in ("ok", "start") or s != "menu" or self.MAIN[self.msel][1] != "reset":
            self.confirm_reset = 0.0
        if s == "menu":
            if a == "up" and self.msel > 0:
                self.msel -= 1; self.sfx.play("tick")
            elif a == "down" and self.msel < len(self.MAIN) - 1:
                self.msel += 1; self.sfx.play("tick")
            elif a in ("ok", "start"):
                self._open(self.MAIN[self.msel][1])
            elif a == "back":
                self.sfx.play("back")
        elif s == "browser":
            if self.preview is not None:
                if a in ("ok", "back", "start"):
                    self.preview = None; self.sfx.play("back")
                return
            if a == "up" and self.bsel > 0:
                self.bsel -= 1; self.sfx.play("tick")
            elif a == "down" and self.bsel < len(self.entries) - 1:
                self.bsel += 1; self.sfx.play("tick")
            elif a in ("ok", "start") and self.entries:
                name, isdir, size = self.entries[self.bsel]
                if isdir is None:
                    self.sfx.play("back")
                elif size == -1:
                    self.sfx.play("ok"); self._load_dir(os.path.dirname(self.path) or "/")
                elif isdir:
                    self.sfx.play("ok"); self._load_dir(os.path.join(self.path, name))
                else:
                    self.sfx.play("ok"); self._make_preview(os.path.join(self.path, name))
            elif a == "back":
                self._leave_screen()
        elif s == "store":
            if a == "up" and self.ssel > 0:
                self.ssel -= 1; self.sfx.play("tick")
            elif a == "down" and self.ssel < len(self.store_rows) - 1:
                self.ssel += 1; self.sfx.play("tick")
            elif a in ("ok", "start"):
                self._store_toggle()
            elif a == "back":
                self._leave_screen()
        elif s == "cli":
            if a == "up":
                self.cli_scroll = min(self.cli_scroll + 3,
                                      max(0, len(self.cli_lines) - 3))
            elif a == "down":
                self.cli_scroll = max(0, self.cli_scroll - 3)
            elif a == "back":
                self._leave_screen()
        elif s in ("info", "library", "pads"):
            if a == "up":
                self.scroll = max(0, self.scroll - 1)
            elif a == "down":
                self.scroll += 1
            elif a in ("ok", "back", "start"):
                self._leave_screen()

    def touch(self, pos):
        x, y = pos
        s = self.screen
        if s == "menu":
            idx = int((y - 116) // 34)
            if 0 <= idx < len(self.MAIN):
                if idx == self.msel:
                    self._open(self.MAIN[idx][1])
                else:
                    self.msel = idx; self.sfx.play("tick")
        elif s == "store":
            idx = int((y - 126) // 26) + self.sscroll
            if 0 <= idx < len(self.store_rows):
                if idx == self.ssel:
                    self._store_toggle()
                else:
                    self.ssel = idx; self.sfx.play("tick")
            elif y < 110:
                self.act("back")
        elif s == "browser":
            if self.preview is not None:
                self.preview = None; self.sfx.play("back")
                return
            idx = int((y - 126) // 24) + self.bscroll
            if 0 <= idx < len(self.entries):
                if idx == self.bsel:
                    self.act("ok")
                else:
                    self.bsel = idx; self.sfx.play("tick")
            elif y < 110:
                self.act("back")
        else:
            self.act("back")

    # ---- frame ----
    def update(self, dt):
        self.cube_t += dt
        if self.confirm_reset > 0:
            self.confirm_reset = max(0.0, self.confirm_reset - dt)
        if self.toast_t > 0:
            self.toast_t -= dt
            if self.toast_t <= 0:
                self.toast_msg = None
        for m in self.motes:
            m[1] -= m[2] * dt
            if m[1] < -3:
                m[1] = self.h + 3
                m[0] = random.uniform(0, self.w)

    def _cube(self, surf):
        cx, cy, r = self.w - 74, 76, 30
        ry, rx = self.cube_t * 0.55, 0.42 + math.sin(self.cube_t * 0.3) * 0.12
        pts = []
        for i in range(8):
            x = -1 if i & 1 else 1
            y = -1 if i & 2 else 1
            z = -1 if i & 4 else 1
            x, z = x * math.cos(ry) - z * math.sin(ry), x * math.sin(ry) + z * math.cos(ry)
            y, z = y * math.cos(rx) - z * math.sin(rx), y * math.sin(rx) + z * math.cos(rx)
            k = 1.0 / (3.2 - z)
            pts.append((cx + x * r * 2.4 * k, cy + y * r * 2.4 * k))
        edges = [(0, 1), (2, 3), (4, 5), (6, 7), (0, 2), (1, 3),
                 (4, 6), (5, 7), (0, 4), (1, 5), (2, 6), (3, 7)]
        s = pygame.Surface((self.w, 150), pygame.SRCALPHA)
        for a, b in edges:
            pygame.draw.line(s, (*self.AMBER, 80), pts[a], pts[b], 1)
        surf.blit(s, (0, 0))

    def _shrink_path(self, p, max_w):
        f = font(14)
        while f.size(p)[0] > max_w and len(p) > 6:
            p = "\u2026" + p[2:]
        return p

    def draw(self, surf):
        surf.fill((3, 4, 9))
        for x, y, _ in self.motes:
            pygame.draw.circle(surf, (46, 40, 30), (int(x), int(y)), 1)
        self._cube(surf)
        text(surf, FW_NAME, 30, self.WHITE, (40, 26), bold=True)
        subtitle = {"store": "WEB STORE", "cli": "COMMAND LINE"}.get(
            self.screen if self.solo_screen else "", "SERVICE MODE")
        if self.solo_screen == "browser":
            subtitle = "FILE BROWSER"
        text(surf, subtitle, 15, self.AMBER, (44, 62), bold=True)
        pygame.draw.line(surf, (72, 62, 42), (40, 90), (self.w - 40, 90))
        text(surf, FW_VERSION, 12, (110, 106, 100), (40, self.h - 26))

        hy = self.h - 20
        draw_button_badge(surf, self.w - 170, hy, 7, BTN_LABEL_OK, self.DIM)
        text(surf, "Select", 13, self.DIM, (self.w - 158, hy), anchor="midleft")
        draw_button_badge(surf, self.w - 96, hy, 7, BTN_LABEL_BACK, self.DIM)
        text(surf, "Back", 13, self.DIM, (self.w - 84, hy), anchor="midleft")

        s = self.screen
        if s == "menu":
            for i, (label, key) in enumerate(self.MAIN):
                if key == "chipset":
                    label += ": %s" % ("ON" if self.settings.get("chipset") else "OFF")
                y = 116 + i * 34
                on = i == self.msel
                if on:
                    text(surf, "\u25b6", 16, self.AMBER, (52, y + 8))
                text(surf, label, 19, self.WHITE if on else self.DIM, (78, y),
                     bold=on)
            if self.confirm_reset > 0:
                text(surf, "Press again to wipe settings.json", 14, self.AMBER,
                     (78, 116 + len(self.MAIN) * 34 + 6))
        elif s == "browser":
            text(surf, self._shrink_path(self.path, self.w - 90), 14, self.AMBER, (40, 100))
            nrows = max(3, (self.h - 176) // 24)
            if self.bsel < self.bscroll:
                self.bscroll = self.bsel
            if self.bsel >= self.bscroll + nrows:
                self.bscroll = self.bsel - nrows + 1
            for row, (name, isdir, size) in enumerate(
                    self.entries[self.bscroll:self.bscroll + nrows]):
                idx = self.bscroll + row
                y = 126 + row * 24
                on = idx == self.bsel
                label = name + ("/" if isdir and size != -1 else "")
                if size == -1:
                    label = "../"
                text(surf, label[:60], 15, self.WHITE if on else self.DIM,
                     (64, y), bold=on)
                if isdir is False:
                    text(surf, human_size(size), 13, (110, 106, 100),
                         (self.w - 48, y + 1), anchor="topright")
                if on:
                    text(surf, "\u25b6", 13, self.AMBER, (44, y + 2))
            if self.preview is not None:
                panel = pygame.Rect(50, 74, self.w - 100, self.h - 140)
                pygame.draw.rect(surf, (8, 9, 14), panel, border_radius=8)
                pygame.draw.rect(surf, (120, 100, 60), panel, 1, border_radius=8)
                text(surf, self.preview[0], 15, self.AMBER,
                     (panel.x + 16, panel.y + 10), bold=True)
                for li, line in enumerate(self.preview[1:]):
                    text(surf, line, 13, (200, 198, 192),
                         (panel.x + 16, panel.y + 36 + li * 17))
        elif s == "pads":
            if not self.joys:
                text(surf, "No pads detected. Plug or pair one.", 17, self.DIM,
                     (self.w // 2, self.h // 2), anchor="center")
            for ji, j in enumerate(self.joys[:2]):
                base = 104 + ji * ((self.h - 150) // 2)
                try:
                    name = j.get_name()[:44]
                    text(surf, "%d: %s" % (ji, name), 15, self.WHITE, (48, base), bold=True)
                    nb = j.get_numbuttons()
                    for b in range(min(nb, 20)):
                        bx = 48 + (b % 16) * 26
                        by = base + 24 + (b // 16) * 26
                        r = pygame.Rect(bx, by, 20, 20)
                        if j.get_button(b):
                            pygame.draw.rect(surf, self.AMBER, r, border_radius=4)
                            tcol = (20, 16, 8)
                        else:
                            pygame.draw.rect(surf, (78, 72, 60), r, 1, border_radius=4)
                            tcol = self.DIM
                        text(surf, str(b), 11, tcol, r.center, anchor="center")
                    ay = base + 24 + ((min(nb, 20) - 1) // 16 + 1) * 26 + 4
                    for ai in range(min(j.get_numaxes(), 6)):
                        v = j.get_axis(ai)
                        bx = 48 + (ai % 3) * ((self.w - 110) // 3)
                        by = ay + (ai // 3) * 22
                        bar = pygame.Rect(bx + 26, by + 3, 110, 8)
                        pygame.draw.rect(surf, (60, 56, 48), bar, 1)
                        mx = bar.x + int((v + 1) / 2 * (bar.w - 4)) + 2
                        pygame.draw.rect(surf, self.AMBER, (mx - 2, bar.y - 2, 4, bar.h + 4))
                        text(surf, "a%d" % ai, 12, self.DIM, (bx, by))
                    for hi in range(j.get_numhats()):
                        text(surf, "hat%d %s" % (hi, j.get_hat(hi)), 12, self.DIM,
                             (self.w - 150, base))
                except Exception:
                    text(surf, "(pad went away)", 14, self.DIM, (48, base + 24))
        elif s == "store":
            text(surf, self.store_state, 12, (110, 106, 100),
                 (self.w - 48, 100), anchor="topright")
            text(surf, "A adds to Apps \u00b7 press again to remove", 13,
                 self.DIM, (48, 100))
            nrows = max(3, (self.h - 190) // 26)
            if self.ssel < self.sscroll:
                self.sscroll = self.ssel
            if self.ssel >= self.sscroll + nrows:
                self.sscroll = self.ssel - nrows + 1
            for row, w in enumerate(self.store_rows[self.sscroll:self.sscroll + nrows]):
                idx = self.sscroll + row
                y = 126 + row * 26
                on = idx == self.ssel
                if on:
                    text(surf, "\u25b6", 13, self.AMBER, (44, y + 2))
                text(surf, w["title"], 16, self.WHITE if on else self.DIM,
                     (64, y), bold=on)
                host = w["url"].split("//")[-1].split("/")[0]
                text(surf, host, 12, (110, 106, 100), (self.w // 2, y + 3))
                if self._installed(w["url"]):
                    text(surf, "INSTALLED", 12, self.AMBER,
                         (self.w - 48, y + 3), anchor="topright")
        elif s == "cli":
            f = dev_font(12)
            lh = f.get_height() + 3
            top, bottom = 100, self.h - 62
            rows = max(3, (bottom - top) // lh)
            start = max(0, len(self.cli_lines) - rows - self.cli_scroll)
            window = self.cli_lines[start:start + rows]
            y = top
            for ln in window:
                col = self.AMBER if "> " in ln[:24] else (205, 235, 205)
                img = f.render(ln, True, col)
                surf.blit(img, (48, y))
                y += lh
            prompt = os.path.basename(self.cli_cwd) or "/"
            cursor = "_" if int(time.time() * 2.5) % 2 else " "
            state = " [running]" if self.cli_busy else ""
            pline = "%s> %s%s%s" % (prompt, self.cli_input, cursor, state)
            img = f.render(pline, True, self.WHITE)
            surf.blit(img, (48, self.h - 54))
            if self.cli_scroll:
                text(surf, "\u2191 %d more" % self.cli_scroll, 12, self.DIM,
                     (self.w - 48, 100), anchor="topright")
        elif s in ("info", "library"):
            if s == "info":
                rows = self.info_lines or []
            else:
                rows = [(g.title, os.path.relpath(g.script, BASE_DIR)) for g in self.games] \
                       or [("(empty)", "drop Paks into ./games")]
            nrows = max(3, (self.h - 170) // 26)
            self.scroll = clamp(self.scroll, 0, max(0, len(rows) - nrows))
            for row, (k, v) in enumerate(rows[self.scroll:self.scroll + nrows]):
                y = 112 + row * 26
                text(surf, str(k), 15, self.DIM, (56, y))
                text(surf, str(v), 15, self.WHITE, (250, y))

        if self.toast_msg:
            text(surf, self.toast_msg, 14, self.AMBER, (self.w // 2, self.h - 46),
                 anchor="center")

# -------------------------------------------------------- chipset overlay ---
class ChipsetOverlay:
    """DEVELOPER/CHIPSET MODE. Every corner earns its keep.

    Live diagnostics stacked over whatever the launcher is drawing, in
    Dotrice Bold Expanded, in colours no design review would survive.
    """
    GRN, YEL, CYN, MAG, ORG, RED, WHT = ((110, 255, 130), (255, 235, 90),
        (120, 220, 255), (255, 130, 240), (255, 175, 80), (255, 95, 95),
        (245, 245, 245))
    SPIN = "|/-\\"

    def __init__(self, size, settings):
        self.w, self.h = size
        self.settings = settings
        self.force = False          # smoke keeps it on regardless of settings
        self.t0 = time.time()
        self.frame = 0
        self.acc = 99.0
        self.slow = {}
        self.log = []
        self.last_act = "-"
        self.static = [
            "%s %s" % (FW_NAME, FW_VERSION.replace("bootleg firmware ", "")),
            "PY %s  PG %s  SDL %s" % (platform.python_version(),
                                      pygame.version.ver,
                                      ".".join(map(str, pygame.get_sdl_version()))),
        ]

    def enabled(self):
        return self.force or bool(self.settings.get("chipset"))

    def note(self, msg):
        self.last_act = msg
        self.log.append("%s %s" % (datetime.datetime.now().strftime("%H:%M:%S"), msg))
        del self.log[:-6]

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
            for line in open("/proc/meminfo"):
                if line.startswith("MemAvailable"):
                    s["avail"] = "%dM" % (int(line.split()[1]) // 1024)
                    break
        except Exception:
            s["avail"] = "n/a"
        try:
            s["load"] = "%.2f %.2f %.2f" % os.getloadavg()
        except Exception:
            s["load"] = "n/a"
        try:
            t = int(open("/sys/class/thermal/thermal_zone0/temp").read().strip()) / 1000.0
            s["temp"] = "%.1fC" % t
        except Exception:
            s["temp"] = "n/a"
        s["drv"] = pygame.display.get_driver() if pygame.display.get_init() else "?"
        self.slow = s

    def update(self, dt):
        self.frame += 1
        self.acc += dt
        if self.acc >= 0.5:
            self.acc = 0.0
            self._refresh_slow()

    def _line(self, surf, s, x, y, color, align="left", size=11):
        f = dev_font(size)
        img = f.render(s, True, color)
        sh = f.render(s, True, (0, 0, 0))
        if align == "right":
            x -= img.get_width()
        surf.blit(sh, (x + 1, y + 1))
        surf.blit(img, (x, y))
        return y + img.get_height() + 1

    def draw(self, surf, clock, mode, xmb, devmenu, joys, scene):
        if not self.enabled():
            return
        W, H, sl = self.w, self.h, self.slow
        # top-left: identity (green)
        y = 4
        y = self._line(surf, "DEVELOPER/CHIPSET MODE", 6, y, self.GRN, size=12)
        for s in self.static:
            y = self._line(surf, s, 6, y, self.GRN)
        y = self._line(surf, "DRV %s  UP %ds" % (sl.get("drv", "?"),
                                                 int(time.time() - self.t0)), 6, y, self.GRN)
        y = self._line(surf, "FONT %s" % DEV_FONT_STATUS[:34], 6, y, self.GRN)
        if xmb is not None and getattr(xmb, "disks", None):
            y = self._line(surf, "DISK %s" % ",".join(
                os.path.basename(d["path"]) or d["path"] for d in xmb.disks)[:30],
                6, y, self.GRN)
        # top-centre: frame counter + spinner (white)
        self._line(surf, "F%07d %s" % (self.frame, self.SPIN[self.frame % 4]),
                   W // 2 - 40, 4, self.WHT, size=12)
        # top-right: timing / video (yellow)
        y = 34
        y = self._line(surf, "FPS %5.1f RAW %2dms" % (clock.get_fps(),
                                                      clock.get_rawtime()),
                       W - 6, y, self.YEL, "right", size=12)
        y = self._line(surf, "LOG %dx%d" % (W, H), W - 6, y, self.YEL, "right")
        y = self._line(surf, "MODE %s  SIZE %s" % (mode, self.settings.get("ui_size", "?")),
                       W - 6, y, self.YEL, "right")
        # left-mid: machine (cyan)
        y = int(H * 0.30)
        y = self._line(surf, "RSS %s AVAIL %s" % (sl.get("rss", "?"), sl.get("avail", "?")),
                       6, y, self.CYN)
        y = self._line(surf, "LOAD %s" % sl.get("load", "?"), 6, y, self.CYN)
        y = self._line(surf, "TEMP %s CORES %d" % (sl.get("temp", "?"),
                                                   os.cpu_count() or 0), 6, y, self.CYN)
        # right-mid: pads (magenta)
        y = int(H * 0.30)
        if not joys:
            y = self._line(surf, "PAD NONE", W - 6, y, self.MAG, "right")
        for ji, j in enumerate(joys[:2]):
            try:
                y = self._line(surf, "J%d %s" % (ji, j.get_name()[:20].upper()),
                               W - 6, y, self.MAG, "right")
                hat = j.get_hat(0) if j.get_numhats() else (0, 0)
                ax = [j.get_axis(a) for a in range(min(2, j.get_numaxes()))]
                y = self._line(surf, "HAT %+d%+d AX %s" %
                               (hat[0], hat[1], " ".join("%+.2f" % a for a in ax) or "-"),
                               W - 6, y, self.MAG, "right")
                btns = " ".join(str(b) for b in range(j.get_numbuttons())
                                if j.get_button(b)) or "-"
                y = self._line(surf, "BTN %s" % btns[:24], W - 6, y, self.MAG, "right")
            except Exception:
                y = self._line(surf, "J%d GONE" % ji, W - 6, y, self.MAG, "right")
        # bottom-left: ui internals (orange)
        y = H - 92
        if scene:
            y = self._line(surf, "SCR BOOT T %.2f" % scene.t, 6, y, self.ORG)
        elif mode == "SERVICE" and devmenu:
            y = self._line(surf, "SCR %s SEL %d" % (devmenu.screen.upper(), devmenu.msel),
                           6, y, self.ORG)
            y = self._line(surf, "PATH %s" % devmenu.path[-30:], 6, y, self.ORG)
        elif xmb:
            y = self._line(surf, "CAT %d ITEM %d" % (xmb.ci, xmb.sel.get(xmb.ci, 0)),
                           6, y, self.ORG)
            y = self._line(surf, "ACX %.3f AIY %.3f" %
                           (xmb.acx, xmb.aiy.get(xmb.ci, 0.0)), 6, y, self.ORG)
            y = self._line(surf, "PAKS %d OVL %s" %
                           (len(xmb.games), (xmb.overlay or {}).get("kind", "-")),
                           6, y, self.ORG)
        mx, my = pygame.mouse.get_pos()
        self._line(surf, "PTR %d,%d ACT %s" % (mx, my, self.last_act[:16]), 6, y, self.ORG)
        # bottom-right: event log (red)
        y = H - 92
        for entry in self.log[-5:]:
            y = self._line(surf, entry[:40], W - 6, y, self.RED, "right")

# ---------------------------------------------------------- guide watcher ---
class GuideWatcher:
    """Watches /dev/input for the pad's home/guide button while a game runs.

    The launcher hands SDL's display and audio to the child, so it can't use
    pygame events of its own here — it reads raw evdev instead. Each open fd
    gets its own event queue, so this never steals input from the game.
    """
    def __init__(self):
        self.fmt = "llHHi"
        self.sz = struct.calcsize(self.fmt)
        self.fds = []
        for path in sorted(glob.glob("/dev/input/event*")):
            try:
                self.fds.append(os.open(path, os.O_RDONLY | os.O_NONBLOCK))
            except OSError:
                pass

    def pressed(self):
        hit = False
        for fd in self.fds:
            while True:
                try:
                    data = os.read(fd, self.sz * 32)
                except (BlockingIOError, InterruptedError):
                    break
                except OSError:
                    break
                if not data:
                    break
                for off in range(0, len(data) - self.sz + 1, self.sz):
                    _sec, _usec, etype, code, value = struct.unpack_from(self.fmt, data, off)
                    if etype == 1 and code in GUIDE_CODES and value == 1:
                        hit = True
        return hit

    def close(self):
        for fd in self.fds:
            try:
                os.close(fd)
            except OSError:
                pass
        self.fds = []

# ------------------------------------------------------------------ input ---
class NavRepeat:
    """Turns held joystick directions into repeated nav actions."""
    def __init__(self):
        self.dir = (0, 0)
        self.timer = 0.0

    def poll(self, joys, dt):
        dx = dy = 0
        for j in joys:
            try:
                if j.get_numhats() > 0:
                    hx, hy = j.get_hat(0)
                    dx = dx or hx
                    dy = dy or -hy
                if j.get_numaxes() >= 2:
                    ax, ay = j.get_axis(0), j.get_axis(1)
                    if abs(ax) > AXIS_DEADZONE: dx = dx or (1 if ax > 0 else -1)
                    if abs(ay) > AXIS_DEADZONE: dy = dy or (1 if ay > 0 else -1)
            except Exception:
                pass
        d = (dx, dy)
        actions = []
        if d != self.dir:
            self.dir = d
            self.timer = NAV_REPEAT_FIRST
            actions += self._emit(d)
        elif d != (0, 0):
            self.timer -= dt
            if self.timer <= 0:
                self.timer = NAV_REPEAT
                actions += self._emit(d)
        return actions

    def _emit(self, d):
        out = []
        if d[0] < 0: out.append("left")
        if d[0] > 0: out.append("right")
        if d[1] < 0: out.append("up")
        if d[1] > 0: out.append("down")
        return out

# ---------------------------------------------------------------- session ---
def open_joysticks():
    joys = []
    for i in range(pygame.joystick.get_count()):
        try:
            joys.append(pygame.joystick.Joystick(i))
        except Exception:
            pass
    return joys

def init_display(windowed, size):
    if windowed:
        try:
            # drag the window to any size; content scales with it
            return pygame.display.set_mode(size, pygame.SCALED | pygame.RESIZABLE)
        except pygame.error:
            return pygame.display.set_mode(size)
    try:
        return pygame.display.set_mode(size, pygame.FULLSCREEN | pygame.SCALED, vsync=1)
    except (pygame.error, TypeError):
        pass
    try:
        return pygame.display.set_mode(size, pygame.FULLSCREEN | pygame.SCALED)
    except pygame.error:
        pass
    try:
        return pygame.display.set_mode((0, 0), pygame.FULLSCREEN)
    except pygame.error:
        return pygame.display.set_mode(size)

def start_held(joys, window=0.25):
    """True if any pad's Start is down during the first moments of boot."""
    end = time.time() + window
    while time.time() < end:
        pygame.event.pump()
        for j in joys:
            try:
                for b in START_BUTTONS:
                    if b < j.get_numbuttons() and j.get_button(b):
                        return True
            except Exception:
                pass
        time.sleep(0.03)
    return False

SMOKE_SCRIPT = [
    (10, "right"), (25, "down"), (40, "ok"), (55, "back"), (70, "left"),
    (85, "down"), (100, "down"), (115, "up"), (130, "ok"),
    (150, "right"), (165, "right"), (180, "down"), (195, "ok"),
    (210, "back"), (222, "__cycle__"), (250, "__launch__"),
]

DEV_SMOKE_SCRIPT = [
    (10, "down"), (20, "down"), (30, "ok"), (45, "back"),
    (60, "up"), (70, "up"), (80, "ok"), (95, "down"), (105, "ok"),
    (120, "back"), (130, "back"), (145, "__boot__"), (185, "__devok__"),
]

def run_session(*a, **kw):
    """Wrapper so the media watcher always stops with the session."""
    media_holder = {}
    kw["_media_holder"] = media_holder
    try:
        return _run_session(*a, **kw)
    finally:
        w = media_holder.get("w")
        if w:
            w.stop()

def _run_session(windowed, boot, smoke, settings, pending_toast=None,
                 smoke_state=None, restore=None, dev=False, _media_holder=None):
    """Returns ("quit",), ("restart", state) or ("launch", Game)."""
    if smoke:
        os.environ["SDL_VIDEODRIVER"] = "dummy"
        os.environ["SDL_AUDIODRIVER"] = "dummy"
        windowed = True
    try:
        pygame.mixer.pre_init(44100, -16, 2, 512)
    except Exception:
        pass
    pygame.init()
    _FONT_CACHE.clear()   # never reuse Font handles across an SDL teardown
    try:
        pygame.mixer.init()
    except Exception:
        pass
    pygame.mouse.set_visible(windowed)
    pygame.key.set_repeat(350, 130)
    screen = init_display(windowed, ui_size_entry(settings)[2])
    pygame.display.set_caption("%s \u2014 %s" % (FW_NAME, FW_COMPANY))
    size = screen.get_size()
    clock = pygame.time.Clock()
    sfx = Sfx()
    games = scan_games()
    joys = open_joysticks()
    nav = NavRepeat()

    if boot and not dev and not smoke:
        dev = start_held(joys)
    music_on = play_music(MUSIC_BOOT_DEV if dev else MUSIC_BOOT) if boot else False

    scene = BootScene(size, games, sfx, speed=8.0 if smoke else 1.0,
                      dev=dev, quiet=music_on) if boot else None
    bg = Background(size)
    xmb = XMB(size, sfx, games, toast=pending_toast, settings=settings, restore=restore)
    xmb.dry = smoke
    devmenu = DevMenu(size, sfx, settings, games)
    devmenu.joys = joys
    devmenu.dry = smoke
    ui = devmenu if dev else xmb
    media = MediaWatcher()
    try:
        media.poll_once()          # seed quietly: a disk already in the drive
        xmb.disks = list(media.disks)   # is present, not "just inserted", so
        xmb._build()                    # returning from a game can't re-boot it
    except Exception:
        pass
    media_gen = media.generation
    if _media_holder is not None:
        _media_holder["w"] = media
    media.start()

    chip = ChipsetOverlay(size, settings)
    chip.force = smoke          # smoke always exercises the overlay draw path
    if boot:
        chip.note("COLD BOOT" + (" DEV" if dev else ""))

    def do(a):
        chip.note("ACT " + a.upper())
        ui.act(a)

    script = DEV_SMOKE_SCRIPT if (smoke and dev) else SMOKE_SCRIPT
    frame = 0
    smoke_i = 0

    while True:
        dt = clamp(clock.tick(60) / 1000.0, 0.0, 0.05)
        frame += 1

        for ev in pygame.event.get():
            if ev.type == pygame.QUIT:
                return ("quit",)
            if ev.type == pygame.JOYDEVICEADDED:
                joys = open_joysticks()
                if devmenu:
                    devmenu.joys = joys
            if (not scene and isinstance(ui, DevMenu) and ui.screen == "cli"
                    and ev.type in (pygame.TEXTINPUT, pygame.KEYDOWN)):
                if ev.type == pygame.TEXTINPUT:
                    ui.cli_key(ev)
                    continue
                if ev.key != pygame.K_F3 and ui.cli_key(ev):
                    continue
            if ev.type == pygame.KEYDOWN:
                if ev.key == pygame.K_F3:
                    settings["chipset"] = not settings.get("chipset", False)
                    if not smoke:
                        save_settings(settings)
                    xmb._build()
                    chip.note("CHIPSET " + ("ON" if settings["chipset"] else "OFF"))
                    continue
                if scene:
                    scene.skip()
                    continue
                keymap = {pygame.K_LEFT: "left", pygame.K_RIGHT: "right",
                          pygame.K_UP: "up", pygame.K_DOWN: "down",
                          pygame.K_RETURN: "ok", pygame.K_SPACE: "ok",
                          pygame.K_ESCAPE: "back", pygame.K_BACKSPACE: "back"}
                if ev.key in keymap:
                    do(keymap[ev.key])
            if ev.type == pygame.JOYBUTTONDOWN:
                if scene:
                    scene.skip()
                    continue
                ok_set, back_set = pad_buttons(settings)
                if ev.button in ok_set:
                    do("ok")
                elif ev.button in back_set:
                    do("back")
                elif ev.button in START_BUTTONS:
                    do("start")
            if ev.type == pygame.MOUSEBUTTONDOWN and ev.button == 1:
                if scene:
                    scene.skip()
                else:
                    chip.note("TAP %d,%d" % ev.pos)
                    ui.touch(ev.pos)

        if scene:
            scene.update(dt)
            scene.draw(screen)
            if scene.done:
                scene = None
                if not music_on:
                    sfx.play("ok")
        else:
            if media.generation != media_gen:
                media_gen = media.generation
                if ui is xmb:
                    xmb.set_disks(media.disks)
                    chip.note("MEDIA %d DISK(S)" % len(media.disks))
                else:
                    xmb.disks = list(media.disks)
                    xmb._build()
            for a in nav.poll(joys, dt):
                do(a)
            if smoke and smoke_i < len(script) and frame >= script[smoke_i][0] + 40:
                a = script[smoke_i][1]
                smoke_i += 1
                if a == "__cycle__":
                    if smoke_state is not None and not smoke_state.get("cycled"):
                        smoke_state["cycled"] = True
                        for cat in xmb.cats:
                            for it in cat.items:
                                if it.kind == "uisize":
                                    xmb._activate(it)
                                    break
                elif a == "__boot__":
                    if ui is not xmb:
                        ui.request = ("boot_xmb",)
                elif a == "__devok__":
                    print("SMOKE DEV OK \u2014 service menu + handoff at %dx%d, %d Paks"
                          % (size[0], size[1], len(games)))
                    return ("quit",)
                elif a == "__launch__":
                    if smoke_state is not None and not smoke_state.get("relaunched"):
                        smoke_state["relaunched"] = True
                        fd, noop = tempfile.mkstemp(suffix=".py")
                        os.write(fd, b"import sys; sys.exit(0)\n")
                        os.close(fd)
                        smoke_state["noop"] = noop
                        return ("launch", Game("Smoke Noop", "", noop, os.path.dirname(noop)))
                    print("SMOKE OK \u2014 relaunch survived at %dx%d, %d Paks in library"
                          % (size[0], size[1], len(games)))
                    return ("quit",)
                else:
                    do(a)
            ui.update(dt)
            if ui is xmb:
                bg.update(dt)
                bg.draw(screen)
            ui.draw(screen)
            req = ui.request
            if req:
                ui.request = None
                chip.note("REQ " + str(req[0]).upper())
                if req[0] == "boot_xmb":
                    xmb.refresh()
                    ui = xmb
                    sfx.play("ok")
                elif req[0] == "service":
                    devmenu.screen = req[1]
                    devmenu.solo_screen = req[1]
                    if req[1] == "browser":
                        devmenu._load_dir(devmenu.path)
                    elif req[1] == "store":
                        devmenu._store_open()
                    ui = devmenu
                else:
                    return req

        chip.update(dt)
        mode = "BOOT" if scene else ("SERVICE" if ui is devmenu else "XMB")
        chip.draw(screen, clock, mode, xmb, devmenu, joys, scene)
        pygame.display.flip()

def launch_child(argv, cwd, windowed, env_extra=None):
    # Hand only the display and audio to the child; keep pygame itself alive.
    # A full pygame.quit() here leaves cached Font handles dangling, which
    # segfaults on the first menu draw after returning.
    try:
        pygame.mixer.quit()
    except Exception:
        pass
    pygame.display.quit()
    env = os.environ.copy()
    if windowed:
        env["GK_WINDOWED"] = "1"
    if env_extra:
        env.update(env_extra)
    try:
        proc = subprocess.Popen(argv, cwd=cwd, env=env)
    except Exception:
        return -1, False
    watcher = GuideWatcher()
    killed = False
    try:
        while True:
            rc = proc.poll()
            if rc is not None:
                break
            if watcher.pressed():
                killed = True
                proc.terminate()
                try:
                    proc.wait(timeout=2)
                except subprocess.TimeoutExpired:
                    proc.kill()
                    proc.wait()
                rc = proc.returncode
                break
            time.sleep(0.02)
    finally:
        watcher.close()
    return rc, killed

CHIPSET_SHIM = os.path.join(BASE_DIR, "gkchipset.py")

def launch_game(game, windowed, chipset=False):
    """Chipset mode runs Paks through the shim so the HUD follows them in."""
    argv = [sys.executable, game.script]
    env_extra = None
    if chipset and os.path.isfile(CHIPSET_SHIM):
        argv = [sys.executable, CHIPSET_SHIM, game.script]
        env_extra = {"GK_TITLE": game.title, "GK_CHIPSET": "1"}
    return launch_child(argv, game.cwd, windowed, env_extra)

def main():
    ap = argparse.ArgumentParser(description="GAME KING bootleg firmware")
    ap.add_argument("--windowed", action="store_true", help="800x480 window (dev)")
    ap.add_argument("--dev", action="store_true", help="boot into the service menu")
    ap.add_argument("--smoke", action="store_true", help="headless self-test")
    ap.add_argument("--smoke-dev", action="store_true", help="headless service-menu self-test")
    args = ap.parse_args()

    smoke = args.smoke or args.smoke_dev
    settings = load_settings()
    boot = True
    pending = None
    restore = None
    smoke_state = {"relaunched": False} if smoke else None
    while True:
        result = run_session(args.windowed, boot, smoke, settings,
                             pending_toast=pending, smoke_state=smoke_state,
                             restore=restore,
                             dev=(args.dev or args.smoke_dev) if boot else False)
        boot = False
        pending = None
        restore = None
        if result[0] == "launch":
            game = result[1]
            rc, killed = launch_game(game, args.windowed,
                                     chipset=settings.get("chipset", False))
            if rc != 0 and not killed:
                pending = "EXEPTION!! %s exited with code %s. Please restart your console (optional)." \
                          % (game.title, rc)
        elif result[0] == "spawn":
            rc, killed = launch_child(result[1], BASE_DIR, args.windowed)
            if rc != 0 and not killed:
                pending = "EXEPTION!! %s exited with code %s." % (result[2], rc)
        elif result[0] == "restart":
            restore = result[1]
            pending = restore.pop("toast", None)
        elif result[0] == "update_exec":
            pygame.quit()
            argv = [sys.executable, os.path.abspath(__file__)]
            if args.windowed:
                argv.append("--windowed")
            os.execv(sys.executable, argv)
        else:
            break
    if smoke_state and smoke_state.get("noop"):
        try:
            os.unlink(smoke_state["noop"])
        except OSError:
            pass
    pygame.quit()

if __name__ == "__main__":
    main()
