// ── State ────────────────────────────────────────
const params   = new URLSearchParams(window.location.search);
const roomId   = params.get('room_id');
const myUid    = params.get('uid');
const myName   = params.get('name');
const myElo    = parseInt(params.get('elo') || '1200');

let ws         = null;
let mySymbol   = null;   // 'X' or 'O'
let myTurn     = false;
let gameOver   = false;
let moveCount  = 0;
let boardState = Array(9).fill('');

const positions = [
  'top-left',    'top-center',    'top-right',
  'mid-left',    'center',        'mid-right',
  'bottom-left', 'bottom-center', 'bottom-right'
];

// ── DOM refs ─────────────────────────────────────
const cells      = document.querySelectorAll('.cell');
const statusText = document.getElementById('status-text');
const moveLog    = document.getElementById('move-log');
const overlay    = document.getElementById('overlay');
const ovTitle    = document.getElementById('overlay-title');
const ovSub      = document.getElementById('overlay-sub');
const ovElo      = document.getElementById('overlay-elo');
const stripX     = document.getElementById('strip-x');
const stripO     = document.getElementById('strip-o');
const timerX     = document.getElementById('timer-x');
const timerO     = document.getElementById('timer-o');
const roomLabel  = document.getElementById('room-label');

// ── Init ─────────────────────────────────────────
function init() {
  // populate my info
  document.getElementById('name-x').textContent  = myName || 'You';
  document.getElementById('elo-x').textContent   = myElo;
  document.getElementById('av-x').textContent    = initials(myName);
  document.getElementById('room-label').textContent = `Room #${roomId || '????'} · frontier tic-tac-toe`;

  // calculate elo previews (rough estimate vs unknown opponent)
  const K = 32;
  const E = 1 / (1 + Math.pow(10, (1200 - myElo) / 400));
  document.getElementById('elo-win').textContent  = `+${Math.round(K * (1 - E))}`;
  document.getElementById('elo-loss').textContent = `−${Math.round(K * E)}`;
  document.getElementById('elo-draw').textContent = `+${Math.round(K * (0.5 - E))}`;

  // cell click handlers
  cells.forEach(cell => {
    cell.addEventListener('click', () => onCellClick(parseInt(cell.dataset.i)));
  });

  // button handlers
  document.getElementById('btn-resign').addEventListener('click', () => {
    if (!gameOver && ws) ws.send(JSON.stringify({ type: 'forfeit' }));
  });
  document.getElementById('btn-draw').addEventListener('click', () => {
    setStatus('DRAW OFFER SENT — WAITING FOR RESPONSE');
  });

  // connect websocket
  connectWS();
}

function initials(name) {
  if (!name) return '?';
  return name.trim().split(' ').map(w => w[0]).join('').toUpperCase().slice(0, 2);
}

// ── WebSocket ─────────────────────────────────────
function connectWS() {
  setStatus('CONNECTING TO SERVER...');
  const wsUrl = `ws://localhost:8000/ws/game/${roomId}?uid=${myUid}`;
  ws = new WebSocket(wsUrl);

  ws.onopen = () => {
    setStatus('CONNECTED — WAITING FOR OPPONENT...');
  };

  ws.onmessage = (event) => {
    const msg = JSON.parse(event.data);
    handleMessage(msg);
  };

  ws.onclose = () => {
    if (!gameOver) setStatus('CONNECTION LOST — RECONNECTING...');
  };

  ws.onerror = () => {
    setStatus('CONNECTION ERROR');
  };
}

// ── Message handler ───────────────────────────────
function handleMessage(msg) {
  switch (msg.type) {

    case 'game_start':
      mySymbol = msg.you_are;         // 'X' or 'O'
      myTurn   = (mySymbol === 'X');  // X always goes first

      // populate opponent info
      const opp = msg.opponent;
      document.getElementById('name-o').textContent = opp.name;
      document.getElementById('elo-o').textContent  = opp.elo;
      document.getElementById('av-o').textContent   = initials(opp.name);

      // update elo previews with real opponent elo
      updateEloPreviews(myElo, opp.elo);

      // update bottom strip symbol
      document.querySelector('#strip-x .ps-symbol').textContent = mySymbol;
      document.querySelector('#strip-x .ps-symbol').className   = `ps-symbol sym-${mySymbol.toLowerCase()}`;
      const oppSym = mySymbol === 'X' ? 'O' : 'X';
      document.querySelector('#strip-o .ps-symbol').textContent = oppSym;
      document.querySelector('#strip-o .ps-symbol').className   = `ps-symbol sym-${oppSym.toLowerCase()}`;

      setActive(myTurn);
      addLog(null, null, 'The duel begins. X draws first.');
      break;

    case 'board_update':
      renderBoard(msg.board);
      boardState = msg.board;
      myTurn = (msg.next_turn === myUid);
      setActive(myTurn);
      if (msg.last_move) {
        addLog(msg.last_move.name, positions[msg.last_move.cell]);
      }
      break;

    case 'invalid_move':
      flashStatus('INVALID MOVE — ' + (msg.reason || 'TRY AGAIN').toUpperCase());
      break;

    case 'game_over':
      gameOver = true;
      if (msg.board) renderBoard(msg.board);
      showGameOver(msg);
      break;

    case 'opponent_disconnected':
      gameOver = true;
      showOverlay('YOU WIN', 'Opponent rode away — forfeit victory', '+' + Math.round(32 * (1 - 1/(1+Math.pow(10,(1200-myElo)/400)))));
      break;
  }
}

// ── Cell click ────────────────────────────────────
function onCellClick(i) {
  if (!myTurn || gameOver || boardState[i] !== '') return;
  if (!ws || ws.readyState !== WebSocket.OPEN) return;
  ws.send(JSON.stringify({ type: 'make_move', cell: i }));
}

// ── Render board ──────────────────────────────────
function renderBoard(board) {
  cells.forEach((cell, i) => {
    const val = board[i];
    cell.textContent = val || '';
    cell.className   = cell.className.replace(/\s*(x|o|win-cell|disabled)\b/g, '');
    if (val === 'X') cell.classList.add('x');
    if (val === 'O') cell.classList.add('o');
  });
}

// ── UI helpers ────────────────────────────────────
function setActive(isMyTurn) {
  if (isMyTurn) {
    stripX.className = 'player-strip active';
    stripO.className = 'player-strip';
    timerX.className = 'ps-timer active';
    timerO.className = 'ps-timer';
    setStatus('YOUR MOVE — DRAW YOUR PIECE');
  } else {
    stripO.className = 'player-strip active';
    stripX.className = 'player-strip';
    timerO.className = 'ps-timer active';
    timerX.className = 'ps-timer';
    setStatus('OPPONENT IS THINKING...');
  }
}

function setStatus(msg) {
  statusText.textContent = msg;
}

function flashStatus(msg) {
  const old = statusText.textContent;
  statusText.textContent = msg;
  setTimeout(() => { statusText.textContent = old; }, 1800);
}

function addLog(player, position, customMsg) {
  // clear placeholder
  const empty = moveLog.querySelector('.log-empty');
  if (empty) empty.remove();

  // remove latest class from previous
  const prev = moveLog.querySelector('.latest');
  if (prev) prev.classList.remove('latest');

  moveCount++;
  const entry = document.createElement('div');
  entry.className = 'log-entry latest';

  if (customMsg) {
    entry.innerHTML = `<span class="log-num">—</span><span class="log-text" style="color:#555;font-style:italic">${customMsg}</span>`;
  } else {
    entry.innerHTML = `
      <span class="log-num">${moveCount}</span>
      <span class="log-text">
        <span class="player">${player}</span>
        <span class="pos"> → ${position}</span>
      </span>`;
  }

  moveLog.appendChild(entry);
  moveLog.scrollTop = moveLog.scrollHeight;
}

function updateEloPreviews(myR, oppR) {
  const K = 32;
  const E = 1 / (1 + Math.pow(10, (oppR - myR) / 400));
  document.getElementById('elo-win').textContent  = `+${Math.round(K * (1 - E))}`;
  document.getElementById('elo-loss').textContent = `−${Math.round(K * E)}`;
  const draw = Math.round(K * (0.5 - E));
  document.getElementById('elo-draw').textContent = draw >= 0 ? `+${draw}` : `${draw}`;
}

function showGameOver(msg) {
  let title, sub, eloText;

  if (msg.draw) {
    title   = 'A Draw';
    sub     = 'The frontier is balanced — honour preserved';
    eloText = 'Ratings barely changed';
  } else if (msg.winner === myUid) {
    title   = 'Victory';
    sub     = 'You claimed the frontier, Outlaw';
    const gain = Math.round(32 * (1 - 1/(1+Math.pow(10,(1200-myElo)/400))));
    eloText = `+${gain} Elo — well earned`;
  } else {
    title   = 'Defeated';
    sub     = 'Justice was served — ride again';
    const loss = Math.round(32 * (1/(1+Math.pow(10,(1200-myElo)/400))));
    eloText = `−${loss} Elo`;
  }

  showOverlay(title, sub, eloText);
}

function showOverlay(title, sub, eloText) {
  ovTitle.textContent = title;
  ovSub.textContent   = sub;
  ovElo.textContent   = eloText || '';
  overlay.classList.add('show');
}

// ── Start ─────────────────────────────────────────
init();