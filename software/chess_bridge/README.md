# Chess Robot Bridge

Python host application that connects the chess engine (Stockfish or the fallback ranker) to the ESP32-S3 movement firmware (`sketches/movement/`).

## Overview

This bridge script:
- Manages chess game state using `python-chess`
- Calculates white moves using Stockfish (or fallback AI)
- Decomposes special moves (castling, en passant, captures, promotions) into firmware primitives
- Detects black moves via smart hall-sensor scanning (no typing needed)
- Tracks all captured pieces in a side-lane ledger

## Requirements

```bash
pip install -r requirements.txt
```

- `chess` - Chess logic library
- `pyserial` - Serial communication with Arduino
- Stockfish (optional) - Strong chess AI

## Usage

### 1. Flash Arduino

```bash
pio run --target upload -d sketches/movement
```

### 2. Run the Bridge

```bash
python software/chess_bridge/main.py
```

Options:

```bash
python software/chess_bridge/main.py /dev/cu.usbmodem1234   # explicit port
python software/chess_bridge/main.py --manual               # type black moves instead of scanning
python software/chess_bridge/main.py --no-verify           # skip post-move verification scans
python software/chess_bridge/main.py --ledger mygame.json  # custom capture ledger file
```

### 3. Play Chess

1. Connect to Arduino
2. Arduino (white) calculates its move, physically executes it, verifies with scans
3. You (black) move your piece by hand
4. The bridge scans the board to detect your move (see Smart Scanning below)
5. Repeat until game over, then the captured-piece ledger is printed

## Move Decomposition

Routing rule for a carried piece:

- **Nothing in the way, along a file, rank or exact diagonal:** the piece
  goes straight. The bridge sends the plain UCI move (`e2e4`) and the
  firmware drives it as one straight line. "Nothing in the way" means no
  piece (on the board or in a lane) is closer than half a square to the line.
  In a legal game this holds for every non-knight move.
- **Anything else (knights, the castling rook passing the king, carries to a
  lane):** the bridge searches for the fastest route (`shortest_route`) on a
  lattice of half-square steps, i.e. square centres and grid lines, over the
  board and its edge lines. Every step keeps at least half a square from
  every other piece; the cost is the firmware's travel time (about 1.11 s per
  half square plus about 0.31 s per leg for ramps and the direction change),
  so routes are short and have few turns. A tiny extra cost keeps pieces off
  the board's outer edge lines unless that is genuinely shorter. The route is
  sent as `g`, `o`, one or more `path` commands (split to stay within the
  firmware's 8 waypoints / 64 characters), `O`. For example `g1f3` from the
  starting position becomes `g 6 0`, `o`, `path 5.5 0 5.5 2 5 2`, `O`.

| Move type | Sequence |
|-----------|----------|
| Normal | Straight (plain UCI) for every legal non-knight move; knights by the fastest clear route |
| Capture | Carry victim to its lane slot by the fastest clear route, then the capturing piece by the rule above |
| En passant | Same, but victim square is the passed pawn's square |
| Castling | King straight; the rook then routes around the king (between ranks 1 and 2) |
| Promotion | Pawn by the rule above, then carried to the left lane; you place the new piece (white pieces can't be scanned) |

Compared with the previous fixed grid-line shapes, the search saves about 9%
of travel time on lane carries and about 7% on knight moves (300 random
games), and it never runs a captured piece through pieces already parked in
a lane.

A clearance checker (`tests/test_clearance.py`) replays every carry with
the firmware's real geometry over thousands of random games and fails if a
carried piece comes within half a square of another piece, or takes a leg
the planner should never produce (such as a knight cutting across).

## Board layouts

The bridge supports two layouts; pick the one that matches the flashed firmware:

| Layout | Firmware build | Squares | Capture slots |
|---|---|---|---|
| `classic45` (default) | `make flash` | 45.1 mm | L1–L8 (white) and R1–R8 (black) on the board edges |
| `ring40` | `make flash-ring40` | 40 mm | a ring of one square around the board: white in the top row and left column, black in the bottom row and right column (18 each), see [ADR-007](../../docs/decisions/ADR-007-ring-board-layout.md) |

Run the ring board with `python3 software/chess_bridge/main.py --layout ring40` (or `make bridge-ring40`).

## Capture Lanes

- **Left lane (L1-L8, x=-0.5): white pieces** - you place pieces you capture here
- **Right lane (R1-R8, x=7.5): black pieces** - the robot places pieces it captures here

The ledger (`capture_ledger.json`, auto-reset per game) records what piece
is in which slot and where it was captured from, enabling post-game
reassembly. Black pieces the robot carries to the right lane are
confirmed by a scan. White pieces you capture are invisible to the sensor,
so the bridge assumes you put each one on the first free left-lane slot.

## Smart Scanning

The hall sensor only senses **black** pieces (single polarity); white
pieces read empty. Every legal move therefore predicts exactly which
squares should hold a black piece afterwards, captures included (the
target square changes from empty to magnet).

Squares are scanned one at a time, always for the highest-ranked
candidate (from `move_ranker.py`) that still fits every reading so far,
until only moves whose changed squares have all been checked remain.
Reading a from-square rules out every move of that piece at once, so a
typical move needs 2-10 scans. A move is accepted only if no other legal
move fits the readings. Promotions (which piece?) prompt you to choose.
Typing the move is always available as a fallback.

## Arduino Commands

| Command | Action |
|---------|--------|
| `e2e4` / `e7e8q` | UCI move (with optional promotion letter) |
| `g 3.5 2.0` | Move to grid coordinates |
| `path 7 0.5 5 0.5 5 0` | Move through waypoints |
| `lane R3` | Move to capture lane slot (L1-L8, R1-R8); manual positioning only, the bridge routes lanes with `g`/`path` |
| `scan e4` | Scan square, replies `SCAN e4 M\|E\|X` |
| `scanpos -0.5 3` | Scan grid coordinates |
| `m a3`, `a-h`, `1-8` | Manual positioning |
| `l` / `r` / `t` / `w` | Surround lanes |
| `o` / `O` | Electromagnet ON / OFF |
| `s` | Toggle sensor mode |
| `p`, `x`, `d`, `h` | Position, reset, diagnostic, help |

Every command replies `DONE` on success or `ERROR: ...` on invalid input.

## Architecture

```
┌─────────────────────┐     Serial      ┌──────────────────┐
│   Python Bridge     │ ◄─────────────► │     ESP32-S3     │
│                     │                │                  │
│ - python-chess      │  g/o/O/path ──► │ - Motor control  │
│ - Stockfish         │  uci           │ - Electromagnet  │
│ - MoveExecutor      │  scan ◄─────── │ - Hall sensor    │
│ - ScanEngine        │                │ - Path geometry  │
│ - CaptureLedger     │                │   (knight/diag)  │
└─────────────────────┘                └──────────────────┘
```

Python decides *what* to move. The ESP32 decides *how* to move.

## Tests

```bash
python3 -m pytest software/chess_bridge/tests   # 35 tests
# or: python3 -m unittest discover -s software/chess_bridge/tests
```

Tests run against a mocked Arduino (no hardware needed) and cover move
plans (captures, en passant, castling, promotions), scan detection
(probe, diff, refutation), the capture ledger, and lane scanning.
