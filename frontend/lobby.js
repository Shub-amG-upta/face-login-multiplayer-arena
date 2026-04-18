let lobbySocket;
let me = null;
let pendingChallengeId = null;
let incomingChallengeId = null;
let incomingChallengerName = "";
let currentUsers = [];

const socketDot = document.getElementById("socketDot");
const socketStatus = document.getElementById("socketStatus");
const myAvatar = document.getElementById("myAvatar");
const myName = document.getElementById("myName");
const myUid = document.getElementById("myUid");
const onlineCount = document.getElementById("onlineCount");
const playersGrid = document.getElementById("playersGrid");
const emptyState = document.getElementById("emptyState");
const toastStack = document.getElementById("toastStack");
const challengeModal = document.getElementById("challengeModal");
const challengeTitle = document.getElementById("challengeTitle");
const challengeText = document.getElementById("challengeText");
const acceptChallengeBtn = document.getElementById("acceptChallengeBtn");
const declineChallengeBtn = document.getElementById("declineChallengeBtn");

function initials(name) {
  return (name || "?")
    .split(" ")
    .filter(Boolean)
    .map((part) => part[0])
    .join("")
    .toUpperCase()
    .slice(0, 2) || "?";
}

async function loadMe() {
  const response = await fetch("/api/me");
  if (!response.ok) {
    window.location.href = "/login";
    return;
  }

  me = await response.json();
  myAvatar.textContent = initials(me.name);
  myName.textContent = me.name;
  myUid.textContent = `UID ${me.uid}`;

  if (me.room_id) {
    window.location.href = `/game/${me.room_id}`;
  }
}

function setSocketState(text, mode) {
  socketStatus.textContent = text;
  socketDot.className = "dot";
  if (mode) {
    socketDot.classList.add(mode);
  }
}

function showToast(title, message) {
  const toast = document.createElement("article");
  toast.className = "toast";
  toast.innerHTML = `<strong>${title}</strong><span>${message}</span>`;
  toastStack.appendChild(toast);
  window.setTimeout(() => toast.remove(), 3200);
}

function renderPlayers(users) {
  currentUsers = users;
  const otherPlayers = users.filter((user) => user.uid !== me.uid);
  onlineCount.textContent = String(users.length);
  playersGrid.innerHTML = "";
  emptyState.hidden = otherPlayers.length !== 0;

  otherPlayers.forEach((user) => {
    const card = document.createElement("article");
    card.className = "player-card";
    card.innerHTML = `
      <div class="player-meta">
        <div class="avatar">${initials(user.name)}</div>
        <div>
          <h4>${user.name}</h4>
          <div class="player-uid">UID ${user.uid}</div>
        </div>
      </div>
      <div class="badge-row">
        <span class="badge">Live</span>
      </div>
      <div class="player-actions">
        <button class="challenge-btn" data-uid="${user.uid}" ${pendingChallengeId ? "disabled" : ""}>Match Challenge</button>
      </div>
    `;
    playersGrid.appendChild(card);
  });

  playersGrid.querySelectorAll(".challenge-btn").forEach((button) => {
    button.addEventListener("click", () => {
      if (!lobbySocket || lobbySocket.readyState !== WebSocket.OPEN) {
        showToast("Connection issue", "Lobby websocket is not ready yet.");
        return;
      }
      pendingChallengeId = "sending";
      lobbySocket.send(JSON.stringify({ type: "challenge_user", target_uid: button.dataset.uid }));
      renderPlayers(users);
    });
  });
}

function openIncomingChallenge(challengeId, challengerName) {
  incomingChallengeId = challengeId;
  incomingChallengerName = challengerName;
  challengeTitle.textContent = `${challengerName} challenged you`;
  challengeText.textContent = "Accept to open a dedicated websocket room and begin the synchronized match.";
  challengeModal.hidden = false;
}

function closeIncomingChallenge() {
  incomingChallengeId = null;
  incomingChallengerName = "";
  challengeModal.hidden = true;
}

function connectLobby() {
  const scheme = window.location.protocol === "https:" ? "wss" : "ws";
  lobbySocket = new WebSocket(`${scheme}://${window.location.host}/ws/lobby`);

  lobbySocket.onopen = () => {
    setSocketState("Live lobby connected", "live");
  };

  lobbySocket.onclose = () => {
    setSocketState("Lobby disconnected. Reconnecting…", "offline");
    window.setTimeout(connectLobby, 1200);
  };

  lobbySocket.onerror = () => {
    setSocketState("Lobby connection error", "offline");
  };

  lobbySocket.onmessage = (event) => {
    const payload = JSON.parse(event.data);

    if (payload.type === "presence_snapshot") {
      renderPlayers(payload.users || []);
      return;
    }

    if (payload.type === "challenge_sent") {
      pendingChallengeId = payload.challenge_id;
      renderPlayers(currentUsers);
      showToast("Challenge sent", "Waiting for the other player to accept or decline.");
      return;
    }

    if (payload.type === "challenge_received") {
      openIncomingChallenge(payload.challenge_id, payload.challenger_name);
      return;
    }

    if (payload.type === "challenge_declined") {
      pendingChallengeId = null;
      renderPlayers(currentUsers);
      showToast("Challenge declined", `${payload.target_name} passed on the duel.`);
      return;
    }

    if (payload.type === "challenge_cancelled") {
      if (incomingChallengeId === payload.challenge_id) {
        closeIncomingChallenge();
      }
      if (pendingChallengeId === payload.challenge_id) {
        pendingChallengeId = null;
      }
      renderPlayers(currentUsers);
      showToast("Challenge closed", payload.reason || "That challenge is no longer active.");
      return;
    }

    if (payload.type === "match_found") {
      window.location.href = `/game/${payload.room_id}`;
      return;
    }

    if (payload.type === "error") {
      pendingChallengeId = null;
      renderPlayers(currentUsers);
      showToast("Action blocked", payload.message);
    }
  };
}

acceptChallengeBtn.addEventListener("click", () => {
  if (!incomingChallengeId || !lobbySocket) {
    return;
  }
  lobbySocket.send(JSON.stringify({ type: "accept_challenge", challenge_id: incomingChallengeId }));
  closeIncomingChallenge();
});

declineChallengeBtn.addEventListener("click", () => {
  if (!incomingChallengeId || !lobbySocket) {
    return;
  }
  lobbySocket.send(JSON.stringify({ type: "decline_challenge", challenge_id: incomingChallengeId }));
  showToast("Challenge declined", `You declined ${incomingChallengerName}'s challenge.`);
  closeIncomingChallenge();
});

window.addEventListener("load", async () => {
  await loadMe();
  connectLobby();
});
