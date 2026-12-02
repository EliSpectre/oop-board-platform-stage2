"""第二阶段入口：本机CLI/GUI，或局域网服务器与两个客户端。"""
import argparse
from pathlib import Path
import sys


def main():
    parser = argparse.ArgumentParser(description="三棋种双人/AI对战平台 第二阶段")
    parser.add_argument("--ui", choices=["cli", "gui"], default="cli")
    parser.add_argument("--script",type=Path)
    parser.add_argument("--data-dir",type=Path,help="本地账户数据库目录，不进入Git")
    parser.add_argument("--server",action="store_true",help="启动网络权威服务器")
    parser.add_argument("--host",default="127.0.0.1")
    parser.add_argument("--port",type=int,default=8765)
    parser.add_argument("--connect",help="网络地址，例如127.0.0.1:8765")
    parser.add_argument("--seat",choices=["black","white"],default="black")
    parser.add_argument("--ready-file",type=Path,help=argparse.SUPPRESS)
    parser.add_argument("--ai-seed",type=int,default=None)
    args = parser.parse_args()
    from chess_platform.model import GameError
    service = None
    try:
        if args.server:
            from chess_platform.platform import MatchPlatform
            from chess_platform.network import GameTCPServer
            import json
            service = MatchPlatform(data_directory=args.data_dir,seed=args.ai_seed)
            with GameTCPServer((args.host,args.port),service) as server:
                host,port = server.server_address
                if args.ready_file:
                    args.ready_file.write_text(json.dumps({"host":host,"port":port}),encoding="utf-8")
                print(f"服务器已启动 {host}:{port}；Ctrl+C停止",flush=True)
                server.serve_forever(poll_interval=.1)
            return 0
        if args.connect:
            from chess_platform.network import RemotePlatform
            host,separator,port = args.connect.rpartition(":")
            if not separator or not host:
                raise GameError("--connect格式为主机:端口")
            service = RemotePlatform(host,int(port),args.seat)
        else:
            from chess_platform.platform import MatchPlatform
            service = MatchPlatform(data_directory=args.data_dir,seed=args.ai_seed)
        if args.ui == "gui":
            if args.script:
                parser.error("--script仅用于CLI")
            from chess_platform.gui_v2 import run_gui
            run_gui(service)
        else:
            from chess_platform.app_cli import ExtendedConsoleClient
            client = ExtendedConsoleClient(service)
            if args.script:
                with args.script.open(encoding="utf-8-sig") as source:
                    client.run(source)
            else:
                client.run()
        return 0
    except KeyboardInterrupt:
        print("\n已停止")
        return 0
    except (GameError,OSError,ValueError,RuntimeError,ImportError) as exc:
        print(f"启动或运行失败：{exc}",file=sys.stderr)
        return 1
    finally:
        if service:
            service.close()


if __name__ == "__main__":
    raise SystemExit(main())
