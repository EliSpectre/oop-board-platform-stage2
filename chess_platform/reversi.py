"""黑白棋策略：八向夹击翻转、强制弃权、按终局棋子数判胜。"""
from .model import GameError, Outcome, Position, Stone
from .rules import GameRules


class ReversiRules(GameRules):
    def initial_position(self, size):
        board = bytearray(size*size)
        mid = size//2-1
        for r,c,color in [(mid,mid,2),(mid+1,mid+1,2),(mid,mid+1,1),(mid+1,mid,1)]:
            board[r*size+c] = color
        return Position(size, bytes(board))

    def flips(self, board, size, index, color):
        if board[index]:
            return ()
        row,col = divmod(index,size)
        result = []
        for dr,dc in [(-1,-1),(-1,0),(-1,1),(0,-1),(0,1),(1,-1),(1,0),(1,1)]:
            r,c,ray = row+dr,col+dc,[]
            while 0 <= r < size and 0 <= c < size and board[r*size+c] == 3-color:
                ray.append(r*size+c)
                r,c = r+dr,c+dc
            if ray and 0 <= r < size and 0 <= c < size and board[r*size+c] == color:
                result.extend(ray)
        return tuple(result)

    def legal_indices(self, position, color=None):
        color = color or position.turn
        return tuple(i for i,v in enumerate(position.board) if not v and self.flips(position.board,position.size,i,color))

    def score(self, position, reason):
        black,white = position.board.count(1),position.board.count(2)
        winner = Stone.BLACK if black > white else Stone.WHITE if white > black else Stone.EMPTY
        return Outcome(winner, reason, float(black), float(white), position.board.count(0), "")

    def apply(self, position, action, seen):
        if action.kind == "pass":
            if self.legal_indices(position):
                raise GameError("黑白棋有合法棋步时不能弃权")
            other = position.turn.opponent
            result = position.changed(turn=other, last_move=None)
            if not self.legal_indices(result):
                result = result.changed(outcome=self.score(result,"双方均无合法棋步"))
            return result
        if action.kind != "play":
            raise GameError("未知黑白棋动作")
        index = self.require_empty(position, action)
        flips = self.flips(position.board,position.size,index,position.turn)
        if not flips:
            raise GameError("黑白棋落点必须至少夹住并翻转一枚对方棋子")
        board = bytearray(position.board)
        board[index] = position.turn
        for i in flips:
            board[i] = position.turn
        counts = list(position.captures)
        counts[position.turn-1] += len(flips)
        result = position.changed(board=bytes(board), turn=position.turn.opponent, passes=0,
                                  captures=tuple(counts),last_move=(action.row,action.col))
        if not self.legal_indices(result):
            if self.legal_indices(result,position.turn):
                result = result.changed(turn=position.turn)
            else:
                reason = "棋盘已满" if 0 not in result.board else "双方均无合法棋步"
                result = result.changed(outcome=self.score(result,reason))
        return result
