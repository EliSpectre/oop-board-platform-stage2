"""建造者模式：先由指挥者安排组件，再由客户端构建或渲染界面。"""
from abc import ABC, abstractmethod
from dataclasses import dataclass
from .commands import help_text


@dataclass(frozen=True)
class InterfacePlan:
    components: tuple


class InterfaceBuilder(ABC):
    def reset(self):
        self._components = []

    def add(self, name):
        self._components.append(name)

    def build_header(self):
        self.add("header")

    def build_board(self):
        self.add("board")

    def build_status(self):
        self.add("status")

    def build_hints(self):
        self.add("hints")

    @abstractmethod
    def build_controls(self):
        pass

    @abstractmethod
    def build_history(self):
        pass

    def get_result(self):
        return InterfacePlan(tuple(self._components))


class ConsoleBuilder(InterfaceBuilder):
    def build_controls(self):
        pass

    def build_history(self):
        pass


class GraphicalBuilder(InterfaceBuilder):
    def build_controls(self):
        self.add("controls")

    def build_history(self):
        self.add("history")


class InterfaceDirector:
    def construct(self, builder):
        builder.reset()
        builder.build_header()
        builder.build_controls()
        builder.build_board()
        builder.build_status()
        builder.build_history()
        builder.build_hints()
        return builder.get_result()


def status_text(session):
    if session is None:
        return "尚未开始游戏；黑子X，白子O，空点."
    p, config = session.position, session.config
    text = f"{config.title} {config.size}×{config.size} | "
    text += p.outcome.summary if p.outcome else f"轮到{p.turn.label}"
    capture_label = "翻转" if config.kind == "reversi" else "提子"
    text += f"\n有效动作 {session.history_length} | {capture_label} 黑{p.captures[0]} 白{p.captures[1]}"
    text += f" | 悔棋用量 黑{session.undo_counts[0]}/3 白{session.undo_counts[1]}/3"
    if config.kind == "go":
        text += f" | 连续虚着 {p.passes}/2\n面积计分，白贴7.5，禁自杀、全局同形禁着；结束前请将死子提净。"
    return text


def board_text(session):
    if session is None:
        return ""
    p = session.position
    symbols = (".", "X", "O")
    lines = ["    " + " ".join(f"{i:2}" for i in range(1, p.size+1))]
    for row in range(p.size):
        lines.append(f"{row+1:2}  " + " ".join(f" {symbols[p.board[row*p.size+col]]}" for col in range(p.size)))
    # 统一用ASCII标记，避免终端宽字符导致棋盘错位。
    return "\n".join(lines)


class ConsoleView:
    def __init__(self, plan):
        self.plan = plan

    def render(self, session, hints=True):
        parts = []
        for component in self.plan.components:
            if component == "header":
                parts.append("棋类对战平台 | 五子棋 / 围棋 | X黑 O白 .空")
            elif component == "board":
                parts.append(board_text(session))
            elif component == "status":
                parts.append(status_text(session))
            elif component == "hints" and hints:
                parts.append(help_text())
        return "\n".join(x for x in parts if x)
