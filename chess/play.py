"""Partita a scacchi nel README: i visitatori muovono col Bianco, Acies risponde col Nero.

Uso (dalla GitHub Action): python chess/play.py "<titolo issue>" "<utente>"
Titoli accettati: "chess|move|e2e4"  oppure  "chess|new"
"""
import json
import os
import re
import sys
from pathlib import Path
from urllib.parse import quote

import chess
import chess.engine

REPO = os.environ.get("GITHUB_REPOSITORY", "CesareilGiulio/CesareilGiulio")
ROOT = Path(__file__).resolve().parent.parent
STATE = ROOT / "chess" / "state.json"
README = ROOT / "README.md"
ENGINE = os.environ.get("ACIES_PATH", str(ROOT / "chess" / "engine" / "acies"))
THINK_SECONDS = float(os.environ.get("ACIES_TIME", "1.0"))

PIECES = {
    "K": "♔", "Q": "♕", "R": "♖", "B": "♗", "N": "♘", "P": "♙",
    "k": "♚", "q": "♛", "r": "♜", "b": "♝", "n": "♞", "p": "♟",
}
NAMES = {chess.PAWN: "Pawn", chess.KNIGHT: "Knight", chess.BISHOP: "Bishop",
         chess.ROOK: "Rook", chess.QUEEN: "Queen", chess.KING: "King"}


def load():
    if STATE.exists():
        return json.loads(STATE.read_text(encoding="utf-8"))
    return {"fen": chess.STARTING_FEN, "moves": [], "last": None, "games": 0,
            "acies_wins": 0, "human_wins": 0, "draws": 0, "players": {}}


def save(s):
    STATE.write_text(json.dumps(s, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def issue_link(title):
    return (f"https://github.com/{REPO}/issues/new?title={quote(title)}"
            f"&body={quote('Just press Create, Acies will reply in about a minute.')}")


def board_md(board, last):
    hl = {last[:2], last[2:4]} if last else set()
    rows = ["|   | a | b | c | d | e | f | g | h |", "|---|---|---|---|---|---|---|---|---|"]
    for rank in range(7, -1, -1):
        cells = []
        for file in range(8):
            sq = chess.square(file, rank)
            p = board.piece_at(sq)
            c = PIECES[p.symbol()] if p else ("·" if (file + rank) % 2 else " ")
            if chess.square_name(sq) in hl:
                c = f"**{c}**" if p else "◦"
            cells.append(c)
        rows.append(f"| **{rank + 1}** | " + " | ".join(cells) + " |")
    return "\n".join(rows)


def moves_md(board):
    groups = {}
    for m in board.legal_moves:
        p = board.piece_at(m.from_square)
        u = m.uci()
        groups.setdefault(p.piece_type, []).append(
            f"[{board.san(m)}]({issue_link('chess|move|' + u)})")
    out = []
    for t in sorted(groups):
        out.append(f"**{PIECES[chess.Piece(t, chess.WHITE).symbol()]} {NAMES[t]}**: "
                   + " · ".join(sorted(groups[t])))
    return "\n\n".join(out)


def render(s, note=""):
    board = chess.Board(s["fen"])
    parts = ["You play **White**. **Acies**, my chess engine, plays Black.",
             "Pick a move, press *Create* on the issue that opens, and Acies replies in about a minute."]
    if note:
        parts.append(f"> {note}")
    parts.append(board_md(board, s["last"]))
    if board.is_game_over():
        parts.append(f"**Game over.** [Start a new game]({issue_link('chess|new')})")
    else:
        parts.append("<details><summary><b>Your move</b></summary>\n\n" + moves_md(board) + "\n\n</details>")
    vfile = ROOT / "chess" / "engine" / "VERSION"
    version = vfile.read_text(encoding="utf-8").strip() if vfile.exists() else "?"
    parts.append(f"<sub>Games: {s['games']} · Acies won {s['acies_wins']} · "
                 f"you won {s['human_wins']} · draws {s['draws']}<br>"
                 f"engine: Acies {version}</sub>")
    block = "\n\n".join(parts)
    text = README.read_text(encoding="utf-8")
    new = re.sub(r"<!-- CHESS_START -->.*<!-- CHESS_END -->",
                 "<!-- CHESS_START -->\n" + block + "\n<!-- CHESS_END -->", text, flags=re.S)
    README.write_text(new, encoding="utf-8")


def finish(s, board):
    r = board.result()
    s["games"] += 1
    if r == "1-0":
        s["human_wins"] += 1
        return "Checkmate! You beat Acies. 🏆"
    if r == "0-1":
        s["acies_wins"] += 1
        return "Checkmate, Acies wins."
    s["draws"] += 1
    return "Draw."


def main():
    title = sys.argv[1].strip() if len(sys.argv) > 1 else ""
    user = sys.argv[2] if len(sys.argv) > 2 else "someone"
    s = load()
    reply = Path(os.environ.get("REPLY_FILE", ROOT / "chess" / "reply.txt"))

    if title.lower() == "chess|new":
        board = chess.Board(s["fen"])
        if not board.is_game_over() and s["moves"]:
            reply.write_text("A game is already running: make a move from the README.", encoding="utf-8")
            return 1
        s.update(fen=chess.STARTING_FEN, moves=[], last=None)
        save(s)
        render(s, f"New game started by @{user}.")
        reply.write_text("New game started. Your move!", encoding="utf-8")
        return 0

    m = re.fullmatch(r"chess\|move\|([a-h][1-8][a-h][1-8][qrbn]?)", title, flags=re.I)
    if not m:
        reply.write_text("I don't understand this move. Use the links in the README.", encoding="utf-8")
        return 1
    board = chess.Board(s["fen"])
    move = chess.Move.from_uci(m.group(1).lower())
    if board.is_game_over() or board.turn != chess.WHITE or move not in board.legal_moves:
        reply.write_text("That move isn't legal in the current position (maybe someone moved first). "
                         "Check the README and try again.", encoding="utf-8")
        return 1

    san = board.san(move)
    board.push(move)
    s["moves"].append(move.uci())
    s["players"][user] = s["players"].get(user, 0) + 1
    note = f"@{user} played **{san}**"

    if board.is_game_over():
        note += ". " + finish(s, board)
        last = move.uci()
    else:
        with chess.engine.SimpleEngine.popen_uci(ENGINE) as eng:
            res = eng.play(board, chess.engine.Limit(time=THINK_SECONDS))
        a_san = board.san(res.move)
        board.push(res.move)
        s["moves"].append(res.move.uci())
        last = res.move.uci()
        note += f", Acies answered **{a_san}**."
        if board.is_game_over():
            note += " " + finish(s, board)

    s["fen"], s["last"] = board.fen(), last
    save(s)
    render(s, note)
    reply.write_text(note.replace(f"@{user}", "You") + " Back to the board: "
                     f"https://github.com/{REPO}", encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
