"""启动一个服务器和两个独立客户端进程，核对真实网络同步与文件录像。"""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parents[1]
ENV = dict(os.environ,PYTHONIOENCODING="utf-8",PYTHONDONTWRITEBYTECODE="1")


def run():
    (ROOT/"results").mkdir(exist_ok=True)
    (ROOT/"samples/network").mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory() as directory:
        work = Path(directory)
        server = subprocess.Popen([sys.executable,"-B",str(ROOT/"main.py"),"--server","--port","0",
            "--ready-file",str(work/"server.json"),"--data-dir",str(work/"data")],cwd=ROOT,env=ENV,stdout=subprocess.PIPE,stderr=subprocess.PIPE)
        clients = []
        try:
            deadline = time.monotonic()+15
            while not (work/"server.json").exists():
                if server.poll() is not None:
                    raise RuntimeError(server.communicate()[1].decode("utf-8",errors="replace"))
                if time.monotonic() > deadline:
                    raise TimeoutError("server not ready")
                time.sleep(.02)
            port = json.loads((work/"server.json").read_text(encoding="utf-8"))["port"]
            for seat in ["black","white"]:
                clients.append(subprocess.Popen([sys.executable,"-B",str(ROOT/"tools/network_client_probe.py"),
                    "--port",str(port),"--seat",seat,"--work",str(work)],cwd=ROOT,env=ENV,stdout=subprocess.PIPE,stderr=subprocess.PIPE))
            outputs = []
            for client in clients:
                out,error = client.communicate(timeout=30)
                assert client.returncode == 0,error.decode("utf-8",errors="replace")
                outputs.append(out.decode("utf-8"))
            black = json.loads((work/"black_result.json").read_text(encoding="utf-8"))
            white = json.loads((work/"white_result.json").read_text(encoding="utf-8"))
            assert black["process_id"] != white["process_id"] != server.pid
            assert black["board_sha256"] == white["board_sha256"]
            assert black["final_state"] == white["final_state"]
            for seat in ["black","white"]:
                shutil.copy2(work/(seat+"_recording.json"),ROOT/"samples/network"/(seat+"_recording.json"))
            result = {"status":"passed","transport":"real TCP on 127.0.0.1","server_process_id":server.pid,
                      "client_process_ids":[black["process_id"],white["process_id"]],"same_final_state":True,
                      "board_sha256":black["board_sha256"],"black":black,"white":white}
            (ROOT/"results/network_processes.json").write_text(json.dumps(result,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
            (ROOT/"results/network_console.txt").write_text("".join(outputs),encoding="utf-8")
            print(json.dumps({k:v for k,v in result.items() if k not in ("black","white")},ensure_ascii=False,indent=2))
        finally:
            for client in clients:
                if client.poll() is None:
                    client.terminate()
                    client.wait(timeout=5)
            server.terminate()
            server.wait(timeout=5)
            if server.stdout:
                server.stdout.close()
            if server.stderr:
                server.stderr.close()


if __name__ == "__main__":
    run()
