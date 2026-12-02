"""版本2录像封装兼容版本1存档；回放只读，不触发战绩或修改当前对局。"""
from dataclasses import dataclass
import re
import uuid
from .accounts import username_key
from .model import GameError,integer
from .session import GameSession
from .storage import JsonGameStore,exact_keys


class RecordingStore(JsonGameStore):
    def document(self,session):
        if not hasattr(session,"recording_id"):
            session.recording_id = uuid.uuid4().hex
        players = getattr(session,"recorded_players",[{"kind":"human","level":0,"account_id":None,"username":None} for _ in range(2)])
        return {"format":"ln-match-recording","version":2,"match_id":session.recording_id,
                "players":players,"game":super().document(session)}

    def decode(self,document,factory):
        if type(document) is dict and document.get("format") == "ln-board-platform":
            session = super().decode(document,factory)
            session.recording_id = uuid.uuid4().hex
            session.recorded_players = [{"kind":"human","level":0,"account_id":None,"username":None} for _ in range(2)]
            return session
        exact_keys(document,("format","version","match_id","players","game"),"录像根节点")
        if document["format"] != "ln-match-recording" or type(document["version"]) is not int or document["version"] != 2:
            raise GameError("不支持的录像格式或版本")
        if not isinstance(document["match_id"],str) or not re.fullmatch(r"[0-9a-f]{32}",document["match_id"]):
            raise GameError("录像对局标识不合法")
        players = document["players"]
        if type(players) is not list or len(players) != 2:
            raise GameError("录像玩家信息不合法")
        for player in players:
            exact_keys(player,("kind","level","account_id","username"),"玩家")
            if player["kind"] not in ("human","ai"):
                raise GameError("录像玩家类型不合法")
            integer(player["level"],"AI级别",1,3) if player["kind"] == "ai" else integer(player["level"],"人类级别",0,0)
            if player["username"] is not None:
                username_key(player["username"])
            user_id = player["account_id"]
            if user_id is not None and (not isinstance(user_id,str) or not re.fullmatch(r"[0-9a-f]{32}",user_id)):
                raise GameError("录像账号标识不合法")
            if player["kind"] == "ai" and (user_id is not None or player["username"] is not None):
                raise GameError("AI不能绑定账号身份")
        if players[0]["account_id"] and players[0]["account_id"] == players[1]["account_id"]:
            raise GameError("录像双方不能是同一账号")
        session = super().decode(document["game"],factory)
        if any(p["level"] == 3 for p in players) and (session.config.kind != "reversi" or session.config.size != 8):
            raise GameError("录像中的三级AI需使用8路黑白棋")
        session.recording_id = document["match_id"]
        session.recorded_players = players
        return session


@dataclass(frozen=True)
class ReplayFrame:
    config: object
    position: object
    undo_counts: tuple
    history_length: int
    action_label: str


class ReplayController:
    def __init__(self,loaded):
        self.recorded_players = loaded.recorded_players
        game = GameSession(loaded.config,loaded.rules)
        self.frames = [ReplayFrame(game.config,game.position,game.undo_counts,0,"初始局面")]
        for action in loaded.events:
            message = game.execute(action)
            self.frames.append(ReplayFrame(game.config,game.position,game.undo_counts,game.history_length,message))
        self.index = 0

    @property
    def current(self):
        return self.frames[self.index]

    def seek(self,index):
        integer(index,"回放帧",0,len(self.frames)-1)
        self.index = index
        return f"回放 {self.index}/{len(self.frames)-1}：{self.current.action_label}"
