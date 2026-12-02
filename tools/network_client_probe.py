"""两个独立客户端进程使用的协调验收入口，只连接真实TCP服务器。"""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from chess_platform.commands import Command
from chess_platform.network import RemotePlatform


def wait_file(path):
    deadline = time.monotonic()+20
    while not path.exists():
        if time.monotonic() > deadline:
            raise TimeoutError(path.name)
        time.sleep(.02)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--port",type=int,required=True)
    parser.add_argument("--seat",choices=["black","white"],required=True)
    parser.add_argument("--work",type=Path,required=True)
    args = parser.parse_args()
    work,trace = args.work,[]
    client = RemotePlatform("127.0.0.1",args.port,args.seat)
    def execute(text,command):
        client.poll()
        reply = client.dispatch(command)
        assert reply.ok,reply.message
        trace.append({"command":text,"feedback":reply.message,"revision":client.revision,"state":client.snapshot()})
    try:
        (work/(args.seat+".ready")).write_text("ready",encoding="ascii")
        wait_file(work/"black.ready")
        wait_file(work/"white.ready")
        if args.seat == "black":
            execute("new reversi 8",Command("new",("reversi",8)))
            (work/"started").write_text("ready",encoding="ascii")
            execute("play 3 4",Command("play",(3,4)))
            (work/"black_moved").write_text("ready",encoding="ascii")
            wait_file(work/"white_moved")
            execute("resign",Command("resign"))
            (work/"finished").write_text("ready",encoding="ascii")
        else:
            wait_file(work/"started")
            wait_file(work/"black_moved")
            execute("play 3 3",Command("play",(3,3)))
            (work/"white_moved").write_text("ready",encoding="ascii")
            wait_file(work/"finished")
        client.poll()
        state = client.snapshot()
        assert state["session"]["position"]["outcome"]["winner"] == 2
        execute("save local_recording.json",Command("save",(str(work/(args.seat+"_recording.json")),)))
        board = bytes(state["session"]["position"]["board"])
        result = {"seat":args.seat,"process_id":__import__("os").getpid(),"revision":client.revision,
                  "board_sha256":sha256(board).hexdigest(),"final_state":state,"trace":trace}
        (work/(args.seat+"_result.json")).write_text(json.dumps(result,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
        print(f"{args.seat} process synchronized revision={client.revision}, winner=white",flush=True)
    finally:
        client.close()


if __name__ == "__main__":
    main()
