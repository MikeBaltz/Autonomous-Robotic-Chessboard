# ADR-007 — 40 × 40 cm Board with a Capture Ring

## Status

Accepted (2026-12-02). Implemented in software as the `ring40` layout alongside the current `classic45` layout; the physical board is not built yet.

---

## Context

The current prototype (`classic45`) uses 45.1 mm squares with capture lanes on the board's edge lines (L1–L8 at x = −0.5, R1–R8 at x = 7.5). Two problems:

- **Lane pieces sit half a square from the a- and h-file pieces**, the same gap a carried piece needs to pass between two occupied squares.
- **8 slots per side is not enough.** Each side can lose up to 15 pieces, plus promoted pawns. In 200 simulated random games per layout, games on `classic45` hit a full lane far sooner than on the ring layout.

A new transparent top sheet (700 × 700 mm, at most 3 mm thick; tempered glass preferred over acrylic because of sag) gives room for a larger playable area.

---

## Decision

The playable area is **400 × 400 mm, split into 10 × 10 squares of 40 mm**: the 8 × 8 board in the middle and a ring of one square all around for captured pieces.

The player sits at the top (Black). Captured pieces go into the ring by colour:

| Group | Who places them | Slots, in fill order |
|---|---|---|
| White pieces (captured by the player, promoted white pawns) | the player, by hand (white is invisible to the sensor) | top row T1–T8 (files a–h), corner TL, left column L8–L1, corner BL |
| Black pieces (captured by the robot) | the robot | bottom row B1–B8, corner BR, right column R1–R8, corner TR |

White pieces go next to the player because the player puts them away by hand.

```
   TL  T1 T2 T3 T4 T5 T6 T7 T8  TR      ← player (Black) sits here
   L8  a8 ................. h8  R8
   ..        8 × 8 board        ..
   L1  a1 ................. h1  R1
   BL  B1 B2 B3 B4 B5 B6 B7 B8  BR      ← robot side (White)
```

---

## Consequences

- **Square pitch 40 mm → 1969 steps per square** (same steps per millimetre as the EXP-006 calibration of 2220 steps per 45.1 mm). The Hall offset of 15 mm becomes 0.375 square.
- **Gantry travel:** the extreme ring-square centres are 360 mm apart, inside the current software travel range (451 mm on the classic board).
- **18 slots per colour**, every ring square used exactly once, and every parked piece a full square away from the board.
- **Piece bases must be about 16–17 mm at most.** Knights and routed pieces pass half a square (20 mm) from occupied squares' centres, so wider bases would touch. Pieces should be low and bottom-heavy so they don't tip while dragged.
- **Software:** both layouts are supported side by side.
  - Bridge: `--layout classic45` (default) or `--layout ring40` (`Layout` in `software/chess_bridge/main.py`). The route search (`shortest_route`) uses the ring as its search area.
  - Firmware: the `movement` sketch builds `classic45` by default and `ring40` with `-DBOARD_RING40` (`pio run -e ring40`, `make flash-ring40`). The firmware prints its layout at start-up. Bridge and firmware layouts must match.
  - Simulator: the board motion simulator has a layout switch.
- **Still to do on hardware:** check gantry travel to the ring squares, holding force through the new sheet plus felt pads, and recalibrate steps per square on the new board.
