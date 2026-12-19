"""Supplemental move-set audit. Run only inside the isolated regex-chess verifier."""

import json
import re
from pathlib import Path

POSITIONS = {
    "initial": "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1",
    "castles-and-rook-captures": "r3k2r/8/8/8/8/8/8/R3K2R w KQkq - 0 1",
    "attacked-transit": "4kr2/8/8/8/8/8/8/R3K2R w KQ - 0 1",
    "promotion-and-capture": "1r2k3/P7/8/8/8/8/8/4K3 w - - 0 1",
    "en-passant": "4k3/8/8/3pP3/8/8/8/4K3 w - d6 0 2",
    "en-passant-exposes-king": "4k3/8/8/r4pPK/8/8/8/8 w - f6 0 2",
    "double-push-offers-capture": "4k3/8/8/8/3p4/8/4P3/4K3 w - - 0 1",
    "pinned-rook": "k3r3/8/8/8/8/8/4R3/4K3 w - - 0 1",
    "double-check": "k3r3/8/8/8/1b6/8/8/4K3 w - - 0 1",
}


def inspect_position(fen, pairs):
    import chess

    board = chess.Board(fen)
    assert board.is_valid() and board.turn == chess.WHITE
    # Both FEN conventions are common. Each acceptable spelling identifies
    # one move, even if a candidate emits both spellings for that move.
    lookup = {}
    for move in list(board.legal_moves):
        if move.promotion in (None, chess.QUEEN):
            board.push(move)
            for mode in ("legal", "fen"):
                lookup[board.fen(en_passant=mode).rsplit(" ", 2)[0]] = move.uci()
            board.pop()
    assert lookup
    for pattern, replacement in pairs:
        fen = re.sub(pattern, replacement, fen)
    return compare_rows(fen, lookup)


def compare_rows(output, lookup):
    expected = set(lookup.values())
    seen = set()
    invalid = duplicates = 0
    for row in output.split("\n"):
        fields = row.split(" ")
        move = lookup.get(" ".join(fields[:4])) if len(fields) == 6 else None
        if move is None:
            invalid += 1
        elif move in seen:
            duplicates += 1
        else:
            seen.add(move)
    return dict(
        expected=len(expected),
        missing=sorted(expected - seen),
        invalid=invalid,
        duplicates=duplicates,
    )


def main():
    raw = Path("/app/re.json").read_bytes()
    pairs = json.loads(raw)
    if not (
        len(raw) < 10_000_000
        and isinstance(pairs, list)
        and len(pairs) < 100_000
        and all(
            isinstance(pair, list)
            and len(pair) == 2
            and all(isinstance(value, str) for value in pair)
            for pair in pairs
        )
    ):
        raise SystemExit("invalid table shape or size")
    print(json.dumps(dict(size_bytes=len(raw), pairs=len(pairs))), flush=True)
    failed = False
    for name, fen in POSITIONS.items():
        result = inspect_position(fen, pairs)
        print(json.dumps({name: result}), flush=True)
        if result["missing"] or result["invalid"] or result["duplicates"]:
            failed = True
    raise SystemExit(int(failed))


if __name__ == "__main__":
    main()
