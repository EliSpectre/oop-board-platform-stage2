"""第二阶段门面：组合账户、控制器、录像和原有对局后端。"""
from pathlib import Path
import sqlite3
import threading
import uuid
from .accounts import AccountRepository
from .ai import AIFactory
from .model import Action,GameError,integer
from .players import Player,HumanController,AIController
from .recordings import RecordingStore,ReplayController
from .service import GameService,Reply
from .views import status_text


def seat_number(value):
    if isinstance(value,bool):
        raise GameError("座位只能为black或white")
    if value in ("black","黑",1):
        return 1
    if value in ("white","白",2):
        return 2
    raise GameError("座位只能为black或white")


class MatchPlatform(GameService):
    def __init__(self,accounts=None,data_directory=None,seed=None,ai_iterations=320):
        super().__init__(store=RecordingStore())
        directory = Path(data_directory) if data_directory else Path(__file__).resolve().parents[1]/"data"
        self.accounts = accounts or AccountRepository(directory/"accounts.sqlite")
        self.players = [Player(HumanController()),Player(HumanController())]
        self.ai_factory = AIFactory()
        self.ai_seed,self.ai_iterations = seed,ai_iterations
        self.replay = None
        self.lock = threading.RLock()
        self._credit_was_applied_here = False
        self.last_ai_trace = []

    def require_editable_players(self):
        if self.replay:
            raise GameError("请先退出回放模式")
        if self.session and not self.session.position.outcome:
            raise GameError("对局进行中不能更换玩家或登录身份")

    def register(self,username,password):
        profile = self.accounts.register(username,password)
        return f"账号 {profile.username} 注册成功，请选择黑白座位登录"

    def bind_profile(self,seat,profile):
        self.require_editable_players()
        color = seat_number(seat)
        if self.players[2-color].account_id == profile.id:
            raise GameError("同一账号不能同时登录双方")
        self.players[color-1] = Player(HumanController(),profile.id,profile.username)
        return f"{('黑方','白方')[color-1]}已登录 {profile.username}；对局{profile.games}，胜{profile.wins}"

    def login(self,seat,username,password):
        self.require_editable_players()
        return self.bind_profile(seat,self.accounts.authenticate(username,password))

    def logout(self,seat):
        self.require_editable_players()
        self.players[seat_number(seat)-1] = Player(HumanController())
        return "已退出账号，当前为游客"

    def configure_player(self,seat,kind,level=0):
        self.require_editable_players()
        color = seat_number(seat)
        if kind == "human":
            old = self.players[color-1]
            if old.is_ai:
                self.players[color-1] = Player(HumanController())
        elif kind == "ai":
            strategy = self.ai_factory.create(level,None if self.ai_seed is None else self.ai_seed+color,self.ai_iterations)
            self.players[color-1] = Player(AIController(strategy,level))
        else:
            raise GameError("玩家类型为human或ai")
        return f"{('黑方','白方')[color-1]}控制器：{self.players[color-1].label}"

    def validate_mode(self,kind,size):
        if any(p.level == 3 for p in self.players) and (kind != "reversi" or size != 8):
            raise GameError("三级MCTS使用标准8路黑白棋；其他棋盘可使用一级或二级AI")

    def initialize_recording(self):
        self.session.recording_id = uuid.uuid4().hex
        self.session.recorded_players = [p.record() for p in self.players]
        self._credit_was_applied_here = False

    def start(self,kind,size):
        if self.replay:
            raise GameError("回放只读，请先退出回放")
        self.validate_mode(kind,size)
        message = super().start(kind,size)
        self.initialize_recording()
        return message

    def restart(self):
        if self.replay:
            raise GameError("回放只读，请先退出回放")
        message = super().restart()
        self.initialize_recording()
        return message

    def act(self,action):
        if self.replay:
            raise GameError("回放模式只读，不能改变真实对局")
        game = self.require_session()
        before = (game.position,game._history[:],game._events[:],game._undo_counts[:],self._credit_was_applied_here)
        try:
            message = super().act(action)
            if before[0].outcome and not game.position.outcome and self._credit_was_applied_here:
                self.accounts.revoke_result(game.recording_id)
                self._credit_was_applied_here = False
                message += "；本次终局战绩已撤回"
            elif not before[0].outcome and game.position.outcome:
                applied = self.accounts.record_result(game.recording_id,game.config.kind,game.position.outcome.winner,[p.account_id for p in self.players])
                self._credit_was_applied_here = applied
                message += "；战绩已登记" if applied else "；同一对局已登记，未重复计分"
            return message
        except Exception:
            game.position,game._history,game._events,game._undo_counts,self._credit_was_applied_here = before
            raise

    def step(self):
        if self.replay:
            raise GameError("回放只读")
        game = self.require_session()
        if game.position.outcome:
            raise GameError("棋局已经结束")
        player = self.players[game.position.turn-1]
        action = player.choose(game)
        if action is None:
            raise GameError("当前为人类玩家回合")
        message = self.act(action)
        self.last_ai_trace.append({"action":action.to_dict(),"message":message})
        return f"{player.label}：{message}"

    def auto(self,limit=128):
        integer(limit,"AI步数上限",1,2000)
        count,last = 0,""
        while count < limit:
            game = self.require_session()
            if game.position.outcome or not self.players[game.position.turn-1].is_ai:
                break
            last = self.step()
            count += 1
        return f"已执行{count}步AI；{last or '等待人类玩家'}"

    def save(self,path):
        if self.replay:
            raise GameError("回放只读，请先退出回放")
        game = self.require_session()
        self.store.save(game,path)
        self.accounts.attach_recording(game.recording_id,[p.account_id for p in self.players],path)
        return f"局面与{len(game.events)}条录像事件已保存：{path}，已关联登录账号"

    def load(self,path):
        if self.replay:
            raise GameError("请先退出回放")
        candidate = self.store.load(path,self.factory)
        return self.restore(candidate)

    def restore(self,candidate):
        restored = []
        for color,record in enumerate(candidate.recorded_players,1):
            current = self.players[color-1]
            if record["kind"] == "ai":
                strategy = self.ai_factory.create(record["level"],None if self.ai_seed is None else self.ai_seed+color,self.ai_iterations)
                restored.append(Player(AIController(strategy,record["level"])))
            elif current.account_id and current.account_id == record["account_id"]:
                restored.append(current)
            else:
                # 录像中的用户名不是登录凭据，不能凭文件获得身份。
                restored.append(Player(HumanController(),recorded_username=record["username"]))
        self.session,self.players = candidate,restored
        self._credit_was_applied_here = False
        return f"已读取{candidate.config.title}局面和录像；已有身份仅在账号匹配时保留，终局不补记战绩"

    def start_replay(self,path):
        loaded = self.store.load(path,self.factory)
        self.replay = ReplayController(loaded)
        return f"进入只读回放，共{len(self.replay.frames)-1}条事件；next/prev/seek可逐帧观看"

    @property
    def display_session(self):
        return self.replay.current if self.replay else self.session

    def player_info(self):
        if self.replay:
            result = []
            for r in self.replay.recorded_players:
                result.append({"label":f"AI {r['level']}级" if r["kind"] == "ai" else (r["username"] or "游客")+"（录像）",
                               "kind":r["kind"],"level":r["level"],"games":None,"wins":None})
            return result
        result = []
        for player in self.players:
            profile = self.accounts.get(player.account_id) if player.account_id else None
            result.append({"label":player.label,"kind":"ai" if player.is_ai else "human","level":player.level,
                           "games":profile.games if profile else 0,"wins":profile.wins if profile else 0})
        return result

    def view_status(self):
        lines = [status_text(self.display_session)]
        for color,info in enumerate(self.player_info(),1):
            lines.append(f"{('黑方','白方')[color-1]}：{info['label']}"+(f" · 对局{info['games']} 胜{info['wins']}" if info["games"] is not None else ""))
        if self.replay:
            lines.append(f"只读回放 {self.replay.index}/{len(self.replay.frames)-1}：{self.replay.current.action_label}")
        return "\n".join(lines)

    def snapshot(self):
        game = self.display_session
        if game:
            p = game.position
            o = p.outcome
            position = {"board":list(p.board),"turn":int(p.turn),"passes":p.passes,"captures":list(p.captures),
                        "last_move":p.last_move,"outcome":None if o is None else {
                        "winner":int(o.winner),"reason":o.reason,"black_score":o.black_score,
                        "white_score":o.white_score,"neutral":o.neutral,"score_note":o.score_note}}
            view = {"config":{"kind":game.config.kind,"size":game.config.size},"position":position,
                    "history_length":game.history_length,"undo_counts":list(game.undo_counts)}
        else:
            view = None
        return {"session":view,"players":self.player_info(),"status":self.view_status(),
                "replay":None if not self.replay else {"index":self.replay.index,"last":len(self.replay.frames)-1}}

    def dispatch(self,command):
        with self.lock:
            try:
                name,args = command.name,command.args
                if name == "register":
                    message = self.register(*args)
                elif name == "login":
                    message = self.login(*args)
                elif name == "logout":
                    message = self.logout(*args)
                elif name == "player":
                    message = self.configure_player(*args)
                elif name == "step":
                    message = self.step()
                elif name == "auto":
                    message = self.auto(*args)
                elif name == "replay":
                    message = self.start_replay(*args)
                elif name in ("next","prev","seek"):
                    if not self.replay:
                        raise GameError("当前不在回放模式")
                    index = args[0] if name == "seek" else self.replay.index+(1 if name == "next" else -1)
                    message = self.replay.seek(index)
                elif name == "replayclose":
                    if not self.replay:
                        raise GameError("当前不在回放模式")
                    self.replay = None
                    message = "已退出回放，真实对局保持原样"
                elif name == "stats":
                    message = "\n".join(self.view_status().splitlines()[-2:])
                elif name == "recordings":
                    player = self.players[seat_number(args[0])-1]
                    if not player.account_id:
                        raise GameError("请先登录该座位的账号")
                    entries = self.accounts.recordings(player.account_id)
                    message = "\n".join(f"{e['recording_id']} {e['file_path']}" for e in entries) or "该账号暂无关联录像"
                else:
                    if name in ("play","pass","resign") and self.session and self.players[self.session.position.turn-1].is_ai:
                        raise GameError("当前为AI回合，请使用step或auto")
                    return super().dispatch(command)
                return Reply(True,message)
            except (GameError,OSError,sqlite3.Error) as exc:
                return Reply(False,str(exc) if isinstance(exc,GameError) else "本地数据文件读写失败")

    def close(self):
        self.accounts.close()
