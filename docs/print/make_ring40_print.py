#!/usr/bin/env python3
"""Printable 1:1 template of the ring40 board layout (ADR-007).

Writes two PDFs next to this script:
  ring40-layout-700mm.pdf       one 700 x 700 mm page (print shop / plotter)
  ring40-layout-A4-tiles.pdf    the same at 1:1 on A4 pages to tape together,
                                with an overview page first

Coordinates are millimetres on the 700 x 700 mm sheet, origin bottom-left,
robot (White) at the bottom, player (Black) at the top. The 400 x 400 mm
playable area is centred: 10 x 10 squares of 40 mm, the 8 x 8 board in the
middle and the capture ring around it. Slot names and colours match the
`ring40` Layout in software/chess_bridge/main.py.
"""

import math
import os
from datetime import date

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.backends.backend_pdf import PdfPages
from matplotlib.patches import Rectangle, Circle, FancyArrow

SHEET = 700.0
SQ = 40.0
PLAY = 10 * SQ                      # 400 mm
P0 = (SHEET - PLAY) / 2             # 150 mm: playable area starts here
MM = 1 / 25.4                       # inches per mm
HERE = os.path.dirname(os.path.abspath(__file__))

DARK = '#cfcfcf'      # dark board squares (light grey to save ink)
BLACK_GROUP = '#ececec'
INK = '#111111'
THIN, MID, THICK = 0.4, 0.9, 1.8   # line widths in points


def centre(col, row):
    """Centre of a square in sheet mm; col/row in board units, a1 = (0, 0),
    ring squares at -1 and 8."""
    return P0 + (col + 1) * SQ + SQ / 2, P0 + (row + 1) * SQ + SQ / 2


def ring_slots():
    white = [(f'T{i}', (i - 1, 8)) for i in range(1, 9)] + [('TL', (-1, 8))] \
        + [(f'L{i}', (-1, i - 1)) for i in range(8, 0, -1)] + [('BL', (-1, -1))]
    black = [(f'B{i}', (i - 1, -1)) for i in range(1, 9)] + [('BR', (8, -1))] \
        + [(f'R{i}', (8, i - 1)) for i in range(1, 9)] + [('TR', (8, 8))]
    return white, black


def draw(ax):
    # Sheet outline, corner marks and edge mid-point ticks
    ax.add_patch(Rectangle((0, 0), SHEET, SHEET, fill=False, lw=THIN, ec='#888888', ls=(0, (4, 4))))
    for x, y, dx, dy in ((0, 0, 1, 1), (SHEET, 0, -1, 1), (0, SHEET, 1, -1), (SHEET, SHEET, -1, -1)):
        ax.plot([x, x + 25 * dx], [y + 3 * dy, y + 3 * dy], color=INK, lw=MID)
        ax.plot([x + 3 * dx, x + 3 * dx], [y, y + 25 * dy], color=INK, lw=MID)
    for m in (SHEET / 2,):
        for x0, y0, x1, y1 in ((m, 0, m, 12), (m, SHEET, m, SHEET - 12), (0, m, 12, m), (SHEET, m, SHEET - 12, m)):
            ax.plot([x0, x1], [y0, y1], color=INK, lw=MID)

    # Capture ring
    white, black = ring_slots()
    for group, fill in ((white, 'white'), (black, BLACK_GROUP)):
        for name, (c, r) in group:
            cx, cy = centre(c, r)
            ax.add_patch(Rectangle((cx - SQ / 2, cy - SQ / 2), SQ, SQ, fc=fill, ec=INK, lw=THIN))
            ax.text(cx - SQ / 2 + 2, cy + SQ / 2 - 2, name, fontsize=7, va='top', ha='left', color=INK)

    # 8 x 8 board
    for c in range(8):
        for r in range(8):
            cx, cy = centre(c, r)
            ax.add_patch(Rectangle((cx - SQ / 2, cy - SQ / 2), SQ, SQ,
                                   fc=DARK if (c + r) % 2 == 0 else 'white', ec=INK, lw=THIN))
    ax.add_patch(Rectangle((P0 + SQ, P0 + SQ), 8 * SQ, 8 * SQ, fill=False, ec=INK, lw=THICK))
    ax.add_patch(Rectangle((P0, P0), PLAY, PLAY, fill=False, ec=INK, lw=THICK))

    # Square-centre crosses (carriage / magnet targets)
    for c in range(-1, 9):
        for r in range(-1, 9):
            cx, cy = centre(c, r)
            ax.plot([cx - 2.5, cx + 2.5], [cy, cy], color=INK, lw=THIN)
            ax.plot([cx, cx], [cy - 2.5, cy + 2.5], color=INK, lw=THIN)

    # File and rank labels (outside the playable area, both sides)
    for i in range(8):
        x, _ = centre(i, 0)
        _, y = centre(0, i)
        f = 'abcdefgh'[i]
        ax.text(x, P0 - 8, f, ha='center', va='top', fontsize=11, color=INK)
        ax.text(x, P0 + PLAY + 8, f, ha='center', va='bottom', fontsize=11, color=INK)
        ax.text(P0 - 8, y, str(i + 1), ha='right', va='center', fontsize=11, color=INK)
        ax.text(P0 + PLAY + 8, y, str(i + 1), ha='left', va='center', fontsize=11, color=INK)

    # Carriage start position (power-on): board centre, where d4/e4/d5/e5 meet
    sx, sy = centre(3.5, 3.5)
    ax.add_patch(Circle((sx, sy), 6, fill=False, ec=INK, lw=MID))
    ax.plot([sx - 9, sx + 9], [sy, sy], color=INK, lw=MID)
    ax.plot([sx, sx], [sy - 9, sy + 9], color=INK, lw=MID)

    # Sides and groups
    ax.text(SHEET / 2, P0 + PLAY + 40, 'PLAYER (BLACK) SITS ON THIS SIDE', ha='center', va='bottom', fontsize=16, weight='bold', color=INK)
    ax.text(SHEET / 2, P0 + PLAY + 24, 'Top row + left column (white squares): white pieces, put away by the player',
            ha='center', va='bottom', fontsize=9, color=INK)
    ax.text(SHEET / 2, P0 - 40, 'ROBOT (WHITE) SIDE', ha='center', va='top', fontsize=16, weight='bold', color=INK)
    ax.text(SHEET / 2, P0 - 24, 'Bottom row + right column (grey squares): black pieces, put away by the robot',
            ha='center', va='top', fontsize=9, color=INK)
    ax.text(sx + 12, sy - 12, 'carriage start\n(power-on)', fontsize=7, va='top', color=INK)

    # Gantry axes from a1's centre direction
    ox, oy = 40, 40
    ax.add_patch(FancyArrow(ox, oy, 60, 0, width=0.8, head_width=5, head_length=7, color=INK))
    ax.add_patch(FancyArrow(ox, oy, 0, 60, width=0.8, head_width=5, head_length=7, color=INK))
    ax.text(ox + 70, oy, '+X  (files a → h)', va='center', fontsize=9, color=INK)
    ax.text(ox, oy + 70, '+Y  (ranks 1 → 8)', ha='center', fontsize=9, color=INK)

    # Scale bars: must measure exactly 100 mm
    bx, by = 450, 40
    ax.plot([bx, bx + 100], [by, by], color=INK, lw=MID)
    for t in range(0, 101, 10):
        h = 5 if t % 50 == 0 else 3
        ax.plot([bx + t, bx + t], [by, by + h], color=INK, lw=THIN)
    ax.text(bx + 50, by - 4, 'must measure 100 mm', ha='center', va='top', fontsize=8, color=INK)
    vx, vy = 660, 450
    ax.plot([vx, vx], [vy, vy + 100], color=INK, lw=MID)
    for t in range(0, 101, 10):
        h = 5 if t % 50 == 0 else 3
        ax.plot([vx, vx - h], [vy + t, vy + t], color=INK, lw=THIN)
    ax.text(vx + 4, vy + 50, '100 mm', rotation=90, va='center', fontsize=8, color=INK)

    # Title block
    ax.text(SHEET - 20, 22,
            f'Autonomous Robotic Chessboard · ring40 layout (ADR-007) · {date.today().isoformat()}\n'
            'Sheet 700 × 700 mm · playable area 400 × 400 mm · 10 × 10 squares of 40 mm · '
            'crosses = square centres · print at 100 % (actual size)',
            ha='right', va='bottom', fontsize=7, color='#444444')


def setup_axes(ax, x0, y0, w, h):
    ax.set_xlim(x0, x0 + w)
    ax.set_ylim(y0, y0 + h)
    ax.set_aspect('equal')
    ax.axis('off')


def full_size(path):
    fig = plt.figure(figsize=(SHEET * MM, SHEET * MM))
    ax = fig.add_axes([0, 0, 1, 1])
    setup_axes(ax, 0, 0, SHEET, SHEET)
    draw(ax)
    fig.savefig(path)
    plt.close(fig)


def tiles(path, page_w=210.0, page_h=297.0, margin=10.0, overlap=10.0):
    win_w, win_h = page_w - 2 * margin, page_h - 2 * margin
    step_x, step_y = win_w - overlap, win_h - overlap
    cols = math.ceil((SHEET - overlap) / step_x)
    rows = math.ceil((SHEET - overlap) / step_y)
    with PdfPages(path) as pdf:
        # Overview page (not to scale)
        fig = plt.figure(figsize=(page_w * MM, page_h * MM))
        ax = fig.add_axes([0.1, 0.25, 0.8, 0.8 * page_w / page_h])
        setup_axes(ax, -5, -5, SHEET + 10, SHEET + 10)
        draw(ax)
        n = 1
        for r in range(rows):
            for c in range(cols):
                x0, y0 = c * step_x, r * step_y
                ax.add_patch(Rectangle((x0, y0), win_w, win_h, fill=False, ec='#d62839', lw=0.8))
                ax.text(x0 + win_w / 2, y0 + win_h / 2, str(n), color='#d62839', fontsize=14, weight='bold',
                        ha='center', va='center')
                n += 1
        fig.text(0.5, 0.94, 'Ring40 board template: A4 tiles', ha='center', fontsize=16, weight='bold')
        fig.text(0.5, 0.20,
                 f'{rows * cols} pages, numbered as shown (page 1 = bottom-left, robot side).\n'
                 'Print at 100 % / "actual size" (no "fit to page"). Check the 100 mm scale bar.\n'
                 f'Neighbouring pages overlap by {overlap:.0f} mm: trim one edge along the dashed line,\n'
                 'lay it over its neighbour so the lines match, and tape.',
                 ha='center', va='top', fontsize=9)
        pdf.savefig(fig)
        plt.close(fig)

        n = 1
        for r in range(rows):
            for c in range(cols):
                x0, y0 = c * step_x, r * step_y
                fig = plt.figure(figsize=(page_w * MM, page_h * MM))
                ax = fig.add_axes([margin / page_w, margin / page_h, win_w / page_w, win_h / page_h])
                setup_axes(ax, x0, y0, win_w, win_h)
                draw(ax)
                # Trim lines where this page is covered by its right/upper neighbour
                if c < cols - 1:
                    ax.plot([x0 + win_w - overlap] * 2, [y0, y0 + win_h], color='#d62839', lw=0.6, ls=(0, (3, 3)))
                if r < rows - 1:
                    ax.plot([x0, x0 + win_w], [y0 + win_h - overlap] * 2, color='#d62839', lw=0.6, ls=(0, (3, 3)))
                fig.text(0.5, 1 - 4 / page_h,
                         f'Page {n} of {rows * cols} · row {r + 1} (from bottom), column {c + 1} (from left) · '
                         f'sheet x {x0:.0f}–{x0 + win_w:.0f} mm, y {y0:.0f}–{y0 + win_h:.0f} mm · print at 100 %',
                         ha='center', va='top', fontsize=6, color='#444444')
                pdf.savefig(fig)
                plt.close(fig)
                n += 1


if __name__ == '__main__':
    full = os.path.join(HERE, 'ring40-layout-700mm.pdf')
    tiled = os.path.join(HERE, 'ring40-layout-A4-tiles.pdf')
    full_size(full)
    tiles(tiled)
    print('wrote', full)
    print('wrote', tiled)
