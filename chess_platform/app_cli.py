"""第二阶段控制台：扩展既有客户端，密码不写入命令字符串或操作记录。"""
import getpass
import sys
from .cli import ConsoleClient
from .commands import Command
from .commands_v2 import ExtendedCommandParser,extended_help
from .model import GameError
from .platform import MatchPlatform
from .views import board_text


class ExtendedConsoleClient(ConsoleClient):
    def __init__(self,service=None):
        super().__init__(service or MatchPlatform())
        self.parser = ExtendedCommandParser()

    def render(self):
        parts = []
        for component in self.view.plan.components:
            if component == "header":
                parts.append("棋类对战平台第二阶段 | 五子棋 / 围棋 / 黑白棋 | X黑 O白 .空")
            elif component == "board":
                parts.append(board_text(self.service.display_session))
            elif component == "status":
                parts.append(self.service.view_status())
            elif component == "hints" and self.hints:
                parts.append(extended_help())
        return "\n".join(part for part in parts if part)

    def handle(self,line,secret=None):
        try:
            command = self.parser.parse(line)
            if command.name == "help":
                return extended_help(),True
            if command.name in ("quit","hints"):
                return super().handle(line)
            if command.name == "show":
                if hasattr(self.service,"poll"):
                    self.service.poll()
                return "已显示当前局面",True
            if command.name in ("register","login"):
                if secret is None:
                    return "错误：该操作需要单独输入密码",True
                command = Command(command.name,command.args+(secret,))
            reply = self.service.dispatch(command)
            message = ("成功：" if reply.ok else "错误：")+reply.message
            if reply.ok and command.name in ("new","restart","play") and not getattr(self.service,"is_remote",False):
                if sum(p.is_ai for p in self.service.players) == 1:
                    message += "\n"+self.service.auto()
            return message,True
        except GameError as exc:
            return "错误："+str(exc),True

    def run(self,source=sys.stdin,out=sys.stdout):
        print(self.render(),file=out)
        while True:
            print("chess2> ",end="",file=out,flush=True)
            line = source.readline()
            if not line:
                print("输入结束",file=out)
                break
            secret = None
            try:
                command = self.parser.parse(line)
                if command.name in ("register","login"):
                    if hasattr(source,"isatty") and source.isatty():
                        secret = getpass.getpass("密码（不回显）：")
                    else:
                        secret = source.readline().rstrip("\r\n")
                    print("密码已读取（隐藏）",file=out)
            except GameError:
                pass
            message,keep = self.handle(line,secret)
            secret = None
            print(message,file=out)
            if not keep:
                break
            print(self.render(),file=out)
