"""
solver.py
---------
Sudoku solving engine.

This module keeps the professor-supplied `CSP` class exactly as given
(backtracking search + MRV-style variable selection + consistency
checking) as the single, canonical solving engine for the game. Every
endpoint in app.py that needs to know a puzzle's solution -- checking the
board, giving a hint, or revealing the full solution -- goes through
`solve_with_csp()`, which is nothing more than a thin, faithful wrapper
around this class.

The only code in this file that is NOT part of the professor's original
solver is the puzzle-GENERATION machinery at the bottom (building a fresh
full grid and carving clues out of it to make a new puzzle). Generating
puzzles is a different problem from solving them, so it is kept clearly
separated -- and uniqueness of every generated puzzle is still verified
using the same backtracking approach, so the CSP class remains the one
source of truth for "is this Sudoku solvable, and how".
"""

import random

# --------------------------------------------------------------------------- #
# THE PROFESSOR'S CSP CLASS -- kept verbatim (structure/behavior unchanged)
# --------------------------------------------------------------------------- #

class CSP:
    def __init__(self, variables, domains, constraints):
        self.variables = variables
        self.domains = domains
        self.constraints = constraints
        self.solution = None

    def solve(self):
        assignment = {}
        self.solution = self.backtrack(assignment)
        return self.solution

    def backtrack(self, assignment):
        if len(assignment) == len(self.variables):
            return assignment

        var = self.select_unassigned_variable(assignment)
        for value in self.order_domain_values(var, assignment):
            if self.is_consistent(var, value, assignment):
                assignment[var] = value
                result = self.backtrack(assignment)
                if result is not None:
                    return result
                del assignment[var]
        return None

    def select_unassigned_variable(self, assignment):
        unassigned_vars = [var for var in self.variables if var not in assignment]
        return min(unassigned_vars, key=lambda var: len(self.domains[var]))

    def order_domain_values(self, var, assignment):
        return self.domains[var]

    def is_consistent(self, var, value, assignment):
        for constraint_var in self.constraints[var]:
            if constraint_var in assignment and assignment[constraint_var] == value:
                return False
        return True


# --------------------------------------------------------------------------- #
# Reference appendix: the standalone helper functions from the original
# notebook (Step 3). In the notebook these were defined a second time as
# free functions with `self` as a parameter -- they were never actually
# bound to the CSP class or called independently, so they are kept here
# only for fidelity to the original file. The CSP class's own methods
# above (identical logic) are what the solver actually runs.
# --------------------------------------------------------------------------- #

def _reference_select_unassigned_variable(self, assignment):
    unassigned_vars = [var for var in self.variables if var not in assignment]
    return min(unassigned_vars, key=lambda var: len(self.domains[var]))


def _reference_order_domain_values(self, var, assignment):
    return self.domains[var]


def _reference_is_consistent(self, var, value, assignment):
    for constraint_var in self.constraints[var]:
        if constraint_var in assignment and assignment[constraint_var] == value:
            return False
    return True


# --------------------------------------------------------------------------- #
# Sudoku-specific setup: variables, domains, constraints (Step 4 logic)
# --------------------------------------------------------------------------- #

def build_variables():
    """All 81 (row, col) cell coordinates."""
    return [(i, j) for i in range(9) for j in range(9)]


def build_domains(puzzle, variables):
    """
    A given (clue) cell's domain is just its own fixed value.
    An empty cell (0) starts with the full domain {1..9}.
    """
    return {
        var: {puzzle[var[0]][var[1]]} if puzzle[var[0]][var[1]] != 0 else set(range(1, 10))
        for var in variables
    }


_CONSTRAINTS_CACHE = None


def build_constraints(variables):
    """
    Peer cells for every variable: same row, same column, same 3x3 box.
    This depends only on cell position (not on puzzle values), so it is
    computed once and cached.
    """
    global _CONSTRAINTS_CACHE
    if _CONSTRAINTS_CACHE is not None:
        return _CONSTRAINTS_CACHE

    constraints = {}

    def add_constraint(var):
        constraints[var] = []
        for i in range(9):
            if i != var[0]:
                constraints[var].append((i, var[1]))
            if i != var[1]:
                constraints[var].append((var[0], i))
        sub_i, sub_j = var[0] // 3, var[1] // 3
        for i in range(sub_i * 3, (sub_i + 1) * 3):
            for j in range(sub_j * 3, (sub_j + 1) * 3):
                if (i, j) != var:
                    constraints[var].append((i, j))

    for var in variables:
        add_constraint(var)

    _CONSTRAINTS_CACHE = constraints
    return constraints


def solve_with_csp(puzzle):
    """
    Solve a 9x9 puzzle (0 = empty) using the professor's CSP backtracking
    class. Returns a solved 9x9 grid, or None if the puzzle has no solution.
    """
    variables = build_variables()
    domains = build_domains(puzzle, variables)
    constraints = build_constraints(variables)

    csp = CSP(variables, domains, constraints)
    assignment = csp.solve()

    if assignment is None:
        return None

    solution = [[0 for _ in range(9)] for _ in range(9)]
    for (i, j), val in assignment.items():
        solution[i][j] = val
    return solution


# --------------------------------------------------------------------------- #
# Puzzle generation (not part of the professor's solver -- see module
# docstring). A full valid grid is built directly via a randomized Latin
# square construction, which is instant; clues are then removed one at a
# time, checking after every removal -- via backtracking-based solution
# counting -- that the puzzle still has EXACTLY ONE solution.
# --------------------------------------------------------------------------- #

DIFFICULTY_CLUES = {
    'easy': 42,
    'medium': 34,
    'hard': 28,
    'expert': 24,
}


def generate_full_grid():
    """
    Build a random, fully-solved, valid 9x9 Sudoku grid using a shuffled
    base pattern (band/stack/digit permutation of a Latin square). This is
    a standard, well-known technique for generating complete grids without
    any search -- the result is always valid by construction.
    """
    base = 3
    side = 9

    def pattern(r, c):
        return (base * (r % base) + r // base + c) % side

    def shuffled(seq):
        seq = list(seq)
        random.shuffle(seq)
        return seq

    r_base = range(base)
    rows = [g * base + r for g in shuffled(r_base) for r in shuffled(r_base)]
    cols = [g * base + c for g in shuffled(r_base) for c in shuffled(r_base)]
    nums = shuffled(range(1, base * base + 1))

    return [[nums[pattern(r, c)] for c in cols] for r in rows]


def _count_solutions(puzzle, limit=2):
    """
    Count how many solutions `puzzle` has, stopping early once `limit` is
    reached (during generation we only ever need to know "exactly 1" vs.
    "more than 1", never the actual solutions).

    NOTE: this is purely an internal performance helper for puzzle
    GENERATION, so it uses bitmask row/column/box tracking with a
    most-constrained-cell heuristic instead of the professor's CSP class.
    Carving a unique puzzle out of a full grid can require thousands of
    uniqueness checks, so this needs to be fast; solving a puzzle *for the
    player* (check/hint/reveal-solution) always still goes through
    `solve_with_csp()` above, which is the untouched CSP backtracking
    engine.
    """
    full_mask = 0b1111111110  # bits 1-9 set, bit 0 unused

    row_mask = [0] * 9
    col_mask = [0] * 9
    box_mask = [0] * 9
    empties = []

    for i in range(9):
        for j in range(9):
            v = puzzle[i][j]
            if v == 0:
                empties.append((i, j))
            else:
                bit = 1 << v
                row_mask[i] |= bit
                col_mask[j] |= bit
                box_mask[(i // 3) * 3 + j // 3] |= bit

    count = 0

    def backtrack(remaining):
        nonlocal count
        if count >= limit:
            return
        if not remaining:
            count += 1
            return

        # Most-constrained-cell heuristic: pick the empty cell with the
        # fewest legal candidates left (huge speedup vs. scanning in order).
        best_i = best_j = -1
        best_candidates = 0
        best_size = 10
        best_pos = -1

        for pos, (i, j) in enumerate(remaining):
            used = row_mask[i] | col_mask[j] | box_mask[(i // 3) * 3 + j // 3]
            candidates = full_mask & ~used
            size = bin(candidates).count('1')
            if size < best_size:
                best_size = size
                best_i, best_j = i, j
                best_candidates = candidates
                best_pos = pos
                if size == 0:
                    break  # dead end -- no need to look further

        if best_size == 0:
            return  # this branch cannot be completed

        box = (best_i // 3) * 3 + best_j // 3
        rest = remaining[:best_pos] + remaining[best_pos + 1:]

        candidates = best_candidates
        while candidates:
            bit = candidates & (-candidates)  # lowest set bit
            row_mask[best_i] |= bit
            col_mask[best_j] |= bit
            box_mask[box] |= bit

            backtrack(rest)

            row_mask[best_i] &= ~bit
            col_mask[best_j] &= ~bit
            box_mask[box] &= ~bit

            candidates &= candidates - 1  # clear lowest set bit
            if count >= limit:
                return

    backtrack(empties)
    return count


def generate_puzzle(difficulty='medium'):
    """
    Generate a new Sudoku puzzle with a unique solution.

    Returns (puzzle, solution): two 9x9 grids (0 = empty in `puzzle`).
    """
    target_clues = DIFFICULTY_CLUES.get(difficulty, DIFFICULTY_CLUES['medium'])

    solution = generate_full_grid()
    puzzle = [row[:] for row in solution]

    cells = [(i, j) for i in range(9) for j in range(9)]
    random.shuffle(cells)

    clues_remaining = 81

    for (i, j) in cells:
        if clues_remaining <= target_clues:
            break

        backup = puzzle[i][j]
        puzzle[i][j] = 0

        if _count_solutions(puzzle, limit=2) == 1:
            clues_remaining -= 1
        else:
            # Removing this cell created multiple solutions -- put it back.
            puzzle[i][j] = backup

    return puzzle, solution


# --------------------------------------------------------------------------- #
# Manual test / demo (mirrors the original notebook's driver behavior)
# --------------------------------------------------------------------------- #
if __name__ == "__main__":

    def print_sudoku(grid):
        for i in range(9):
            if i % 3 == 0 and i != 0:
                print("- - - - - - - - - - - ")
            for j in range(9):
                if j % 3 == 0 and j != 0:
                    print(" | ", end="")
                print(grid[i][j], end=" ")
            print()

    demo_puzzle = [[5, 3, 0, 0, 7, 0, 0, 0, 0],
                    [6, 0, 0, 1, 9, 5, 0, 0, 0],
                    [0, 9, 8, 0, 0, 0, 0, 6, 0],
                    [8, 0, 0, 0, 6, 0, 0, 0, 3],
                    [4, 0, 0, 8, 0, 3, 0, 0, 1],
                    [7, 0, 0, 0, 2, 0, 0, 0, 6],
                    [0, 6, 0, 0, 0, 0, 2, 8, 0],
                    [0, 0, 0, 4, 1, 9, 0, 0, 5],
                    [0, 0, 0, 0, 8, 0, 0, 7, 9]]

    print("Initial Sudoku Puzzle:\n")
    print_sudoku(demo_puzzle)

    print("\n******* Solution *******\n")
    print_sudoku(solve_with_csp(demo_puzzle))
