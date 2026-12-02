"""对局聚合：以不可变局面做备忘录，保存可验证的命令事件。"""
from .model import Action, GameError, Outcome, Position, Stone


class GameSession:
    undo_limit = 3
    max_events = 10000

    def __init__(self, config, rules):
        self.config = config
        self.rules = rules
        self.position = rules.initial_position(config.size)
        self._history = []
        self._events = []
        self._undo_counts = [0, 0]

    @property
    def events(self):
        return tuple(self._events)

    @property
    def undo_counts(self):
        return tuple(self._undo_counts)

    @property
    def history_length(self):
        return len(self._history)

    def seen_boards(self):
        return {p.board for p in self._history} | {self.position.board}

    def execute(self, action):
        if len(self._events) >= self.max_events:
            raise GameError("操作记录已达10000条，请保存后重新开始")
        if action.kind == "undo":
            return self._undo(action)
        if self.position.outcome:
            raise GameError("棋局已经结束，请开始新游戏或悔棋")
        before = self.position
        if action.kind == "resign":
            after = before.changed(outcome=Outcome(before.turn.opponent, f"{before.turn.label}投子认负"))
        elif action.kind in ("play", "pass"):
            after = self.rules.apply(before, action, self.seen_boards())
        else:
            raise GameError("未知对局动作")
        self._history.append(before)
        self.position = after
        self._events.append(action)
        if action.kind == "play":
            captured = sum(after.captures) - sum(before.captures)
            message = f"{before.turn.label}落子（{action.row},{action.col}）"
            if captured:
                message += (f"，翻转{captured}子" if self.config.kind == "reversi" else f"，提走{captured}子")
            if self.config.kind == "reversi" and after.turn == before.turn and not after.outcome:
                message += "；对方无合法棋步，自动弃权，当前方继续"
        else:
            message = f"{before.turn.label}" + ("虚着" if action.kind == "pass" else "认负")
        if after.outcome:
            message += "；" + after.outcome.summary
        return message

    def _undo(self, action):
        if not self._history:
            raise GameError("无棋子或动作可悔")
        requester = self.position.turn - 1
        if self._undo_counts[requester] >= self.undo_limit:
            raise GameError(f"{self.position.turn.label}悔棋次数已达上限{self.undo_limit}")
        self._undo_counts[requester] += 1
        self.position = self._history.pop()
        self._events.append(action)
        return f"已撤销上一步；轮到{self.position.turn.label}；悔棋用量 黑{self._undo_counts[0]}/3 白{self._undo_counts[1]}/3"

    def summary(self):
        p = self.position
        outcome = None
        if p.outcome:
            o = p.outcome
            outcome = {"winner": int(o.winner), "reason": o.reason, "black_score": o.black_score,
                       "white_score": o.white_score, "neutral": o.neutral}
        return {"board": list(p.board), "turn": int(p.turn), "passes": p.passes,
                "captures": list(p.captures), "last_move": list(p.last_move) if p.last_move else None,
                "outcome": outcome, "undo_counts": list(self.undo_counts), "history_length": self.history_length}
