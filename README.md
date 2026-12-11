# Cashier Game

A single-file Pygame speed drill. You have 10 minutes to make exact change for 199 customers. One wrong submit ends the run.

## Setup

```bash
python -m venv .venv
source .venv/Scripts/activate   # Windows Git Bash; use .venv/bin/activate on macOS/Linux
pip install -r requirements.txt
git config core.hooksPath .githooks   # enables the pre-push test gate
```

## Run

```bash
python cashier_game.py
```

## How to play

- The amount due shows at the top center. Build that exact amount in the change tray, then submit.
- The drawer holds 10 of each denomination: $20, $10, $5, $1, 25c, 10c, 5c, 1c. Targets range from $0.01 to $364.10, the value of a full drawer.
- Each item you pull leaves the drawer. An empty compartment shows `x0` and can't be used again until the next problem.
- Bills and coins in the tray are grouped by denomination in stacks of 5.
- A correct submit loads the next problem instantly. A wrong submit, or the clock hitting 0:00.0, ends the run.
- The HUD shows problems solved, time left, and live pace (problems per minute).
- The results screen shows total time, problems solved, average time per problem, pace, and total keystrokes/clicks. Press Enter or click Play Again to restart.

## Controls

Click a drawer compartment or press its hotkey. Default keys:

| Action | Key |
| --- | --- |
| $20 / $10 / $5 / $1 | Q / W / E / R |
| 25c / 10c / 5c / 1c | U / I / O / P |
| Undo last item | N |
| Clear tray | B |
| Submit | Space |

Undo, Clear and Submit also have on-screen buttons.

### Keybinds

Click **Options** (top right) and then click a row and press the new key. If that key is already in use, the two actions swap. Esc cancels. The key badges on the drawer and buttons update right away. Custom binds are saved to `keybinds.json` next to the script. The timer keeps running while Options is open during a run.

## Custom art

The game loads its money art from `assets/money/`:

- Bills (landscape orientation): `20_dollar_bill.png`, `10_dollar_bill.png`, `5_dollar_bill.png`, `1_dollar_bill.png`
- Coins (square): `quarter_front.png`, `dime_front.png`, `nickel_front.png`, `penny_front.png`

Replace any of these files to change the art. The filename mapping lives in `MONEY_FILES` in `cashier_game.py`.

Bills are rotated to stand upright in the drawer and lie flat in the tray. Any missing file falls back to the built-in drawing.

## Tests

```bash
python -m pytest -q
```

The tests cover money formatting, target generation (they check that every target is reachable with 10 of each item), tray logic, keybind storage, and a headless game flow. The `.githooks/pre-push` hook runs them before every push.
