# GAME KING — bootleg firmware 1.2.3 · Anywaysies Watch
KingdomCom® Limited. In the proud tradition of the name.

Building titles or hacking on the firmware itself? See [DEVELOPING.md](DEVELOPING.md).

Boot ceremony → cross-media-bar → your Python back catalog as GamePaks.

## Needs
Pi OS Bookworm:

    sudo apt install python3-pygame python3-numpy

pygame ≥ 2.0. numpy is optional — without it you lose the boot chime, nothing else.

## Run

    python3 gameking.py              # fullscreen — renders 800x480, scales to the display
    python3 gameking.py --windowed   # dev window (resizable, content scales)
    python3 gameking.py --dev        # straight to service mode
    python3 gameking.py --smoke      # headless self-test (--smoke-dev for service mode)

## The library
Anything in `games/`:

    blockade.py            → listed as "Blockade"
    starfall/main.py       → folder Pak
    starfall/game.json     → {"title": "...", "desc": "..."}   (optional)

Folder Paks want `main.py`; failing that, an `"entry": "whatever.py"` in
game.json; failing that, a lone `.py` in the folder gets the job by default.

System → Rescan library after adding things. Games run as subprocesses with
their own folder as cwd, so relative asset paths work. Nonzero exit codes get
an EXEPTION!! toast on return, as is traditional.

## Boot audio
`start.mp3` next to the launcher plays over the normal boot; `boot_alt.mp3`
plays when booting into service mode. Missing or undecodable files fall back
to the synthesized ceremony. `./assets/` is also checked.

## Home button
The pad's home/guide button (the heart on the 8BitDo, the glowing orb on an
Xbox pad) kills the running game and drops you back on the bar. This is read
straight from `/dev/input` (evdev `BTN_MODE`), so the user needs read access
to input devices — the `input` group covers it; desktop logins usually have
it already via ACLs. Different pad, different code? `evtest` will tell you;
edit `GUIDE_CODES` at the top of `gameking.py`.

## Service mode
Hold **Start** while the console powers on (or run with `--dev`): amber boot,
`boot_alt.mp3`, and a PS2-flavoured service menu — folder browser (with file
preview), gamepad tester (live buttons/axes/hats with raw indices — useful
when the 8BitDo mode switch has opinions), system info (versions, IP, CPU
temp), library report, settings reset. "Boot console" continues to the bar.

## Apps
A fourth column. Web Browser opens Chromium; web apps from settings.json open
chromeless (`--app`/kiosk), which is the correct amount of browser:

    "webapps": [ {"title": "Television", "url": "http://brainpad:8554"},
                 {"title": "NATTER",     "url": "http://brainpad:8443"} ]

Files and Pad Tester are the service-mode screens, promoted — backing out
returns to the bar, not service mode. Python apps dropped in `./apps/` list
here too (a Clock ships as the demo; same formats as GamePaks). The home
button reaps browsers and apps exactly like games. Booting without a desktop?
`sudo apt install cage` and kiosk apps ride on top of the console.

## Power, revised
The console is an appliance now, so "Quit to desktop" is gone. With Chipset
mode ON, Power grows **Exit to CLI** — a developer door back to the terminal.
(systemd `Restart=on-failure` respects a clean exit; `Restart=always` will
cheerfully undo your escape.)

## Apps
A second column on the bar: **Web Browser** (chromium, control bar and all),
chromeless kiosk **web apps** from settings.json (YouTube / Wikipedia /
Internet Archive seeded by default — swap in your own, NATTER and the
Television transmitter being the obvious residents):

    "webapps": [ {"title": "GBC Television", "url": "http://brainpad:8889/..."} ]

**Files** and **Pad Tester** (the service-mode tools, promoted), plus any
Python applets dropped into `apps/` — same formats as GamePaks, launched the
same way, home button reaps them. A clock ships as proof of concept.
Browsers need a display session; on a desktopless kmsdrm boot install
`cage` and the console runs them kiosk-style on top of itself.

## Disks (KDS)
Insert a USB stick, CD or DVD **labelled `GAMEKING`** and a Disk category
slides onto the front of the bar with the disk's contents and an Eject
item. Single-title disks boot themselves after a 4-second countdown
(A boots now, B cancels, `"disk_autorun": false` in settings.json turns
the countdown off entirely).

Disk layouts, in the order they're tried:

    games/                 → a compilation disk, listed like ./games
    disk.json              → {"title","desc","entry","autorun"}
    autorun.py / main.py   → single title
    (a lone .py at the root)

Can't relabel the media? Drop an empty `GAMEKING.DSK` file at its root
instead. Detection covers whatever the desktop stack automounted, and the
console will also mount an unmounted labelled volume itself via `udisksctl`
(polkit allows this unprivileged for removable media — no sudoers entry).
Optical works the same way: `/dev/disk/by-label/GAMEKING` resolves ISO9660
just as happily as a flash filesystem, and Eject powers the tray down.

Burning one:

    mkdir -p disk/games && cp -r mygame disk/games/
    genisoimage -V GAMEKING -J -r -o kds.iso disk
    # or for a stick: mkfs.vfat -n GAMEKING /dev/sdX1

## Web Store
Apps → Web Store: a shelf of kiosk web apps. A installs one to your Apps
column (press again to remove); it's just an entry in settings.json
"webapps", persisted. Built-in shelf of fifteen, and if an update server
is configured the console also pulls `store.json` from it —

    [ {"title": "GBC Television", "url": "http://brainpad:8889/tv"} ]

— so the laptop that ships firmware can ship apps. Codenames, for the
record: 1.0.0–1.1.7 *Publice Relishing*; 1.1.8–1.1.9 *Monking Pillow*;
1.2.0 begins *Anywaysies Watch*. Chipset mode's toggle now lives only in the service menu (F3
still works for windowed development).

## CLI
With Chipset mode on, Power grows a **CLI** entry (also always in the
service menu): a real terminal inside the firmware — Dotrice, threaded
execution, 30s timeout, `cd`/`clear`/`exit` built in, arrow-key history,
PageUp scrollback, pad scrolls too. The firmware never exits, which matters
now the Pi autostarts it; "Quit to desktop" survives only in the service
menu for windowed development.

## Chipset in games
With Chipset mode on, Paks launch through `gkchipset.py`, which hooks
pygame's flip/update and paints the HUD from inside the game's own render
loop — the launcher can't draw over a child process on kmsdrm, so the
overlay goes in with the game instead. Corners show the Pak name and PID,
the game's real FPS and frame count and resolution, RSS/load/temp, and live
pad state. F3 toggles it mid-game. Panels re-render four times a second and
blit as cached surfaces, so the cost is a fraction of a millisecond per
frame.

Anything that goes wrong in the overlay is swallowed and the Pak carries
on: a game that doesn't use pygame simply runs with no HUD, tracebacks and
exit codes pass through untouched, and `sys.argv`, `__file__`, `__name__`
and `sys.path[0]` all look exactly as they would if the game had been run
directly.

## Firmware updates
System → Firmware update asks your server for `manifest.json`, compares
builds, and either announces Up To Date or offers the install: download,
sha256 check, backup to `gameking.py.bak`, swap, restart into the new
firmware with full ceremony. Point the console at the server:

    settings.json:  { "update_url": "http://brainpad:8434" }

Firmware is more than one file now (`gameking.py` + `gkchipset.py`), so the
manifest lists each with its own sha256 and the console downloads and
checksums the lot before swapping any of it — a release applies whole or not
at all, and files it doesn't have yet simply arrive. Publishing takes the
firmware folder, not one file:

    python3 extras/make_release.py ~/gameking /srv/gameking-releases
    cd /srv/gameking-releases && python3 -m http.server 8000

Name extra files to ship them too (`… /srv/rel Dotrice-Bold-Expanded.ttf`).
The manifest keeps the old single-file keys as well, so a console older than
1.2.3 can still read a new release. Prefer `tailscale serve` over `funnel`:
the console executes what it downloads, so keep the endpoint on the tailnet.

Plain HTTP that executes what it downloads — keep it on the tailnet,
where the only attacker is you in a different mood.

## Developer/Chipset mode
Toggle in System, the service menu, or F3: DEVELOPER/CHIPSET MODE stacks
live diagnostics into every corner in Dotrice Bold Expanded — FPS and raw
frame time, RSS and free memory, load, CPU temp, raw pad state per stick,
UI internals, pointer, and a rolling event log. Equal parts service manual
and a certain forest-dwelling debug build. Drop `Dotrice-Bold-Expanded.otf`
next to `gameking.py` — a TrueType twin (`.ttf`) ships too for Pi SDL_ttf
builds that sulk at CFF-flavoured OTFs, and the loader takes either, any
case, even browser-renamed copies, from the launcher dir, ./assets or the
cwd. The overlay's green block and System info both report which font
actually loaded (or exactly why it fell back). Persists via settings.json.

## UI size
System → UI size cycles Small / Normal / Large / Extra large, saved to
`settings.json`. It changes the internal render resolution and scales up, so
Large is bigger *and* chunkier — working as intended. Games are unaffected;
they get the display to themselves.

## Controls
- **Pads** (8BitDo Pro 2 / SN30 Pro): d-pad or left stick to move, A select, B back, Start also selects.
  The 8BitDo mode switch moves where the letter A lives (index 0 in X-input,
  index 1 in Switch/D-input) — System → Pad layout: Xbox/Nintendo handles it,
  persisted, no file editing. A always confirms. The service-mode gamepad
  tester shows raw indices if a pad is being exotic; `OK_BUTTONS` /
  `BACK_BUTTONS` remain at the top of `gameking.py` for those.
- **Touch**: tap a row to move to it, tap the selected row to launch. Tap the top row to change category.
- **Keyboard**: arrows, Enter, Esc.
- Any input skips the boot ceremony. Twice skips harder.

## The skyline
Tower count and height in the boot sequence are seeded from your library.
More Paks, better skyline. That is the entire economy.

## Boot to console (optional)
No desktop needed — SDL talks straight to KMS:

    sudo cp extras/gameking.service /etc/systemd/system/
    sudo systemctl enable gameking

Edit `User=` and paths to taste. The user needs to be in the `video`, `input`
and `render` groups. If you'd rather stay on the desktop, an entry in
`~/.config/autostart` does the same job with more wallpaper.

## Power menu
Restart / Shut down shell out to sudo. Passwordless:

    echo 'pi ALL=(ALL) NOPASSWD: /sbin/shutdown, /sbin/reboot, /usr/bin/systemctl suspend' | sudo tee /etc/sudoers.d/gameking

Swap `pi` for your user. "Quit to desktop" asks first — no accidental
returns to reality.
