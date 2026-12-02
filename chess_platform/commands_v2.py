"""扩展第一阶段命令语法，密码由客户端单独读取，不进入文本指令。"""
import shlex
from .commands import Command,CommandParser,help_text
from .model import GameError
from .platform import seat_number


class ExtendedCommandParser(CommandParser):
    def parse(self,line):
        try:
            parts = shlex.split(line)
        except ValueError:
            raise GameError("引号未闭合") from None
        if not parts:
            return super().parse(line)
        name,args = parts[0].lower(),parts[1:]
        if name == "player" and len(args) in (2,3):
            seat_number(args[0])
            if args[1] == "human" and len(args) == 2:
                return Command(name,tuple(args))
            if args[1] == "ai" and len(args) == 3:
                try:
                    return Command(name,(args[0],args[1],int(args[2])))
                except ValueError:
                    raise GameError("AI级别必须为1、2或3") from None
        if name == "register" and len(args) == 1:
            return Command(name,tuple(args))
        if name == "login" and len(args) == 2:
            seat_number(args[0])
            return Command(name,tuple(args))
        if name in ("logout","recordings") and len(args) == 1:
            seat_number(args[0])
            return Command(name,tuple(args))
        if name == "replay" and len(args) == 1:
            return Command(name,tuple(args))
        if name in ("step","auto","seek") and ((name == "auto" and len(args) == 1) or (name == "seek" and len(args) == 1)):
            try:
                return Command(name,(int(args[0]),))
            except ValueError:
                raise GameError("参数必须为整数") from None
        if name in ("step","auto","next","prev","replayclose","stats") and not args:
            return Command(name)
        return super().parse(line)


def extended_help():
    return help_text()+"\n"+(
        "第二阶段：new reversi 8（黑白棋）\n"
        "player black|white human|ai 级别  设置双方；human不带级别\n"
        "step / auto [最多步数]  AI下一步 / 连续AI行棋；三级MCTS限8路黑白棋\n"
        "register 用户名 / login black|white 用户名  随后单独输入密码\n"
        "logout black|white / stats / recordings black|white  身份、战绩和录像\n"
        "replay 文件 / next / prev / seek 帧号 / replayclose  只读回放")
