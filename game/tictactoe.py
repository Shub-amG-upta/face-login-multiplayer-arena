class TicTacToe:
    def __init__(self, px, po):
        self.board = [""] * 9
        self.px = px        
        self.po = po       
        self.turn = px    
        self.winner = None
        self.over = False

    def move(self, uid, cell):
        if self.over:
            return {"valid": False, "reason": "game over"}
        if uid != self.turn:
            return {"valid": False, "reason": "not your turn"}
        if cell < 0 or cell > 8:
            return {"valid": False, "reason": "invalid cell"}
        if self.board[cell] != "":
            return {"valid": False, "reason": "cell already taken"}

        sym = "X" if uid == self.px else "O"
        self.board[cell] = sym

        w = self._winner()
        if w:
            self.over = True
            self.winner = self.px if w == "X" else self.po
            return {"valid": True, "board": self.board, "over": True, "winner": self.winner, "draw": False}

        if "" not in self.board:
            self.over = True
            return {"valid": True, "board": self.board, "over": True, "winner": None, "draw": True}

        self.turn = self.po if uid == self.px else self.px
        return {"valid": True, "board": self.board, "over": False, "winner": None, "draw": False, "next": self.turn}

    def _winner(self):
        b = self.board
        lines = [
            [0,1,2],[3,4,5],[6,7,8],  #rows
            [0,3,6],[1,4,7],[2,5,8],  #cols
            [0,4,8],[2,4,6]           #diagonaals
        ]
        for l in lines:
            if b[l[0]] != "" and b[l[0]] == b[l[1]] == b[l[2]]:
                return b[l[0]]
        return None

    def forfeit(self, uid):
        self.over = True
        self.winner = self.po if uid == self.px else self.px
        return {"over": True, "winner": self.winner, "forfeit": True, "by": uid}

    def state(self):
        return {
            "board": self.board,
            "turn": self.turn,
            "over": self.over,
            "winner": self.winner,
            "px": self.px,
            "po": self.po
        }