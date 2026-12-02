"""执行真实验收流程，导出脱敏指令、完整局面和账户战绩，供报告/视频复用。"""
from pathlib import Path
import json
import os
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from chess_platform.app_cli import ExtendedConsoleClient
from chess_platform.platform import MatchPlatform

# 仅用于脚本创建的合成演示账号，不是任何真实账户的密码。
DEMO_PASSWORD = "Demo-Only-2026!"


def chapters():
    return [
      {"title":"账户登录与黑白棋规则","note":"两个合成演示账号开局前登录；合法夹击翻转，非法落点不改变状态。","dwell":2,
       "speech":"第二阶段在原平台上增加黑白棋、三级人工智能、账号战绩和录像回放。首先用两个演示账号登录。密码独立输入，不出现在操作记录中。黑白棋开局有四枚棋子，只有能够夹住对方棋子的落点才合法，落子后会翻转所有被夹住的棋子。认负后，双方对局次数和获胜方的胜场立即更新。"},
      {"title":"录像保存、逐帧回放与重复计分保护","note":"保存时关联双方账号；回放只读，逐帧前后移动不会改变真实棋局或战绩。","dwell":2,
       "speech":"保存文件同时保留局面、全部动作和账号关联。回放从初始状态开始，可以向前、向后或直接跳到指定一帧。在回放模式中，落子等修改操作被拒绝。退出回放后，原来的真实对局仍保持不变。读取已经结束的录像不会重复增加战绩。"},
      {"title":"玩家对AI与自动应答","note":"统一玩家接口：账号玩家、游客和AI以同样的方式参与对局。","dwell":3,
       "speech":"把白方设置为二级人工智能后，黑方玩家输入一次落子，系统就会自动执行白方的应答。游客、登录玩家和不同级别的人工智能共用同一组对局接口，规则并没有写在按钮或者客户端里。"},
      {"title":"AI对AI整局自动对战","note":"一级随机合法落子；二级使用位置和机动性评分。以下每一步均由后端验证。","dwell":.15,
       "speech":"接下来让二级和一级人工智能自动完成一整局。一级从合法位置中随机选择，二级考虑角和机动性等评分。黑白棋在对手无合法棋步时自动让其弃权；双方都无法继续时，按最后的黑白棋子数判定胜负。"},
      {"title":"附加题 三级MCTS与强度验证","note":"8路黑白棋：UCT选择、扩展、模拟、回传；每步320轮，小残局精确搜索。","dwell":3,
       "speech":"三级实现了真正的蒙特卡洛树搜索，包括选择、扩展、随机模拟和结果回传，每步进行三百二十轮搜索，小残局使用精确搜索。在固定种子并交换先后手的完整测试中，二级对一级三十二局赢二十八局，三级对二级三十二局赢三十一局，所有胜负和棋谱均已保存。这里也展示三级与玩家对弈时的实际应答。"},
      {"title":"第一阶段功能继续可用","note":"五子棋自动五连；围棋提子、禁入点、劫争、虚着和面积计分继续保留。","dwell":.7,
       "speech":"原有功能没有被破坏。五子棋仍能判断横竖和斜线五连及满盘平局。围棋仍然支持提子、禁入点和全局同形禁着；双方连续虚着后按面积计分。第一阶段的五十七项测试被原样保留，并与第二阶段测试一起通过。"},
      {"title":"附加题 两个独立客户端网络对战","note":"真实TCP：一台权威服务器和两个独立客户端进程，双方选座、交替行棋并同步。","dwell":4,
       "speech":"网络附加题使用一个权威服务器和两个独立客户端。双方分别选择黑白座位，服务器校验回合和局面版本，再同步给双方。下面这些画面来自真实进程测试的状态记录。双方最后的棋盘哈希完全相同。网络登录采用一次性挑战证明，密码明文不会传入协议。"},
      {"title":"验证结果与交付材料","note":"源码、115项测试、完整设计文档与本地视频已准备；视频由本人上传清华网盘。","dwell":3,
       "speech":"程序在两种Python版本上通过一百一十五项测试，还完成了本机图形界面、两个网络图形客户端和跨进程同步检查。设计文档包含类图、模式选用和真实测试输入输出。第二阶段源码保留第一阶段的提交历史。演示视频已经在本地生成，由本人上传清华网盘后补填文档链接。"},
    ]


def run():
    os.chdir(ROOT)
    for name in ["results","samples/recordings","media"]:
        (ROOT/name).mkdir(parents=True,exist_ok=True)
    script = chapters()
    events,output = [],[]
    benchmark = json.loads((ROOT/"results/ai_benchmark.json").read_text(encoding="utf-8"))
    with tempfile.TemporaryDirectory() as directory:
        platform = MatchPlatform(data_directory=directory,seed=24,ai_iterations=320)
        client = ExtendedConsoleClient(platform)
        def emit(chapter,command,secret=False,extra=None):
            before = platform.snapshot()
            message,_ = client.handle(command,DEMO_PASSWORD if secret else None)
            state = platform.snapshot()
            if message.startswith("错误："):
                assert before == state,(command,message)
            event = {"chapter":chapter,"command":command,"secret_input":bool(secret),"feedback":message,
                     "ok":not message.startswith("错误："),"state":state,"source":"local-client",
                     "hints":client.hints}
            if extra:
                event.update(extra)
            if any(p.level == 3 for p in platform.players):
                event["ai_search"] = [getattr(p.controller.strategy,"last_search",{}) for p in platform.players if p.is_ai and p.level == 3]
            events.append(json.loads(json.dumps(event,ensure_ascii=False)))
            output.extend([f"[{script[chapter]['title']}] {command}"+(" [密码已隐藏]" if secret else ""),message,client.render(),""])
        try:
            for command in ["register demo_black","register demo_white","login black demo_black","login white demo_white"]:
                emit(0,command,True)
            for command in ["hints off","new reversi 8","play 1 1","play 3 4","play 3 3","resign"]:
                emit(0,command)
            for command in ['save "samples/recordings/pvp.json"','replay "samples/recordings/pvp.json"',"next","prev","seek 3","play 4 3","replayclose",'load "samples/recordings/pvp.json"']:
                emit(1,command)
            for command in ["logout white","player white ai 2","new reversi 8","play 3 4","resign"]:
                emit(2,command)
            for command in ["player black ai 2","player white ai 1","new reversi 8"]:
                emit(3,command)
            while not platform.session.position.outcome:
                emit(3,"step")
            emit(3,'save "samples/recordings/aiai.json"')
            for command in ["player black ai 3","player white human","new reversi 8"]:
                emit(4,command,extra={"benchmark_summary":benchmark["summary"]})
            for _ in range(2):
                index = platform.session.rules.legal_indices(platform.session.position)[0]
                emit(4,f"play {index//8+1} {index%8+1}",extra={"benchmark_summary":benchmark["summary"]})
            emit(4,'save "samples/recordings/mcts_human.json"')
            emit(4,"resign")
            for command in ["player black human","player white human","new gomoku 8",
                "play 3 1","play 8 1","play 3 2","play 8 3","play 3 3","play 8 5","play 3 4","play 8 7","play 3 5",
                "new go 9","play 1 2","play 2 2","play 2 1","play 1 3","play 3 2","play 3 3","play 8 8","play 2 4","play 2 3","play 2 2","play 1 1","pass","pass"]:
                emit(5,command)
            network = json.loads((ROOT/"results/network_processes.json").read_text(encoding="utf-8"))
            net_events = [(side,e) for side in ["black","white"] for e in network[side]["trace"] if not e["command"].startswith("save")]
            for side,e in sorted(net_events,key=lambda pair:pair[1]["revision"]):
                events.append({"chapter":6,"command":side+": "+e["command"],"feedback":e["feedback"],"ok":True,
                               "state":e["state"],"source":"independent-network-processes","secret_input":False,
                               "network_revision":e["revision"],"same_final_board_sha256":network["board_sha256"]})
            emit(7,"stats",extra={"benchmark_summary":benchmark["summary"],"unit_tests":115})
            assert all(DEMO_PASSWORD not in json.dumps(event,ensure_ascii=False) for event in events)
            result = {"status":"passed","commands":len(events),"local_commands":sum(e["source"] == "local-client" for e in events),
                      "network_commands":len(net_events),"invalid_rejections":sum(not e["ok"] for e in events),
                      "synthetic_accounts_only":True,"passwords_in_trace":False,"chapter_count":len(script)}
            (ROOT/"results/demo_trace.json").write_text(json.dumps(events,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
            (ROOT/"results/demo_output.txt").write_text("\n".join(output),encoding="utf-8")
            (ROOT/"results/demo_validation.json").write_text(json.dumps(result,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
            (ROOT/"media/demo_chapters.json").write_text(json.dumps(script,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
            print(json.dumps(result,ensure_ascii=False,indent=2))
        finally:
            platform.close()


if __name__ == "__main__":
    run()
