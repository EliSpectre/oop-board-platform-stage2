"""局域网附加题：权威服务器、选座、版本校验与无密码明文的登录证明。"""
import hashlib
import hmac
import json
from pathlib import Path
import secrets
from types import SimpleNamespace
import socket
import socketserver
import threading
import time
from .commands_v2 import ExtendedCommandParser
from .model import GameConfig,GameError,Outcome,Position,Stone,integer
from .platform import MatchPlatform,seat_number
from .recordings import RecordingStore,ReplayController
from .rules import GameFactory
from .service import Reply


class NetworkRoom:
    def __init__(self,platform):
        self.platform = platform
        self.lock = threading.RLock()
        self.claims = {}
        self.revision = 0
        self.last_feedback = "等待两位客户端选座"
        self.parser = ExtendedCommandParser()

    def response(self,peer,ok=True,message="已同步",**extra):
        game = self.platform.session
        player = self.platform.players[peer["seat"]-1] if peer.get("seat") else None
        required = bool(player and player.account_id and not peer.get("authenticated"))
        return {"ok":ok,"message":message,"revision":self.revision,
                "state":self.platform.snapshot(),"last_feedback":self.last_feedback,
                "login_required":required,**extra}

    def handle(self,peer,request):
        with self.lock:
            if type(request) is not dict or not isinstance(request.get("op"),str):
                raise GameError("网络请求格式错误")
            op = request["op"]
            if op == "join":
                if peer.get("seat"):
                    raise GameError("本连接已经选座")
                seat = seat_number(request.get("seat"))
                if seat in self.claims:
                    raise GameError("该座位已被占用")
                self.claims[seat] = peer["token"]
                peer.update(seat=seat,authenticated=not bool(self.platform.players[seat-1].account_id))
                return self.response(peer,message=f"已选择{('黑方','白方')[seat-1]}")
            if not peer.get("seat"):
                raise GameError("请先选择black或white座位")
            if op == "show":
                return self.response(peer)
            if op == "auth_begin":
                username = request.get("username")
                data = self.platform.accounts.challenge(username)
                nonce = secrets.token_hex(32)
                peer["challenge"] = {"username":username,"nonce":nonce,"expires":time.monotonic()+60,**data}
                return self.response(peer,message="请完成一次性登录证明",challenge={"nonce":nonce,**data})
            if op == "auth_finish":
                challenge = peer.pop("challenge",None)
                if not challenge or time.monotonic() > challenge["expires"]:
                    raise GameError("登录挑战已使用或过期")
                message = f"{challenge['nonce']}:{challenge['canonical']}:{peer['seat']}"
                profile = self.platform.accounts.verify_proof(challenge["username"],message,request.get("proof"))
                if self.platform.session and not self.platform.session.position.outcome:
                    if self.platform.players[peer["seat"]-1].account_id != profile.id:
                        raise GameError("进行中的对局只能由原账号重新认证")
                    feedback = "原座位账号已重新认证"
                else:
                    feedback = self.platform.bind_profile(peer["seat"],profile)
                peer["authenticated"] = True
                self.revision += 1
                self.last_feedback = feedback
                return self.response(peer,message=feedback)
            player = self.platform.players[peer["seat"]-1]
            if player.account_id and not peer.get("authenticated"):
                raise GameError("此座位需要原账号登录后才能操作")
            if op == "recording":
                game = self.platform.require_session()
                self.platform.accounts.attach_recording(game.recording_id,[p.account_id for p in self.platform.players],"client-download://"+game.recording_id)
                return self.response(peer,message="已下载录像",recording=self.platform.store.document(game))
            if op == "import":
                self.check_revision(request)
                if peer["seat"] != 1:
                    raise GameError("读取覆盖只允许黑方发起")
                candidate = self.platform.store.decode(request.get("recording"),self.platform.factory)
                feedback = self.platform.restore(candidate)
                self.revision += 1
                self.last_feedback = feedback
                return self.response(peer,message=feedback)
            if op != "command" or not isinstance(request.get("text"),str) or len(request["text"]) > 1024:
                raise GameError("未知网络请求")
            command = self.parser.parse(request["text"])
            allowed = {"new","restart","play","pass","undo","resign","player","step","auto","stats","logout"}
            if command.name not in allowed:
                raise GameError("该命令不通过网络执行；存读档在客户端本地处理")
            readonly = command.name == "stats"
            if not readonly:
                self.check_revision(request)
            if command.name in ("new","restart","auto") and peer["seat"] != 1:
                raise GameError("开局、重开或AI连走由黑方发起")
            if command.name in ("play","pass","undo","resign"):
                if self.platform.require_session().position.turn != peer["seat"]:
                    raise GameError("未轮到本客户端所执颜色")
            if command.name in ("player","logout") and seat_number(command.args[0]) != peer["seat"]:
                raise GameError("只能配置自己的座位")
            if command.name == "step" and peer["seat"] != 1:
                raise GameError("网络AI推进由黑方控制")
            reply = self.platform.dispatch(command)
            if reply.ok and not readonly:
                self.revision += 1
                self.last_feedback = reply.message
            return self.response(peer,reply.ok,reply.message)

    def check_revision(self,request):
        revision = request.get("revision")
        if type(revision) is not int or revision != self.revision:
            raise GameError("局面版本已更新，已同步最新状态，请重新操作")

    def leave(self,peer):
        with self.lock:
            seat = peer.get("seat")
            if seat and self.claims.get(seat) == peer["token"]:
                del self.claims[seat]


class RequestHandler(socketserver.StreamRequestHandler):
    max_line = 4*1024*1024+8192

    def handle(self):
        peer = {"token":secrets.token_hex(16)}
        room = self.server.room
        try:
            while True:
                raw = self.rfile.readline(self.max_line+1)
                if not raw:
                    break
                if len(raw) > self.max_line or not raw.endswith(b"\n"):
                    self.wfile.write(b'{"ok":false,"message":"request too large"}\n')
                    break
                try:
                    request = json.loads(raw.decode("utf-8"))
                    result = room.handle(peer,request)
                except (GameError,ValueError,TypeError,KeyError,RecursionError) as exc:
                    with room.lock:
                        result = room.response(peer,False,str(exc) if isinstance(exc,GameError) else "网络请求格式错误")
                data = (json.dumps(result,ensure_ascii=False,separators=(",",":"))+"\n").encode("utf-8")
                self.wfile.write(data)
                self.wfile.flush()
        except (OSError,ConnectionError):
            pass
        finally:
            room.leave(peer)


class GameTCPServer(socketserver.ThreadingTCPServer):
    allow_reuse_address = True
    daemon_threads = True

    def __init__(self,address,platform):
        self.room = NetworkRoom(platform)
        super().__init__(address,RequestHandler)


def session_from_snapshot(data):
    if data is None:
        return None
    config = GameConfig(**data["config"])
    values = data["position"]
    board = values["board"]
    if not isinstance(board,list) or len(board) != config.size**2 or any(type(v) is not int or v not in (0,1,2) for v in board):
        raise GameError("服务器棋盘数据不合法")
    outcome = values["outcome"]
    if outcome:
        outcome = Outcome(**{**outcome,"winner":Stone(outcome["winner"])})
    position = Position(config.size,bytes(board),Stone(values["turn"]),values["passes"],
                        tuple(values["captures"]),tuple(values["last_move"]) if values["last_move"] else None,outcome)
    return SimpleNamespace(config=config,position=position,history_length=data["history_length"],undo_counts=tuple(data["undo_counts"]))


class RemotePlatform:
    """代理模式：图形/命令行客户端复用平台外观，具体操作委托服务器。"""
    is_remote = True
    max_line = RequestHandler.max_line

    def __init__(self,host,port,seat,timeout=30):
        self.seat = seat_number(seat)
        self.socket = socket.create_connection((host,port),timeout=timeout)
        self.stream = self.socket.makefile("rwb")
        self.lock = threading.RLock()
        self.replay = None
        self._snapshot = {"session":None,"players":[],"status":"正在连接","replay":None}
        self.revision = -1
        self.last_feedback = ""
        result = self.request({"op":"join","seat":self.seat})
        if not result["ok"]:
            self.close()
            raise GameError(result["message"])

    def request(self,payload):
        with self.lock:
            try:
                data = (json.dumps(payload,ensure_ascii=False,separators=(",",":"))+"\n").encode("utf-8")
                if len(data) > self.max_line:
                    raise GameError("网络请求过大")
                self.stream.write(data)
                self.stream.flush()
                raw = self.stream.readline(self.max_line+1)
                if not raw or len(raw) > self.max_line:
                    raise GameError("连接已断开或响应过大")
                result = json.loads(raw.decode("utf-8"))
                if "state" in result:
                    session_from_snapshot(result["state"]["session"])
                    self._snapshot = result["state"]
                    self.revision = result["revision"]
                    self.last_feedback = result["last_feedback"]
                    self.login_required = result["login_required"]
                return result
            except (OSError,ValueError,KeyError,TypeError) as exc:
                raise GameError("网络连接或响应不合法") from exc

    def poll(self):
        return self.request({"op":"show"})

    def login(self,seat,username,password):
        if seat_number(seat) != self.seat:
            raise GameError("只能登录自己的网络座位")
        result = self.request({"op":"auth_begin","username":username})
        if not result["ok"]:
            return Reply(False,result["message"])
        challenge = result["challenge"]
        integer(challenge["iterations"],"密码校验轮数",1000,2000000)
        salt = bytes.fromhex(challenge["salt"])
        if len(salt) != 16:
            raise GameError("服务器盐值不合法")
        key = hashlib.pbkdf2_hmac("sha256",password.encode("utf-8"),salt,challenge["iterations"])
        message = f"{challenge['nonce']}:{challenge['canonical']}:{self.seat}"
        proof = hmac.new(key,message.encode("utf-8"),"sha256").hexdigest()
        result = self.request({"op":"auth_finish","proof":proof})
        return Reply(result["ok"],result["message"])

    @property
    def session(self):
        return session_from_snapshot(self._snapshot["session"])

    @property
    def display_session(self):
        return self.replay.current if self.replay else self.session

    def player_info(self):
        if self.replay:
            return [{"label":r["username"] or (f"AI {r['level']}级" if r["kind"] == "ai" else "游客"),
                     "kind":r["kind"],"level":r["level"],"games":None,"wins":None} for r in self.replay.recorded_players]
        return self._snapshot["players"]

    def view_status(self):
        if self.replay:
            return f"本地只读回放 {self.replay.index}/{len(self.replay.frames)-1}：{self.replay.current.action_label}"
        return self._snapshot["status"]+f"\n网络座位：{('黑方','白方')[self.seat-1]} · 版本{self.revision}"

    def snapshot(self):
        if not self.replay:
            return self._snapshot
        # 复用服务端统一序列化方法，只提供显示所需的同名属性。
        return MatchPlatform.snapshot(self)

    def dispatch(self,command):
        from .commands import Command
        import shlex
        try:
            name,args = command.name,command.args
            if name == "register":
                return Reply(False,"网络账号请先在服务器本机注册，客户端登录不传密码明文")
            if name == "login":
                return self.login(*args)
            if name == "replay":
                loaded = RecordingStore().load(args[0],GameFactory())
                self.replay = ReplayController(loaded)
                return Reply(True,"进入客户端本地只读回放")
            if name == "replayclose":
                self.replay = None
                return Reply(True,"已退出本地回放")
            if name in ("next","prev","seek"):
                if not self.replay:
                    raise GameError("当前不在回放模式")
                index = args[0] if name == "seek" else self.replay.index+(1 if name == "next" else -1)
                return Reply(True,self.replay.seek(index))
            if self.replay:
                raise GameError("回放只读，请先退出回放")
            if name == "save":
                result = self.request({"op":"recording"})
                if result["ok"]:
                    store = RecordingStore()
                    loaded = store.decode(result["recording"],GameFactory())
                    store.save(loaded,args[0])
                    return Reply(True,"已将服务器录像保存到客户端本地文件")
                return Reply(False,result["message"])
            if name == "load":
                store = RecordingStore()
                loaded = store.load(args[0],GameFactory())
                result = self.request({"op":"import","revision":self.revision,"recording":store.document(loaded)})
                return Reply(result["ok"],result["message"])
            if name == "show":
                result = self.poll()
            else:
                text = shlex.join([name,*[str(x) for x in args]])
                result = self.request({"op":"command","text":text,"revision":self.revision})
            return Reply(result["ok"],result["message"])
        except (GameError,OSError) as exc:
            return Reply(False,str(exc))

    def close(self):
        try:
            self.stream.close()
        finally:
            self.socket.close()
