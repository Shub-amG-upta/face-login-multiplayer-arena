const socket = io(); // Connect to the server

const cells = document.querySelectorAll('.cell');
const statusText = document.querySelector('#status');
const resetBtn = document.querySelector('#resetBtn');
const playerXCard = document.querySelector('#playerXCard');
const playerOCard = document.querySelector('#playerOCard');

let board = ["", "", "", "", "", "", "", "", ""];
let currentPlayer = "X";
let isGameActive = true;
let myRole = ""; // Will be 'X', 'O', or 'Spectator'

const winConditions = [
    [0, 1, 2], [3, 4, 5], [6, 7, 8],
    [0, 3, 6], [1, 4, 7], [2, 5, 8],
    [0, 4, 8], [2, 4, 6]
];

// --- OUTGOING COMMUNICATIONS (Sending to Server) ---

cells.forEach(cell => {
    cell.addEventListener('click', function() {
        const cellIndex = this.getAttribute('data-index');
        // Only emit if the game is active, cell is empty, and IT IS YOUR TURN
        if (board[cellIndex] === "" && isGameActive && myRole === currentPlayer) {
            socket.emit('makeMove', cellIndex);
        }
    });
});

resetBtn.addEventListener('click', () => {
    socket.emit('requestRestart');
});

// --- INCOMING COMMUNICATIONS (Listening to Server) ---

socket.on('roleAssigned', (role) => {
    myRole = role;
    if (role === 'Spectator') {
        alert("Room is full! You are watching as a Spectator.");
    } else {
        alert(`You are Player ${role}`);
    }
    updateStatusText();
});

socket.on('moveMade', (data) => {
    // The server tells us someone made a valid move
    const { index, symbol } = data;
    board[index] = symbol;
    
    // Update the UI
    cells[index].textContent = symbol;
    cells[index].classList.add(symbol.toLowerCase());

    // Switch local current player to check for wins properly
    currentPlayer = (symbol === "X") ? "O" : "X";
    
    checkWinner(symbol); // Check if that move won the game
});

socket.on('gameRestarted', () => {
    currentPlayer = "X";
    board = ["", "", "", "", "", "", "", "", ""];
    isGameActive = true;
    
    cells.forEach(cell => {
        cell.textContent = "";
        cell.classList.remove("x", "o", "win"); 
    });
    
    updateStatusText();
});

// --- VISUAL LOGIC (Unchanged from before) ---

function updateStatusText() {
    const spanClass = currentPlayer === "X" ? "highlight-x" : "highlight-o";
    
    if (myRole === "Spectator") {
        statusText.innerHTML = `Spectating: Player <span class="${spanClass}">${currentPlayer}</span>'s Turn`;
    } else if (myRole === currentPlayer) {
        statusText.innerHTML = `Your Turn (<span class="${spanClass}">${currentPlayer}</span>)`;
    } else {
        statusText.innerHTML = `Waiting for Player <span class="${spanClass}">${currentPlayer}</span>...`;
    }
    
    if (currentPlayer === "X") {
        playerXCard.classList.add('active');
        playerOCard.classList.remove('active');
    } else {
        playerOCard.classList.add('active');
        playerXCard.classList.remove('active');
    }
}

function checkWinner(lastSymbol) {
    let roundWon = false;
    let winningCells = [];

    for (let i = 0; i < winConditions.length; i++) {
        const condition = winConditions[i];
        const cellA = board[condition[0]];
        const cellB = board[condition[1]];
        const cellC = board[condition[2]];

        if (cellA === "" || cellB === "" || cellC === "") continue;
        
        if (cellA === cellB && cellB === cellC) {
            roundWon = true;
            winningCells = condition;
            break;
        }
    }

    if (roundWon) {
        const spanClass = lastSymbol === "X" ? "highlight-x" : "highlight-o";
        statusText.innerHTML = `Player <span class="${spanClass}">${lastSymbol}</span> Wins!`;
        isGameActive = false;
        
        cells[winningCells[0]].classList.add('win');
        cells[winningCells[1]].classList.add('win');
        cells[winningCells[2]].classList.add('win');
        
    } else if (!board.includes("")) {
        statusText.innerHTML = `It's a Draw!`;
        isGameActive = false;
        playerXCard.classList.remove('active');
        playerOCard.classList.remove('active');
    } else {
        updateStatusText();
    }
}