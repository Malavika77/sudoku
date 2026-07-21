/**
 * script.js
 * ---------
 * All client-side game logic for the Sudoku UI: board rendering, cell
 * selection, keyboard + number-pad input, pencil-mark notes, peer/same-
 * value highlighting, timer, mistake tracking, hints, and talking to the
 * Flask API for anything that needs to know the actual solution.
 *
 * The solution itself never lives in this file or in the browser at all
 * -- it stays server-side (see app.py's GAMES store) and is only ever
 * referenced indirectly through /api/check, /api/hint, and /api/reveal.
 * All solving logic behind those endpoints is the professor's CSP
 * backtracking class in solver.py.
 */

(() => {
  'use strict';

  // ------------------------------------------------------------------ //
  // DOM references
  // ------------------------------------------------------------------ //

  const boardEl = document.getElementById('board');
  const resultOverlay = document.getElementById('resultOverlay');

  const statTimerEl = document.getElementById('statTimer');
  const statMistakesEl = document.getElementById('statMistakes');
  const statFilledEl = document.getElementById('statFilled');

  const difficultySegmented = document.getElementById('difficultySegmented');
  const numberPad = document.getElementById('numberPad');

  const notesToggleBtn = document.getElementById('notesToggleBtn');
  const hintBtn = document.getElementById('hintBtn');
  const newGameBtn = document.getElementById('newGameBtn');
  const resetEntriesBtn = document.getElementById('resetEntriesBtn');
  const revealBtn = document.getElementById('revealBtn');

  // ------------------------------------------------------------------ //
  // State
  // ------------------------------------------------------------------ //

  const state = {
    gameId: null,
    difficulty: 'medium',
    puzzle: null,          // original clues, 0 = empty
    board: null,            // current values, including user entries
    givenMask: null,        // 9x9 booleans: true = fixed clue, can't edit
    notes: {},              // "r,c" -> Set of candidate digits
    notesMode: false,
    selected: null,          // { r, c } | null
    conflicts: [],           // [[r, c], ...] from the last /api/check
    mistakes: 0,
    solved: false,
    seconds: 0,
    timerHandle: null,
  };

  // ------------------------------------------------------------------ //
  // Helpers
  // ------------------------------------------------------------------ //

  function cellKey(r, c) {
    return `${r},${c}`;
  }

  function sameBox(r1, c1, r2, c2) {
    return Math.floor(r1 / 3) === Math.floor(r2 / 3) && Math.floor(c1 / 3) === Math.floor(c2 / 3);
  }

  function isPeer(r1, c1, r2, c2) {
    if (r1 === r2 && c1 === c2) return false;
    return r1 === r2 || c1 === c2 || sameBox(r1, c1, r2, c2);
  }

  function formatTime(totalSeconds) {
    const m = Math.floor(totalSeconds / 60).toString().padStart(2, '0');
    const s = (totalSeconds % 60).toString().padStart(2, '0');
    return `${m}:${s}`;
  }

  function bumpStat(el) {
    el.closest('.stat-card').classList.remove('bump');
    void el.closest('.stat-card').offsetWidth; // force reflow to re-trigger
    el.closest('.stat-card').classList.add('bump');
  }

  // ------------------------------------------------------------------ //
  // Timer
  // ------------------------------------------------------------------ //

  function startTimer() {
    stopTimer();
    state.timerHandle = setInterval(() => {
      state.seconds += 1;
      statTimerEl.textContent = formatTime(state.seconds);
    }, 1000);
  }

  function stopTimer() {
    if (state.timerHandle) {
      clearInterval(state.timerHandle);
      state.timerHandle = null;
    }
  }

  // ------------------------------------------------------------------ //
  // Board construction / rendering
  // ------------------------------------------------------------------ //

  function buildBoardCells() {
    boardEl.innerHTML = '';
    for (let r = 0; r < 9; r += 1) {
      for (let c = 0; c < 9; c += 1) {
        const cell = document.createElement('button');
        cell.type = 'button';
        cell.className = 'cell';
        cell.dataset.row = String(r);
        cell.dataset.col = String(c);
        cell.setAttribute('role', 'gridcell');
        cell.setAttribute('aria-label', `Row ${r + 1}, Column ${c + 1}`);
        cell.addEventListener('click', () => selectCell(r, c));
        boardEl.appendChild(cell);
      }
    }
  }

  function renderNotesInto(cellEl, r, c) {
    cellEl.innerHTML = '';
    const notesSet = state.notes[cellKey(r, c)];
    if (!notesSet || notesSet.size === 0) return;

    const grid = document.createElement('div');
    grid.className = 'cell-notes';
    for (let n = 1; n <= 9; n += 1) {
      const span = document.createElement('span');
      span.textContent = notesSet.has(n) ? String(n) : '';
      grid.appendChild(span);
    }
    cellEl.appendChild(grid);
  }

  function renderBoard() {
    const conflictSet = new Set(state.conflicts.map(([r, c]) => cellKey(r, c)));
    const selected = state.selected;
    const selectedValue = selected ? state.board[selected.r][selected.c] : 0;

    const cells = boardEl.querySelectorAll('.cell');
    cells.forEach((cellEl) => {
      const r = Number(cellEl.dataset.row);
      const c = Number(cellEl.dataset.col);
      const value = state.board[r][c];
      const given = state.givenMask[r][c];

      cellEl.classList.remove(
        'cell--given', 'cell--user', 'cell--conflict',
        'cell--peer', 'cell--same-value', 'cell--selected',
      );

      if (value !== 0) {
        cellEl.textContent = String(value);
      } else {
        cellEl.textContent = '';
        renderNotesInto(cellEl, r, c);
      }

      if (given) {
        cellEl.classList.add('cell--given');
      } else if (value !== 0) {
        cellEl.classList.add('cell--user');
      }

      if (conflictSet.has(cellKey(r, c))) {
        cellEl.classList.add('cell--conflict');
      }

      if (selected) {
        if (r === selected.r && c === selected.c) {
          cellEl.classList.add('cell--selected');
        } else if (isPeer(selected.r, selected.c, r, c)) {
          cellEl.classList.add('cell--peer');
        }
        if (selectedValue !== 0 && value === selectedValue && !(r === selected.r && c === selected.c)) {
          cellEl.classList.add('cell--same-value');
        }
      }
    });
  }

  function renderStats() {
    statTimerEl.textContent = formatTime(state.seconds);
    statMistakesEl.textContent = String(state.mistakes);
    statMistakesEl.classList.toggle('is-danger', state.mistakes > 0);

    const filled = state.board.flat().filter((v) => v !== 0).length;
    statFilledEl.textContent = `${filled}/81`;
  }

  function renderResultOverlay() {
    resultOverlay.classList.toggle('is-visible', state.solved);
  }

  function renderAll() {
    renderBoard();
    renderStats();
    renderResultOverlay();
  }

  // ------------------------------------------------------------------ //
  // Selection + input
  // ------------------------------------------------------------------ //

  function selectCell(r, c) {
    state.selected = { r, c };
    renderBoard();
  }

  async function checkBoardWithServer() {
    try {
      const response = await fetch('/api/check', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ game_id: state.gameId, board: state.board }),
      });
      if (!response.ok) return;
      const data = await response.json();
      state.conflicts = data.conflicts || [];
      state.solved = Boolean(data.solved);
      if (state.solved) {
        stopTimer();
      }
    } catch (err) {
      console.error('Check failed:', err);
    }
  }

  async function enterValue(value) {
    if (!state.selected || state.solved) return;
    const { r, c } = state.selected;
    if (state.givenMask[r][c]) return; // can't edit a clue cell

    if (state.notesMode) {
      if (state.board[r][c] !== 0) return; // no notes on filled cells
      const key = cellKey(r, c);
      if (!state.notes[key]) state.notes[key] = new Set();
      if (value === 0) {
        state.notes[key].clear();
      } else if (state.notes[key].has(value)) {
        state.notes[key].delete(value);
      } else {
        state.notes[key].add(value);
      }
      renderBoard();
      return;
    }

    const previousValue = state.board[r][c];
    state.board[r][c] = value;
    if (value !== 0) {
      delete state.notes[cellKey(r, c)];
    }

    renderAll();

    if (value !== 0) {
      await checkBoardWithServer();
      const wasWrong = state.conflicts.some(([cr, cc]) => cr === r && cc === c);
      if (wasWrong && value !== previousValue) {
        state.mistakes += 1;
        bumpStat(statMistakesEl);
      }
      renderAll();
    } else {
      // Erasing a cell can only ever remove a conflict, never create one --
      // re-check so a cleared conflict cell stops showing red immediately.
      await checkBoardWithServer();
      renderAll();
    }
  }

  // ------------------------------------------------------------------ //
  // Game actions: new game / clear / hint / reveal
  // ------------------------------------------------------------------ //

  async function newGame(difficulty) {
    state.difficulty = difficulty;
    stopTimer();

    hintBtn.disabled = true;
    newGameBtn.disabled = true;

    try {
      const response = await fetch('/api/new-game', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ difficulty }),
      });
      const data = await response.json();

      state.gameId = data.game_id;
      state.puzzle = data.puzzle;
      state.board = data.puzzle.map((row) => row.slice());
      state.givenMask = data.puzzle.map((row) => row.map((v) => v !== 0));
      state.notes = {};
      state.selected = null;
      state.conflicts = [];
      state.mistakes = 0;
      state.solved = false;
      state.seconds = 0;

      renderAll();
      startTimer();
    } catch (err) {
      console.error('Failed to start a new game:', err);
    } finally {
      hintBtn.disabled = false;
      newGameBtn.disabled = false;
    }
  }

  function clearEntries() {
    if (!state.puzzle) return;
    state.board = state.puzzle.map((row) => row.slice());
    state.notes = {};
    state.conflicts = [];
    state.solved = false;
    renderAll();
  }

  async function requestHint() {
    if (!state.gameId || state.solved) return;
    try {
      const response = await fetch('/api/hint', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ game_id: state.gameId, board: state.board }),
      });
      const data = await response.json();
      if (data.row === null || data.row === undefined) return;

      state.board[data.row][data.col] = data.value;
      delete state.notes[cellKey(data.row, data.col)];
      state.selected = { r: data.row, c: data.col };

      renderAll();
      await checkBoardWithServer();
      renderAll();

      const cellEl = boardEl.querySelector(
        `.cell[data-row="${data.row}"][data-col="${data.col}"]`,
      );
      if (cellEl) {
        cellEl.classList.remove('cell--hint');
        void cellEl.offsetWidth;
        cellEl.classList.add('cell--hint');
      }
    } catch (err) {
      console.error('Hint failed:', err);
    }
  }

  async function revealSolution() {
    if (!state.gameId) return;
    const confirmed = window.confirm('Reveal the full solution? This will end the current puzzle.');
    if (!confirmed) return;

    try {
      const response = await fetch('/api/reveal', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ game_id: state.gameId }),
      });
      const data = await response.json();

      state.board = data.solution.map((row) => row.slice());
      state.notes = {};
      state.conflicts = [];
      state.solved = false; // a reveal isn't a "win" -- no celebratory stamp
      stopTimer();
      renderAll();
    } catch (err) {
      console.error('Reveal failed:', err);
    }
  }

  // ------------------------------------------------------------------ //
  // Event wiring
  // ------------------------------------------------------------------ //

  numberPad.addEventListener('click', (event) => {
    const btn = event.target.closest('.pad-btn');
    if (!btn) return;
    enterValue(Number(btn.dataset.value));
  });

  document.addEventListener('keydown', (event) => {
    if (!state.selected) return;

    if (event.key >= '1' && event.key <= '9') {
      enterValue(Number(event.key));
      return;
    }
    if (event.key === 'Backspace' || event.key === 'Delete' || event.key === '0') {
      enterValue(0);
      return;
    }

    const { r, c } = state.selected;
    if (event.key === 'ArrowUp') { selectCell(Math.max(0, r - 1), c); event.preventDefault(); }
    if (event.key === 'ArrowDown') { selectCell(Math.min(8, r + 1), c); event.preventDefault(); }
    if (event.key === 'ArrowLeft') { selectCell(r, Math.max(0, c - 1)); event.preventDefault(); }
    if (event.key === 'ArrowRight') { selectCell(r, Math.min(8, c + 1)); event.preventDefault(); }
  });

  difficultySegmented.addEventListener('click', (event) => {
    const btn = event.target.closest('.seg-btn');
    if (!btn) return;
    const difficulty = btn.dataset.difficulty;
    if (difficulty === state.difficulty) return;

    difficultySegmented.querySelectorAll('.seg-btn').forEach((b) => {
      b.classList.toggle('is-active', b === btn);
    });
    newGame(difficulty);
  });

  notesToggleBtn.addEventListener('click', () => {
    state.notesMode = !state.notesMode;
    notesToggleBtn.classList.toggle('is-active', state.notesMode);
    notesToggleBtn.querySelector('.action-btn__icon').nextSibling.textContent = state.notesMode
      ? ' Notes: On'
      : ' Notes: Off';
  });

  hintBtn.addEventListener('click', requestHint);
  newGameBtn.addEventListener('click', () => newGame(state.difficulty));
  resetEntriesBtn.addEventListener('click', clearEntries);
  revealBtn.addEventListener('click', revealSolution);

  // ------------------------------------------------------------------ //
  // Boot
  // ------------------------------------------------------------------ //

  buildBoardCells();
  newGame(state.difficulty);
})();
