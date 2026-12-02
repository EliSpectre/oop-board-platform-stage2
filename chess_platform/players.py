"""玩家桥接：身份与行棋控制器组合，平台无需区分游客、账号和各级AI。"""
from abc import ABC,abstractmethod
from dataclasses import dataclass


class MoveController(ABC):
    @abstractmethod
    def choose(self,session):
        pass


class HumanController(MoveController):
    def choose(self,session):
        return None


class AIController(MoveController):
    def __init__(self,strategy,level):
        self.strategy,self.level = strategy,level

    def choose(self,session):
        return self.strategy.choose(session)


@dataclass
class Player:
    controller: MoveController
    account_id: object = None
    username: object = None
    recorded_username: object = None

    @property
    def is_ai(self):
        return isinstance(self.controller,AIController)

    @property
    def level(self):
        return self.controller.level if self.is_ai else 0

    @property
    def label(self):
        if self.is_ai:
            return f"AI {self.level}级"
        return self.username if self.account_id else "游客"

    def choose(self,session):
        return self.controller.choose(session)

    def record(self):
        return {"kind":"ai" if self.is_ai else "human","level":self.level,
                "account_id":self.account_id,"username":self.username or self.recorded_username}
