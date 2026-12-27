# Xmas Runner autopilot

Plays the Christmas runner game on a real iPhone through iPhone Mirroring on a Mac. Plain algorithms only: no neural network, no training. On 27 December 2026 it reached the finish line at 17,000 m without a single hit that cost battery (speed +37%, battery 190, start at 3,200 m). Results vary from run to run and with your upgrades.

[中文說明](README.md)

## Install (once)

You need a Mac on which iPhone Mirroring already works. Open Terminal and paste:

```bash
curl -fsSL https://raw.githubusercontent.com/PinHsiu0628/xmas-runner/main/algo/install.sh | bash
```

If Apple's developer tools are missing, a window opens: click **Install** and wait. Everything else is automatic and stays in the `xmas-runner` folder in your home folder.

Then:

1. Open iPhone Mirroring.
2. Double-click `Check.command`.
3. In System Settings > Privacy & Security, turn on **Screen Recording** and **Accessibility** for Terminal.
4. Quit Terminal completely (Cmd+Q) and run `Check.command` again. It should say "ready to play".

## Play

1. Close heavy programs. Stutters cause crashes.
2. Double-click `Play.command`.
3. Press **Start** in the game yourself, then let go of the mouse.

The program measures your speed and mouse delay by itself, so there is nothing to set.

- **Pause it:** move the mouse.
- **Quit:** push the mouse into the top left corner of the screen.
- **At the finish line (17,000 m)** it does not stop by itself: push the mouse into the top left corner.

Each game is recorded in `algo/runs/live`, about 200 MB for a full run. Delete old ones whenever you like.

## Update or remove

Run the install line again to update. To remove it, delete the `xmas-runner` folder.
