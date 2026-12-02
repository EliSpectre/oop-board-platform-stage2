"""不可变值对象以及统一的领域异常。坐标对外使用从1开始的行、列。"""
from dataclasses import dataclass, replace
from enum import IntEnum
from typing import Optional, Tuple


class GameError(ValueError):
    """可反馈给用户的业务错误。"""


class Stone(IntEnum):
    EMPTY = 0
    BLACK = 1
    WHITE = 2

    @property
    def opponent(self):
        return Stone(3 - self.value)

    @property
    def label(self):
        return ("空", "黑方", "白方")[self.value]


def integer(value, name, minimum, maximum):
    if type(value) is not int or not minimum <= value <= maximum:
        raise GameError(f"{name}必须是{minimum}到{maximum}之间的整数")
    return value


@dataclass(frozen=True)
class GameConfig:
    kind: str
    size: int

    def __post_init__(self):
        if self.kind not in ("gomoku", "go", "reversi"):
            raise GameError("游戏类型只能为gomoku、go或reversi（黑白棋）")
        integer(self.size, "棋盘大小", 8, 19)

    @property
    def title(self):
        return {"gomoku":"五子棋", "go":"围棋", "reversi":"黑白棋"}[self.kind]


@dataclass(frozen=True)
class Action:
    kind: str
    row: int = 0
    col: int = 0

    def to_dict(self):
        if self.kind == "play":
            return {"type": "play", "row": self.row, "col": self.col}
        return {"type": self.kind}


@dataclass(frozen=True)
class Outcome:
    winner: Stone
    reason: str
    black_score: Optional[float] = None
    white_score: Optional[float] = None
    neutral: Optional[int] = None
    score_note: str = "（含贴7.5）"

    @property
    def summary(self):
        lead = "平局" if self.winner == Stone.EMPTY else f"{self.winner.label}获胜"
        if self.black_score is not None:
            lead += f"；黑{self.black_score:g}分，白{self.white_score:g}分{self.score_note}"
        return f"{lead}；{self.reason}"


@dataclass(frozen=True)
class Position:
    size: int
    board: bytes
    turn: Stone = Stone.BLACK
    passes: int = 0
    captures: Tuple[int, int] = (0, 0)
    last_move: Optional[Tuple[int, int]] = None
    outcome: Optional[Outcome] = None

    @classmethod
    def empty(cls, size):
        return cls(size, bytes(size * size))

    def index(self, row, col):
        integer(row, "行号", 1, self.size)
        integer(col, "列号", 1, self.size)
        return (row - 1) * self.size + col - 1

    def at(self, row, col):
        return Stone(self.board[self.index(row, col)])

    def changed(self, **values):
        return replace(self, **values)


def neighbors(index, size):
    row, col = divmod(index, size)
    if row:
        yield index - size
    if row + 1 < size:
        yield index + size
    if col:
        yield index - 1
    if col + 1 < size:
        yield index + 1
