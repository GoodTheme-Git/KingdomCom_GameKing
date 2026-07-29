# Developing for the Game King

Developer manual for the KingdomCom® Game King firmware. If you only want to
run the thing, `README.md` is the shorter document and the one you want.

Everything here describes code in this repository as of firmware **1.2.3
· Anywaysies Watch**.

---

## 1. What this actually is

A bootleg games console firmware for a Raspberry Pi with a 7" touch panel and
a pair of 8BitDo pads. It boots with a PlayStation-2-flavoured ceremony into a
PlayStation-3-flavoured cross-media-bar, and it runs ordinary Python programs
as if they were console titles.

Three deliberate design commitments explain most of the code:

1. **The firmware never exits.** The Pi autostarts it; if the process dies the
   user gets a blank screen and a sense of loss. Games run as child processes
   and the launcher outlives them.
2. **Titles are unmodified Python.** A GamePak is a `.py` file. No SDK, no
   manifest required, no imports from the launcher. Anything you could run
   with `python3 thing.py` is a title.
3. **It behaves like hardware.** Boot ceremony, disk media, service mode,
   firmware updates over the air. The fiction is the specification.

## 2. Repository layout

```
gameking.py                the firmware: boot, bar, service mode, everything
gkchipset.py               shim that draws the dev HUD inside running games
games/                     GamePaks (see §6)
apps/                      applets — same formats, listed under Apps
extras/make_release.py     publishes a firmware release for OTA
extras/gameking.service    systemd unit for boot-to-console
Dotrice-Bold-Expanded.otf  developer overlay typeface (+ .ttf twin)
start.mp3 / boot_alt.mp3   boot audio (normal / service)
settings.json              created at runtime — not committed
```

Two files are the firmware: `gameking.py` (~2750 lines) and `gkchipset.py`
(~250). Both are pure `pygame`, with `numpy` optional (it synthesises the boot
chime; without it you lose the chime and nothing else).

## 3. Development loop

Work on a laptop, not the Pi — it's the same code either way:

```bash
python3 gameking.py --windowed     # resizable window, content scales
python3 gameking.py --dev          # straight into service mode
python3 gameking.py --smoke        # headless self-test, exits 0 on success
python3 gameking.py --smoke-dev    # headless service-mode self-test
```

The two smoke suites are the test harness. They run against SDL's dummy video
and audio drivers, drive a scripted sequence of inputs through the real event
loop, exercise a launch-and-return cycle, and print a line ending `OK`. They
run in a few seconds and they have caught every regression that matters in
this codebase. Run both before you commit.

Smoke mode sets a `dry` flag on the UI objects. Anything with consequences —
launching, ejecting, suspending, rebooting, writing `settings.json` — checks
that flag and reports what it *would* have done. Extending the firmware with
a new destructive action means honouring `dry` too, or your test run will
suspend the machine it is testing on.

## 4. Process model

The single most important diagram in the codebase:

```
 gameking.py (never exits)
   │
   ├── run_session() ──► boot ceremony ──► XMB or DevMenu ──► returns a result
   │                                                             │
   │   ┌─────────────────────────────────────────────────────────┘
   │   ▼
   ├── ("launch", Game) ──► launch_child()
   │        display+audio handed to the child, launcher polls evdev
   │        for the home button, reaps the child, re-enters run_session()
   │
   ├── ("spawn", argv, label) ─► same, for browsers and web apps
   ├── ("restart", state) ─────► new session, UI size changed, selection kept
   ├── ("update_exec",) ───────► os.execv into freshly installed firmware
   └── ("quit",) ──────────────► only from service mode, for desktop dev
```

Why children rather than imports: a title that crashes, leaks, or calls
`pygame.quit()` must not take the console with it. Subprocess isolation is the
whole reason a bad Pak is an EXEPTION!! toast rather than a black screen.

Why the launcher keeps `pygame` initialised while a child runs: it releases
only `display` and `mixer`. Calling `pygame.quit()` tears down SDL_ttf and
leaves the cached `Font` objects dangling, which segfaults on the first menu
draw after the child returns. See §11.

### Session lifecycle

`main()` loops over `run_session()`. A session owns the display, the XMB, the
service menu, the media watcher, the chipset overlay, and the event loop; it
returns one of the results above and everything is rebuilt on the next call.
That is why UI-size changes restart the session rather than reflow the layout,
and why `_FONT_CACHE` is cleared at the top of each session.

### The request protocol

UI objects (`XMB`, `DevMenu`) never act on the world directly for anything
that outlives a frame. They set `self.request` to a tuple; the session loop
picks it up, clears it, and either handles it in place (`boot_xmb`, `service`)
or returns it to `main()`. Keep it that way — it is what makes the UI testable
without a display.

## 5. Module map of `gameking.py`

The file is sectioned with `# ---- name ----` banners in this order:

| Section | Contents |
|---|---|
| config | `FW_BUILD`, `FW_CODENAME`, paths, button maps, `UI_SIZES`, store catalog |
| settings | `load_settings` / `save_settings` — every key is coerced on load |
| utils | `clamp`, `approach`, colour helpers, font cache, `text`, `wrap_text` |
| sfx | `Sfx` — runtime-synthesised blips; silent without numpy |
| games | `Game`, `scan_dir`, `scan_games`, `scan_apps` |
| media | disk detection, mounting, `scan_disk`, `eject_disk`, `MediaWatcher` |
| icons | `draw_*_icon`, `draw_icon`, `draw_button_badge` |
| background | `Background` — the month-tinted XMB wave |
| boot scene | `BootScene` — splash, tower field, wordmark |
| updater | `parse_build`, `Updater` |
| XMB | `Item`, `Category`, `XMB` — the bar |
| service menu | `DevMenu` — browser, pad tester, CLI, store, info |
| chipset overlay | `ChipsetOverlay` — the menu-side HUD |
| guide watcher | `GuideWatcher` — evdev home-button reaper |
| input | `NavRepeat`, joystick helpers |
| session | `run_session`, `_run_session`, `launch_child`, `launch_game`, `main` |

Line numbers go stale; the banners don't. Grep for the banner.

## 6. Content formats

### GamePaks and applets

`games/` and `apps/` use identical rules (`scan_dir`). Entries beginning `_`
or `.` are ignored.

```
games/blockade.py              → "Blockade"
games/starfall/main.py         → folder Pak
games/starfall/game.json       → {"title": "...", "desc": "..."}   optional
```

Folder entry resolution, in order: `main.py`, then `game.json`'s `"entry"`,
then a lone `.py` in the folder. That last rule exists so a Pak dropped in
whole — say `hl0/hl0_3d.py` with its assets — works with no metadata at all.

Titles are launched with `cwd` set to their own folder, so relative asset
paths work. Nothing is imported into the launcher's process.

**Writing a well-behaved Pak.** There is no required API, but a title that
does these things feels like it belongs:

```python
import os, pygame
pygame.init()
if os.environ.get("GK_WINDOWED"):
    screen = pygame.display.set_mode((800, 480))
else:
    try:
        screen = pygame.display.set_mode((800, 480), pygame.FULLSCREEN | pygame.SCALED)
    except pygame.error:
        screen = pygame.display.set_mode((800, 480))
```

Render at 800×480 and let SDL scale it. Quit on Start (buttons 6/7/9/11) and
on Escape. Exit 0 when finished — a non-zero exit raises an EXEPTION!! toast
on the bar, which is correct for a crash and rude for a normal ending.

`GK_WINDOWED=1` is set when the launcher itself is windowed; `GK_TITLE` and
`GK_CHIPSET` are set when launched through the chipset shim.

### KDS disks

Removable media labelled `GAMEKING` (or carrying a `GAMEKING.DSK` marker at
its root) appears as its own category at the front of the bar. Layouts tried
in order:

```
games/                 a compilation disk, scanned like ./games
disk.json              {"title","desc","entry","autorun"}
autorun.py / main.py   single title
(a lone .py at the root)
```

Single-title disks boot after a four-second countdown unless `"autorun":
false` or the `disk_autorun` setting says otherwise.

```bash
genisoimage -V GAMEKING -J -r -o kds.iso diskdir   # optical
mkfs.vfat -n GAMEKING /dev/sdX1                    # flash
```

### Web apps

Entries in `settings.json`'s `webapps` list, rendered in the Apps column and
opened chromeless (`--kiosk`). The Web Store screen writes this list for you;
editing it by hand is equally valid.

```json
{"title": "GBC Television", "url": "http://brainpad:8889/tv"}
```

## 7. `settings.json` reference

Written next to `gameking.py`, created on first save. Every key is validated
and defaulted on load, so a corrupt or hand-mangled file degrades to defaults
rather than crashing.

| Key | Type | Default | Meaning |
|---|---|---|---|
| `ui_size` | `small`/`normal`/`large`/`xlarge` | `normal` | internal render resolution; smaller = bigger UI |
| `pad_layout` | `xbox`/`nintendo` | `xbox` | which physical index carries the letter A |
| `chipset` | bool | `false` | developer overlay, menus and games |
| `disk_autorun` | bool | `true` | boot single-title disks on insert |
| `update_url` | string | `""` | firmware/store server, e.g. `https://brainpad.tailnet.ts.net` |
| `webapps` | list | three seeded | installed kiosk web apps |

## 8. Extending the UI

### A new item on the bar

`Item(label, desc, kind, payload=None)`. Add the item in `XMB._build()`, then
handle its `kind` in `XMB._activate()`. Existing kinds:

`game` (launch a `Game`) · `app` (browser/web app) · `svc` (jump to a service
screen) · `uisize` · `layout` · `update` · `rescan` · `sleep` · `eject` ·
`confirm` (payload `(question, argv)` or a callable) · `about` · `quit` ·
`noop`.

Rules: play a sound, honour `self.dry`, and if the action outlives the frame
set `self.request` instead of doing it inline. If the item's label reflects
state, rebuild with `self._build()` after changing that state.

### A new service-mode screen

Add `("Label", "key")` to `DevMenu.MAIN`, open it in `DevMenu._open()` by
setting `self.screen`, then add branches in `act()`, `touch()` and `draw()`.
Screens are drawn in the amber-on-black house style — `self.AMBER`, `DIM`,
`WHITE`, and the rotating wireframe cube stays where it is.

Screens reachable from the bar (via a `svc` item) run *solo*: `_leave_screen()`
returns to the XMB rather than the service menu. That's the mechanism behind
Files, Pad Tester, Web Store and the CLI appearing in Apps while still living
in `DevMenu`.

### A new icon

Write `draw_thing_icon(surf, cx, cy, r, color, alpha)` and add a branch to
`draw_icon()`. Icons are drawn with primitives onto an `SRCALPHA` surface —
no image assets, so nothing to lose track of and nothing to scale badly.

## 9. The chipset shim

Games own the display, and on kmsdrm exactly one process holds DRM master, so
the launcher cannot draw over a running title. `gkchipset.py` solves it from
the other side: with `chipset` enabled, `launch_game()` runs titles as
`python3 gkchipset.py <script>`, and the shim monkeypatches
`pygame.display.flip`/`update` to paint the HUD from inside the title's own
render loop before presenting.

The shim's contract, which any change to it must preserve:

- **Never take a title down.** Every overlay operation is wrapped; failures
  disable the panel, not the game.
- **Be invisible to the title.** `sys.argv`, `__file__`, `__name__`,
  `sys.path[0]`, exit codes and tracebacks all look exactly as they would
  under a direct `python3 game.py`. It runs the script via `runpy.run_path`
  with `run_name="__main__"` and fixes `sys.path[0]` to the game's folder.
- **Stay cheap.** Panels re-render four times a second and blit as cached
  surfaces; measured overhead is a fraction of a millisecond per frame.
- **Don't eat input.** F3 toggling uses `key.get_pressed()`, which peeks at
  keyboard state without consuming events from the title's queue.

Partial `display.update(rects)` calls are promoted to full presents while the
overlay is visible, otherwise the HUD would be clipped away.

## 10. Releases and OTA

`FW_BUILD` in `gameking.py` is the version; `FW_CODENAME` is the era name.
Bump the build in the same commit as the change. Codename history:

| Builds | Codename |
|---|---|
| 1.0.0 – 1.1.7 | Publice Relishing |
| 1.1.8 – 1.1.9 | Monking Pillow |
| 1.2.0 – | Anywaysies Watch |

Publishing a release:

```bash
python3 extras/make_release.py ~/gameking /srv/gameking-releases
cd /srv/gameking-releases && python3 -m http.server 8000
tailscale serve http://localhost:8000      # tailnet only, please
```

`make_release.py` reads `FW_BUILD` out of the source, copies every firmware
file, and writes `manifest.json` listing each with its sha256. Name extra
files on the command line to ship them too.

The console downloads and checksums **every** file before swapping **any** of
it, backs up what it replaces to `*.bak`, and `os.execv`s into the new
firmware. Add a file to the firmware and you must add it to `FIRMWARE` in
`make_release.py`, or consoles will update the launcher and never receive it.

`manifest.json` also carries the legacy single-file keys, so consoles older
than 1.2.3 can still read new releases.

**Security posture, stated plainly:** this is unsigned code fetched over the
network and executed. It is fine on a tailnet where the only attacker is you
in a different mood. It is not fine on the public internet — use `tailscale
serve`, not `funnel`. Signing releases is the obvious next step if this ever
leaves the mesh.

## 11. Hard-won lessons

Every one of these cost real debugging time. They are the reason this section
exists.

- **Never `pygame.quit()` while `Font` objects are cached.** It tears down
  SDL_ttf and leaves dangling handles; the next `render()` segfaults. Release
  `display` and `mixer` individually, and clear `_FONT_CACHE` per session.
- **A re-entered session must not re-detect inserted media as new.** A
  disk-launched game returns into a fresh session; if that session treats the
  still-inserted disk as an insertion it autoruns it again, forever. Sessions
  seed their disk list silently and only genuine changes fire the countdown.
- **Absolute-pixel layouts don't survive a different monitor.** The console
  renders at a fixed logical resolution and lets SDL scale it. That's also
  what makes UI size a one-line change.
- **CFF-flavoured OTFs (`OTTO` magic) fail on older SDL_ttf.** Ship a
  TrueType twin, hunt for both, and — the actual lesson — never let an asset
  loader fail silently. `DEV_FONT_STATUS` reports which file loaded or why it
  didn't, in the overlay and in System info.
- **Pad button *indices* move between 8BitDo modes; letters don't.** A always
  confirms; `pad_layout` decides where A physically lives. Don't hardcode
  either side.
- **`str.replace` patching hits substrings you didn't mean.** A `store_rows`
  edit once landed inside the CLI's `clear` builtin. Compile after every
  automated edit.
- **Guard destructive actions behind `dry`.** A self-test that suspends the
  machine is not a self-test.

## 12. Conventions

- Python 3, standard library plus `pygame`; `numpy` optional. No build step,
  no packaging, no dependencies to pin.
- Four-space indent, ~90 column soft limit, `snake_case`, double quotes.
- Failures the user should know about become toasts beginning `EXEPTION!!` —
  the misspelling is deliberate and canon. Failures they can't act on are
  swallowed.
- Comments explain *why*, particularly where the code looks eccentric. The
  eccentric code is usually load-bearing (see §11).
- Errors never crash the console. `try`/`except` around every filesystem,
  network, subprocess and joystick call. The console is allowed to be
  unhelpful; it is not allowed to die.
- New network or media work goes on a thread and reports back through state
  the main loop polls. Never block a frame.

## 13. Troubleshooting

| Symptom | Cause |
|---|---|
| Segfault returning from a game | something called `pygame.quit()` — see §11 |
| Overlay in the wrong font | font not beside the *running* `gameking.py`; check the FONT line in System info |
| A/B inverted | `pad_layout` — System → Pad layout |
| Disk not detected | label isn't `GAMEKING`, or no `GAMEKING.DSK`; check with `lsblk -f` |
| Home button doesn't kill games | user not in the `input` group; confirm the code with `evtest` and set `GUIDE_CODES` |
| Browser won't open headless | `cage` not installed |
| OTA says up to date, but isn't | server `FW_BUILD` isn't higher; `parse_build` compares numerically |
| Sleep/reboot do nothing | missing sudoers entry — see README |

---

KingdomCom® Limited. In the proud tradition of the name.
