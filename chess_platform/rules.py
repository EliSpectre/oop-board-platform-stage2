"""策略模式：不同棋规使用同一apply接口，客户端无需分支计算胜负。"""
from abc import ABC, abstractmethod
from .model import Action, GameError, Outcome, Position, Stone, neighbors


class GameRules(ABC):
    def initial_position(self, size):
        return Position.empty(size)

    @abstractmethod
    def apply(self, position, action, seen):
        """返回新局面；非法动作抛错，不改变输入局面。"""

    def require_empty(self, position, action):
        index = position.index(action.row, action.col)
        if position.board[index]:
            raise GameError("该位置已有棋子")
        return index


class GomokuRules(GameRules):
    def apply(self, position, action, seen):
        if action.kind != "play":
            raise GameError("五子棋不允许虚着")
        index = self.require_empty(position, action)
        board = bytearray(position.board)
        board[index] = position.turn
        board = bytes(board)
        winner = self.has_five(board, position.size, index, position.turn)
        outcome = Outcome(position.turn, "五连及以上") if winner else None
        if outcome is None and 0 not in board:
            outcome = Outcome(Stone.EMPTY, "棋盘已满且双方均未五连")
        return position.changed(board=board, turn=position.turn.opponent, passes=0,
                                last_move=(action.row, action.col), outcome=outcome)

    def has_five(self, board, size, index, color):
        row, col = divmod(index, size)
        for dr, dc in [(0, 1), (1, 0), (1, 1), (1, -1)]:
            count = 1
            for sign in [-1, 1]:
                r, c = row + sign * dr, col + sign * dc
                while 0 <= r < size and 0 <= c < size and board[r*size+c] == color:
                    count += 1
                    r, c = r + sign * dr, c + sign * dc
            if count >= 5:
                return True
        return False


class GoRules(GameRules):
    komi = 7.5

    def group_and_liberties(self, board, size, start):
        color = board[start]
        group, liberties, stack = {start}, set(), [start]
        while stack:
            for point in neighbors(stack.pop(), size):
                if not board[point]:
                    liberties.add(point)
                elif board[point] == color and point not in group:
                    group.add(point)
                    stack.append(point)
        return group, liberties

    def place(self, position, action, seen):
        index = self.require_empty(position, action)
        board = bytearray(position.board)
        board[index] = position.turn
        checked, removed = set(), set()
        for point in neighbors(index, position.size):
            if board[point] == position.turn.opponent and point not in checked:
                group, liberties = self.group_and_liberties(board, position.size, point)
                checked.update(group)
                if not liberties:
                    removed.update(group)
        for point in removed:
            board[point] = Stone.EMPTY
        _, liberties = self.group_and_liberties(board, position.size, index)
        if not liberties:
            raise GameError("禁入点：落子后己方棋块无气，且未能提子")
        board = bytes(board)
        if board in seen:
            raise GameError("劫争/全局同形：落子不得重复本局历史棋盘")
        captures = list(position.captures)
        captures[position.turn - 1] += len(removed)
        return position.changed(board=board, turn=position.turn.opponent, passes=0,
                                captures=tuple(captures), last_move=(action.row, action.col))

    def has_legal_placement(self, position, seen, color):
        candidate = position.changed(turn=color, outcome=None)
        for index, value in enumerate(position.board):
            if not value:
                row, col = divmod(index, position.size)
                try:
                    self.place(candidate, Action("play", row+1, col+1), seen)
                    return True
                except GameError:
                    pass
        return False

    def apply(self, position, action, seen):
        if action.kind == "pass":
            result = position.changed(turn=position.turn.opponent, passes=position.passes+1,
                                      last_move=None)
            if result.passes == 2:
                result = result.changed(outcome=self.score(result, "双方连续虚着，按当前盘面面积计分"))
            return result
        if action.kind != "play":
            raise GameError("围棋动作不合法")
        result = self.place(position, action, seen)
        future_seen = seen | {result.board}
        if not self.has_legal_placement(result, future_seen, result.turn) and not self.has_legal_placement(result, future_seen, result.turn.opponent):
            result = result.changed(outcome=self.score(result, "双方均无合法落点"))
        return result

    def score(self, position, reason):
        board, size = position.board, position.size
        areas = [0, board.count(Stone.BLACK), board.count(Stone.WHITE)]
        visited, neutral = set(), 0
        for start, value in enumerate(board):
            if value or start in visited:
                continue
            region, borders, stack = {start}, set(), [start]
            visited.add(start)
            while stack:
                for point in neighbors(stack.pop(), size):
                    if board[point]:
                        borders.add(board[point])
                    elif point not in visited:
                        region.add(point)
                        visited.add(point)
                        stack.append(point)
            if len(borders) == 1:
                areas[next(iter(borders))] += len(region)
            else:
                neutral += len(region)
        black, white = float(areas[1]), areas[2] + self.komi
        winner = Stone.BLACK if black > white else Stone.WHITE if white > black else Stone.EMPTY
        return Outcome(winner, reason, black, white, neutral)


class GameFactory:
    """工厂复用无状态规则策略，不为每一步重新创建规则对象。"""
    def __init__(self):
        from .reversi import ReversiRules
        self._rules = {"gomoku": GomokuRules(), "go": GoRules(), "reversi": ReversiRules()}

    def rules_for(self, kind):
        try:
            return self._rules[kind]
        except (KeyError, TypeError):
            raise GameError("未知游戏类型") from None
