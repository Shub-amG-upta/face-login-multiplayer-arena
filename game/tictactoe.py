<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Immersive Tic-Tac-Toe</title>
    <link href="https://fonts.googleapis.com/css2?family=Cinzel:wght@700&family=Rajdhani:wght@500;700&display=swap" rel="stylesheet">
    <link rel="stylesheet" href="style.css">
</head>
<body>
    <div class="ambient-glow glow-cyan"></div>
    <div class="ambient-glow glow-magenta"></div>

    <div class="game-container">
        <h1>Tic-Tac-Toe</h1>
        <div class="status" id="status">Player <span class="highlight-x">X</span>'s Turn</div>
        
        <div class="board" id="board">
            <div class="cell" data-index="0"></div>
            <div class="cell" data-index="1"></div>
            <div class="cell" data-index="2"></div>
            <div class="cell" data-index="3"></div>
            <div class="cell" data-index="4"></div>
            <div class="cell" data-index="5"></div>
            <div class="cell" data-index="6"></div>
            <div class="cell" data-index="7"></div>
            <div class="cell" data-index="8"></div>
        </div>

        <button class="reset-btn" id="resetBtn">Restart Match</button>

        <div class="players-info">
            <div class="player-card x-card active" id="playerXCard">
                <div class="player-avatar">X</div>
                <div class="player-details">
                    <div class="player-uid">UID: 2025115001</div>
                    <div class="player-elo">ELO: 1250</div>
                </div>
            </div>
            
            <div class="player-card o-card" id="playerOCard">
                <div class="player-avatar">O</div>
                <div class="player-details">
                    <div class="player-uid">UID: 2025117042</div>
                    <div class="player-elo">ELO: 1180</div>
                </div>
            </div>
        </div>
    </div>
<script src="/socket.io/socket.io.js"></script>
    <script src="main.js"></script>
</body>
</html>
