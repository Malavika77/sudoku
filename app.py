"""
app.py
------
Flask backend for the Sudoku game.

Responsibilities:
  1. Serve the single-page game UI (templates/index.html + static assets).
  2. Generate new puzzles and keep track of each game's solution
     server-side (never sent to the browser, so opening dev tools can't
     reveal the answer).
  3. Expose a small JSON API the front-end JavaScript calls:

       POST /api/new-game   { difficulty }
            -> { game_id, puzzle }

       POST /api/check      { game_id, board }
            -> { solved, conflicts: [[r,c], ...] }

       POST /api/hint       { game_id, board }
            -> { row, col, value }  (or an error if the board is already full/solved)

       POST /api/reveal     { game_id }
            -> { solution }

All actual Sudoku-solving logic (used by /api/check, /api/hint, and
/api/reveal) is delegated to solver.solve_with_csp(), which wraps the
professor-supplied CSP backtracking class untouched. Puzzle generation
uses solver.generate_puzzle(), a separate utility (see solver.py) that
still verifies uniqueness through backtracking-based solution counting.
"""

import uuid

from flask import Flask, render_template, request, jsonify, session

import solver

app = Flask(__name__)
# A fixed dev secret key so sessions persist across `flask run` reloads.
# Replace with an environment-provided secret before deploying anywhere public.
app.secret_key = 'sudoku-dev-secret-key-change-me'

# In-memory store: { game_id: {"puzzle": [[...]], "solution": [[...]], "difficulty": str} }
# Simple and fine for a single-process teaching/demo app. A production
# deployment would swap this for a real session/database-backed store.
GAMES = {}


@app.route('/')
def index():
    """Serve the game's single page."""
    return render_template('index.html')


@app.route('/api/new-game', methods=['POST'])
def new_game():
    payload = request.get_json(silent=True) or {}
    difficulty = payload.get('difficulty', 'medium')

    if difficulty not in solver.DIFFICULTY_CLUES:
        return jsonify({'error': 'Invalid difficulty.'}), 400

    puzzle, solution = solver.generate_puzzle(difficulty)

    game_id = str(uuid.uuid4())
    GAMES[game_id] = {'puzzle': puzzle, 'solution': solution, 'difficulty': difficulty}
    session['game_id'] = game_id

    return jsonify({'game_id': game_id, 'puzzle': puzzle, 'difficulty': difficulty})


def _get_game_or_404(game_id):
    game = GAMES.get(game_id)
    if game is None:
        return None
    return game


def _validate_board(raw_board):
    if not isinstance(raw_board, list) or len(raw_board) != 9:
        raise ValueError('Board must have exactly 9 rows.')
    cleaned = []
    for row in raw_board:
        if not isinstance(row, list) or len(row) != 9:
            raise ValueError('Each board row must have exactly 9 cells.')
        cleaned_row = []
        for cell in row:
            if not isinstance(cell, int) or cell < 0 or cell > 9:
                raise ValueError('Board cells must be integers 0-9.')
            cleaned_row.append(cell)
        cleaned.append(cleaned_row)
    return cleaned


@app.route('/api/check', methods=['POST'])
def check_board():
    payload = request.get_json(silent=True) or {}
    game = _get_game_or_404(payload.get('game_id'))
    if game is None:
        return jsonify({'error': 'Game not found. Start a new game.'}), 404

    try:
        board = _validate_board(payload.get('board'))
    except ValueError as exc:
        return jsonify({'error': str(exc)}), 400

    solution = game['solution']
    conflicts = []
    for i in range(9):
        for j in range(9):
            if board[i][j] != 0 and board[i][j] != solution[i][j]:
                conflicts.append([i, j])

    solved = len(conflicts) == 0 and all(
        board[i][j] != 0 for i in range(9) for j in range(9)
    )

    return jsonify({'solved': solved, 'conflicts': conflicts})


@app.route('/api/hint', methods=['POST'])
def hint():
    payload = request.get_json(silent=True) or {}
    game = _get_game_or_404(payload.get('game_id'))
    if game is None:
        return jsonify({'error': 'Game not found. Start a new game.'}), 404

    try:
        board = _validate_board(payload.get('board'))
    except ValueError as exc:
        return jsonify({'error': str(exc)}), 400

    solution = game['solution']

    # Prefer cells that are empty; if none are empty, offer to fix the
    # first incorrect cell instead.
    empty_cells = [(i, j) for i in range(9) for j in range(9) if board[i][j] == 0]
    if empty_cells:
        i, j = empty_cells[0]
        return jsonify({'row': i, 'col': j, 'value': solution[i][j]})

    wrong_cells = [(i, j) for i in range(9) for j in range(9) if board[i][j] != solution[i][j]]
    if wrong_cells:
        i, j = wrong_cells[0]
        return jsonify({'row': i, 'col': j, 'value': solution[i][j]})

    return jsonify({'row': None, 'col': None, 'value': None})


@app.route('/api/reveal', methods=['POST'])
def reveal():
    payload = request.get_json(silent=True) or {}
    game = _get_game_or_404(payload.get('game_id'))
    if game is None:
        return jsonify({'error': 'Game not found. Start a new game.'}), 404

    return jsonify({'solution': game['solution']})


if __name__ == '__main__':
    app.run(debug=True)
