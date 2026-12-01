"""Collision checks for every path a carried piece travels.

PhysicalSim replays bridge plans with the movement firmware's real geometry
(sketches/movement/src/main.cpp):

- moveToPosition() drives X first, then Y, so every `g`/`path` waypoint is
  reached by two axis-aligned legs.
- UCI moves are dispatched like executeUCIMove(): knights follow the
  grid-line route, equal-distance diagonals move in a straight line, and
  everything else goes X-then-Y to the destination centre.

While the magnet holds a piece, each leg is checked against every other piece
on the board and in the capture lanes. A leg must stay at least
MIN_CLEARANCE squares from every other piece centre. 0.5 is the clearance of
travelling along a grid line between two occupied squares, which knight moves
already rely on in real games (knight_offset: "grid line navigation provides
enough clearance").
"""

import math
import os
import random
import sys
import tempfile
import unittest

import chess

BRIDGE_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
sys.path.insert(0, BRIDGE_DIR)

import main as bm

MIN_CLEARANCE = 0.5
EPS = 1e-6
SERIAL_INPUT_MAX = 64  # firmware truncates longer command lines


def is_half(v):
    return abs((v - math.floor(v)) - 0.5) < EPS


def is_whole(v):
    return abs(v - round(v)) < EPS
START = (3.5, 3.5)


def point_segment_distance(p, a, b):
    ax, ay = a
    bx, by = b
    px, py = p
    dx, dy = bx - ax, by - ay
    length2 = dx * dx + dy * dy
    if length2 == 0:
        return math.hypot(px - ax, py - ay)
    t = max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / length2))
    return math.hypot(px - (ax + t * dx), py - (ay + t * dy))


class Collision(AssertionError):
    pass


class OffGridLine(AssertionError):
    pass


class PhysicalSim:
    """Firmware geometry + piece positions (board and lanes)."""

    def __init__(self, board):
        self.pos = START
        self.held = None
        self.pieces = {}
        for sq, piece in board.piece_map().items():
            self.pieces[bm.sq_grid(sq)] = piece.symbol()
        self.context = ''

    # --- motion -----------------------------------------------------------

    def _leg(self, target):
        target = (float(target[0]), float(target[1]))
        if self.held is not None and target != self.pos:
            self._check_on_grid_line(self.pos, target)
            for other, symbol in self.pieces.items():
                d = point_segment_distance(other, self.pos, target)
                if d < MIN_CLEARANCE - EPS:
                    raise Collision(
                        f"{self.context}: carrying {self.held} "
                        f"{self.pos}->{target} passes {d:.2f} from {symbol} at {other}")
        self.pos = target

    def _check_on_grid_line(self, a, b):
        """Leg shapes a carried piece may use: straight between two square
        centres (file, rank or exact diagonal, sent as plain UCI), or a
        horizontal/vertical leg on the half-square lattice (square centres and
        grid lines, from shortest_route). Whether the leg is clear of other
        pieces is checked separately. Anything else (e.g. a knight cutting
        across) fails."""
        (ax, ay), (bx, by) = a, b
        if all(is_whole(v) for v in (ax, ay, bx, by)) and (
                ax == bx or ay == by or abs(bx - ax) == abs(by - ay)):
            return
        on_lattice = all(is_whole(2 * v) for v in (ax, ay, bx, by))
        if on_lattice and (ax == bx or ay == by):
            return
        raise OffGridLine(
            f"{self.context}: carrying {self.held} {a}->{b} is not an allowed leg")

    def move_to(self, x, y):
        # moveToPosition(): X first, then Y.
        self._leg((x, self.pos[1]))
        self._leg((x, y))

    def move_diagonal(self, x, y):
        self._leg((x, y))

    def pick(self):
        key = (float(self.pos[0]), float(self.pos[1]))
        if key not in self.pieces:
            raise AssertionError(f"{self.context}: no piece to pick up at {key}")
        self.held = self.pieces.pop(key)

    def drop(self):
        if self.held is None:
            raise AssertionError(f"{self.context}: nothing held at {self.pos}")
        key = (float(self.pos[0]), float(self.pos[1]))
        if key in self.pieces:
            raise Collision(f"{self.context}: dropped {self.held} onto {self.pieces[key]} at {key}")
        self.pieces[key] = self.held
        self.held = None

    # --- firmware commands -------------------------------------------------

    def uci(self, cmd):
        fx, fy = ord(cmd[0]) - ord('a'), int(cmd[1]) - 1
        tx, ty = ord(cmd[2]) - ord('a'), int(cmd[3]) - 1
        dx, dy = abs(tx - fx), abs(ty - fy)
        self.move_to(fx, fy)
        self.pick()
        if (dx, dy) in ((1, 2), (2, 1)):
            if dy > 1.5:
                grid_x = min(fx, tx) + 0.5
                self.move_to(grid_x, fy)
                self.move_to(grid_x, ty)
            else:
                grid_y = min(fy, ty) + 0.5
                self.move_to(fx, grid_y)
                self.move_to(tx, grid_y)
            self.move_to(tx, ty)
        elif dx == dy and dx > 0:
            self.move_diagonal(tx, ty)
        else:
            self.move_to(tx, ty)
        self.drop()

    def execute(self, cmd):
        if len(cmd) > SERIAL_INPUT_MAX:
            raise AssertionError(f"{self.context}: command too long for firmware: {cmd!r}")
        parts = cmd.split()
        head = parts[0]
        if head == 'g':
            self.move_to(float(parts[1]), float(parts[2]))
        elif head == 'path':
            vals = [float(v) for v in parts[1:]]
            for i in range(0, len(vals), 2):
                self.move_to(vals[i], vals[i + 1])
        elif head == 'o':
            self.pick()
        elif head == 'O':
            self.drop()
        else:
            self.uci(head)
        return ['DONE']

    def scan_grid(self, x, y):
        piece = self.pieces.get((float(x), float(y)))
        return 'M' if piece is not None and piece.islower() else 'E'


def run_plan(sim, ledger, plan, board, move):
    for action in plan:
        kind = action[0]
        if kind == 'cmd':
            sim.execute(action[1])
        elif kind == 'ledger':
            ledger.record(**action[1])
        elif kind == 'prompt':
            # The player puts the promoted piece on the destination square.
            sim.pieces[bm.sq_grid(move.to_square)] = chess.Piece(
                move.promotion, chess.WHITE).symbol()
        elif kind == 'scanpos':
            assert sim.scan_grid(action[1], action[2]) == action[3]


def player_capture(sim, ledger, board, move, move_no):
    """Mirror ChessRobotBridge.reconcile_player_capture: the player lifts the
    captured white piece off the board and puts it on the first free L slot."""
    victim_sq = bm.ep_victim_square(move) if board.is_en_passant(move) else move.to_square
    piece = board.piece_at(victim_sq)
    sim.pieces.pop(bm.sq_grid(victim_sq), None)
    slot = ledger.first_free('L')
    if slot:
        sim.pieces[ledger.layout.slot_pos(slot)] = piece.symbol()
    ledger.record(side='L', slot=slot, piece=piece.symbol(),
                  origin=chess.square_name(victim_sq), move_no=move_no, note='captured')


def player_move(sim, board, move):
    """The player's (black) move, done by hand: only update positions."""
    after = board.copy(stack=False)
    after.push(move)
    for sq in chess.SQUARES:
        key = bm.sq_grid(sq)
        piece = after.piece_at(sq)
        if piece is None:
            sim.pieces.pop(key, None)
        else:
            sim.pieces[key] = piece.symbol()


def play_random_game(seed, max_plies=200, layout=bm.CLASSIC45):
    rng = random.Random(seed)
    board = chess.Board()
    sim = PhysicalSim(board)
    with tempfile.TemporaryDirectory() as tmp:
        ledger = bm.CaptureLedger(path=os.path.join(tmp, 'ledger.json'), layout=layout)
        executor = bm.MoveExecutor(ledger)
        move_no = 0
        while not board.is_game_over() and board.ply() < max_plies:
            moves = list(board.legal_moves)
            # Prefer captures so lanes fill up and get exercised.
            captures = [m for m in moves if board.is_capture(m)]
            move = rng.choice(captures if captures and rng.random() < 0.7 else moves)
            if board.turn == chess.WHITE:
                move_no += 1
                sim.context = f"seed {seed}, move {move_no} {move.uci()}, fen {board.fen()}"
                try:
                    plan = executor.plan(board, move, move_no)
                except bm.LaneFullError:
                    break
                run_plan(sim, ledger, plan, board, move)
            else:
                if board.is_capture(move):
                    player_capture(sim, ledger, board, move, move_no)
                player_move(sim, board, move)
            board.push(move)
    return board


class TestCarriedPathClearance(unittest.TestCase):
    def plan_and_check(self, fen, uci, lane_entries=(), layout=bm.CLASSIC45):
        board = chess.Board(fen)
        move = chess.Move.from_uci(uci)
        self.assertIn(move, board.legal_moves)
        sim = PhysicalSim(board)
        sim.context = uci
        with tempfile.TemporaryDirectory() as tmp:
            ledger = bm.CaptureLedger(path=os.path.join(tmp, 'ledger.json'), layout=layout)
            for side, slot, piece in lane_entries:
                ledger.record(side=side, slot=slot, piece=piece, origin='a1',
                              move_no=0, note='captured')
                sim.pieces[ledger.layout.slot_pos(slot)] = piece
            plan = bm.MoveExecutor(ledger).plan(board, move, 1)
            run_plan(sim, ledger, plan, board, move)
        return plan, sim

    def test_capture_low_rank_into_higher_lane_slot(self):
        # Black pawn on e2 goes to R4 while R1-R3 are full: the original route
        # ran up the lane line from y=1.5 straight through R3. The shortest
        # clear route goes up the empty e-file and along rank 4 into R4.
        fen = '4k3/8/8/8/8/8/4p3/3QK3 w - - 0 1'
        lanes = [('R', 'R1', 'p'), ('R', 'R2', 'p'), ('R', 'R3', 'n')]
        plan, sim = self.plan_and_check(fen, 'd1e2', lanes)
        self.assertIn(('cmd', 'path 4 3 7.5 3'), plan)
        self.assertEqual(sim.pieces[(7.5, 3.0)], 'p')
        self.assertEqual(sim.pieces[(4.0, 1.0)], 'Q')

    def test_capture_on_h_file(self):
        # A victim on the h-file must not travel along the lane line itself.
        fen = '4k3/8/8/8/8/7p/6Q1/4K3 w - - 0 1'
        lanes = [('R', 'R1', 'p'), ('R', 'R2', 'p'), ('R', 'R3', 'b'), ('R', 'R4', 'n')]
        plan, sim = self.plan_and_check(fen, 'g2h3', lanes)
        self.assertEqual(sim.pieces[(7.5, 4.0)], 'p')

    def test_promotion_into_partly_full_left_lane(self):
        fen = '3k4/4P3/8/8/8/8/8/4K3 w - - 0 1'
        lanes = [('L', 'L1', 'P'), ('L', 'L2', 'N')]
        plan, sim = self.plan_and_check(fen, 'e7e8q', lanes)
        self.assertEqual(sim.pieces[(-0.5, 2.0)], 'P')

    def test_every_robot_move_type_stays_on_grid_lines(self):
        cases = [
            (chess.STARTING_FEN, 'e2e4'),                                   # pawn push
            (chess.STARTING_FEN, 'g1f3'),                                   # knight
            ('4k3/8/8/8/8/8/8/R3K3 w - - 0 1', 'a1a7'),                     # rook on a file
            ('4k3/8/8/8/8/8/8/4K2R w - - 0 1', 'h1h7'),                     # rook on the h-file
            ('4k3/8/8/8/8/8/8/R3K3 w - - 0 1', 'a1d1'),                     # rook on a rank
            ('4k3/8/8/8/8/8/8/2B1K3 w - - 0 1', 'c1h6'),                    # long diagonal
            ('4k3/8/8/8/8/8/8/4K3 w - - 0 1', 'e1f2'),                      # king diagonal step
            ('r3k2r/8/8/8/8/8/8/R3K2R w KQkq - 0 1', 'e1g1'),               # castling
            ('rnbqkbnr/ppp1pppp/8/3pP3/8/8/PPPP1PPP/RNBQKBNR w KQkq d6 0 3', 'e5d6'),  # en passant
            ('3k4/4P3/8/8/8/8/8/4K3 w - - 0 1', 'e7e8q'),                   # promotion
        ]
        for fen, uci in cases:
            with self.subTest(uci=uci):
                self.plan_and_check(fen, uci)

    def test_clear_moves_go_straight(self):
        for fen, uci in [(chess.STARTING_FEN, 'e2e4'),
                         ('4k3/8/8/8/8/8/8/2B1K3 w - - 0 1', 'c1h6'),
                         ('4k3/8/8/8/8/8/8/R3K3 w - - 0 1', 'a1a7')]:
            with self.subTest(uci=uci):
                plan, _ = self.plan_and_check(fen, uci)
                self.assertEqual(plan, [('cmd', uci)])

    def test_knights_and_blocked_pieces_route_around(self):
        plan, _ = self.plan_and_check(chess.STARTING_FEN, 'g1f3')
        self.assertEqual(plan[2], ('cmd', 'path 5.5 0 5.5 2 5 2'))
        # Castling: the king goes straight, the rook must get past it.
        plan, _ = self.plan_and_check('r3k2r/8/8/8/8/8/8/R3K2R w KQkq - 0 1', 'e1g1')
        self.assertEqual(plan[0], ('cmd', 'e1g1'))
        self.assertEqual(plan[3], ('cmd', 'path 7 0.5 5 0.5 5 0'))

    def test_route_is_shortest_and_splits_long_paths(self):
        # Route search: cost is travel time, so the route is no longer than
        # the Manhattan distance when nothing is in the way.
        route = bm.shortest_route((0.0, 0.0), (7.0, 7.0), set())
        self.assertEqual(len(route), 2)  # one turn
        self.assertEqual(route[-1], (7.0, 7.0))
        # A zig-zag that needs many waypoints is split into several path
        # commands, each within the firmware's limits.
        wps = [(float(i % 2) + 0.5, float(i)) for i in range(12)]
        cmds = bm.path_cmds(wps)
        self.assertGreater(len(cmds), 1)
        for c in cmds:
            self.assertLessEqual(len(c), bm.SERIAL_INPUT_MAX)
            self.assertLessEqual((len(c.split()) - 1) // 2, bm.PATH_MAX_WAYPOINTS)
        self.assertEqual(sum((len(c.split()) - 1) // 2 for c in cmds), len(wps))

    def test_random_games_never_collide(self):
        for seed in range(300):
            play_random_game(seed)


class TestRing40Layout(unittest.TestCase):
    plan_and_check = TestCarriedPathClearance.plan_and_check

    def test_slot_order_and_counts(self):
        names = lambda side: [n for n, _ in bm.RING40.slots[side]]
        self.assertEqual(len(names('L')), 18)
        self.assertEqual(len(names('R')), 18)
        self.assertEqual(names('L')[:2], ['T1', 'T2'])   # white: top row first, next to the player
        self.assertEqual(names('R')[:2], ['B1', 'B2'])   # black: bottom row first
        self.assertEqual(bm.RING40.slot_pos('T1'), (0.0, 8.0))
        self.assertEqual(bm.RING40.slot_pos('B1'), (0.0, -1.0))
        self.assertEqual(bm.RING40.slot_pos('L8'), (-1.0, 7.0))
        self.assertEqual(bm.RING40.slot_pos('R1'), (8.0, 0.0))
        positions = list(bm.RING40.positions.values())
        self.assertEqual(len(set(positions)), 36)  # every ring square exactly once

    def test_robot_capture_goes_to_bottom_row(self):
        fen = 'rnbqkbnr/pppp1ppp/8/4p2Q/8/8/PPPPPPPP/RNBQKBNR w KQkq - 2 3'
        plan, sim = self.plan_and_check(fen, 'h5e5', layout=bm.RING40)
        self.assertIn(('scanpos', 0.0, -1.0, 'M'), plan)
        self.assertEqual(sim.pieces[(0.0, -1.0)], 'p')

    def test_promoted_pawn_goes_to_top_row(self):
        plan, sim = self.plan_and_check('3k4/4P3/8/8/8/8/8/4K3 w - - 0 1', 'e7e8q', layout=bm.RING40)
        self.assertEqual(sim.pieces[(0.0, 8.0)], 'P')

    def test_random_games_never_collide(self):
        for seed in range(300):
            play_random_game(seed, layout=bm.RING40)


if __name__ == '__main__':
    unittest.main()
