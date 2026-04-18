let roomSocket;
let me = null;
let roomState = null;

const roomId = window.location.pathname.split("/").pop();
const board = document.getElementById("board");
const cells = Array.from(document.querySelectorAll(".cell"));
const roomHeading = document.getElementById("roomHeading");
const statusText = document.getElementById("statusText");
const turnText = document.getElementById("turnText");
const playerA = document.getElementById("playerA");
const playerB = document.getElementById("playerB");
const playerAName = document.getElementById("playerAName");
const playerAUid = document.getElementById("playerAUid");
const playerBName = document.getElementById("playerBName");
const playerBUid = document.getElementById("playerBUid");

async function loadMe() {
  const response = await fetch("/api/me");
  if (!response.ok) {
    window.location.href = "/login";
    return;
  }

  me = await response.json();
  if (me.room_id && me.room_id !== roomId) {
    window.location.href = `/game/${me.room_id}`;
  }
}

function renderBoard(state) {
  cells.forEach((cell, index) => {
    const value = state.board[index];
    cell.textContent = value;
    cell.className = "cell";
    if (value) {
      cell.classList.add(value.toLowerCase());
    }
    if ((state.winning_line || []).includes(index)) {
      cell.classList.add("win");
    }
    cell.disabled = !state.is_your_turn || Boolean(value) || state.game_over;
  });
}

function renderPlayers(state) {
  const xPlayer = state.players.find((player) => player.symbol === "X");
  const oPlayer = state.players.find((player) => player.symbol === "O");

  playerAName.textContent = `${xPlayer.name} · X`;
  playerAUid.textContent = `UID ${xPlayer.uid}`;
  playerBName.textContent = `${oPlayer.name} · O`;
  playerBUid.textContent = `UID ${oPlayer.uid}`;

  playerA.classList.toggle("active", state.next_turn === xPlayer.uid && !state.game_over);
  playerB.classList.toggle("active", state.next_turn === oPlayer.uid && !state.game_over);
}

function renderStatus(state) {
  roomHeading.textContent = `Room ${state.room_id}`;

  if (state.game_over) {
    if (state.draw) {
      statusText.textContent = "Draw";
      turnText.textContent = "No empty squares remain. The server closed the room cleanly.";
      return;
    }

    if (state.winner === me.uid) {
      statusText.textContent = "Victory";
      turnText.textContent = "Your final move sealed the match.";
    } else {
      statusText.textContent = "Defeat";
      turnText.textContent = "Your opponent completed the line first.";
    }
    return;
  }

  if (state.is_your_turn) {
    statusText.textContent = "Your move";
    turnText.textContent = `You are ${state.your_symbol}. Pick an empty square and the server will validate it.`;
  } else {
    statusText.textContent = "Opponent thinking";
    turnText.textContent = "Waiting for the other player's move.";
  }
}

function connectRoom() {
  const scheme = window.location.protocol === "https:" ? "wss" : "ws";
  roomSocket = new WebSocket(`${scheme}://${window.location.host}/ws/game/${roomId}`);

  roomSocket.onmessage = (event) => {
    const payload = JSON.parse(event.data);

    if (payload.type === "game_state") {
      roomState = payload;
      renderPlayers(payload);
      renderBoard(payload);
      renderStatus(payload);
      return;
    }

    if (payload.type === "invalid_move") {
      turnText.textContent = payload.reason || "That move was rejected by the server.";
      return;
    }

    if (payload.type === "opponent_disconnected") {
      statusText.textContent = "Opponent disconnected";
      turnText.textContent = "The room closed because the other player left.";
      cells.forEach((cell) => {
        cell.disabled = true;
      });
    }
  };

  roomSocket.onclose = () => {
    if (!roomState || !roomState.game_over) {
      statusText.textContent = "Room disconnected";
      turnText.textContent = "Connection dropped. Return to the lobby and start a new match if needed.";
      cells.forEach((cell) => {
        cell.disabled = true;
      });
    }
  };
}

board.addEventListener("click", (event) => {
  const target = event.target.closest(".cell");
  if (!target || !roomSocket || roomSocket.readyState !== WebSocket.OPEN || !roomState) {
    return;
  }

  roomSocket.send(JSON.stringify({
    type: "make_move",
    cell: Number(target.dataset.index),
  }));
});

window.addEventListener("load", async () => {
  await loadMe();
  connectRoom();
});
