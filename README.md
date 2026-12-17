# Act Reward Tracker POE2

A small always-on-top overlay for **Path of Exile 2 (1.0)** that tracks the campaign's permanent rewards (passive points, Spirit, resistances, life/mana, charm slot, Ascendancy trials) across Acts 1–6, and tells you where to go next.

It only **reads the game's log file** (`logs\Client.txt`). It never touches game memory or files the game uses, and it sends nothing over the network.

## Download

Get `Act.Reward.Tracker.POE2.exe` from the [Releases](../../releases) page and run it. No install needed.

Windows may show a SmartScreen warning because the exe is not code-signed: click **More info → Run anyway**.

Play in **Windowed Fullscreen** so the overlay can sit on top of the game.

## What it shows

- **Yellow line (top):** what to do in the zone you're in, if it has a reward you haven't got yet.
- **Purple bar:** your current zone. Drag it to move the overlay; **x** closes it.
- **Blue line:** the next zone with a reward left to get.
- **List:** rewards in your current zone (light blue) and ones you passed without getting (orange, "missed:").
- **Upcoming** (red bar) and **Done** (green bar): click to expand.

## How it ticks rewards

PoE2 1.0's log only records passive-point rewards directly, so the tracker uses:

- the "You have received 2 Passive Skill Points" line + the zone you're in,
- boss/NPC lines (Beira, King in the Mists, Blackjaw, Ignagduk, Hinekora, Elwynian),
- Ascendancy nodes you allocate after each trial, and the Clan Relics quest flag,
- for rewards with no log line at all (Candlemass, Spires shrine, Venom Crypts, Prison chapel, Great White One, Cisterns): **leaving their zone**. Leaving early also ticks them.

Entering **The Riverbank** (the first zone of every new character) starts a fresh list.

The log file is found automatically in common Steam / standalone install folders; if not, you're asked to pick it once. Progress is saved in `%APPDATA%\ActRewardTrackerPOE2`.

## Run from source

Python 3.10+ (standard library only):

```
python poe2_overlay.py                  # run
python poe2_overlay.py --selftest       # checks
```

Build the exe: `pip install pyinstaller` then
`pyinstaller --onefile --noconsole --icon icon.ico --name "Act Reward Tracker POE2" poe2_overlay.py`

Reward list and locations are from community 1.0 campaign guides and may contain mistakes.
