# GAME KING — bootleg firmware 1.0
KingdomCom® Limited. In the proud tradition of the name.

Boot ceremony → cross-media-bar → your Python back catalog as GamePaks.

## Needs
Pi OS Bookworm:

    sudo apt install python3-pygame python3-numpy

pygame ≥ 2.0. numpy is optional — without it you lose the boot chime, nothing else.

## Run

    python3 gameking.py              # fullscreen (the 7" panel is 800x480, it'll take it)
    python3 gameking.py --windowed   # dev window
    python3 gameking.py --smoke      # headless self-test, prints SMOKE OK

## The library
Anything in `games/`:

    blockade.py            → listed as "Blockade"
    starfall/main.py       → folder Pak
    starfall/game.json     → {"title": "...", "desc": "..."}   (optional)

System → Rescan library after adding things. Games run as subprocesses with
their own folder as cwd, so relative asset paths work. Nonzero exit codes get
an EXEPTION!! toast on return, as is traditional.

## Controls
- **Pads** (8BitDo Pro 2 / SN30 Pro): d-pad or left stick to move, A select, B back, Start also selects.
  Mappings shift with the 8BitDo mode switch — X-input is the sane one. If A/B
  feel swapped, edit `OK_BUTTONS` / `BACK_BUTTONS` at the top of `gameking.py`.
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

    echo 'pi ALL=(ALL) NOPASSWD: /sbin/shutdown, /sbin/reboot' | sudo tee /etc/sudoers.d/gameking

Swap `pi` for your user. "Quit to desktop" asks first — no accidental
returns to reality.
