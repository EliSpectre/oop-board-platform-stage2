"""两套真实Tk界面连接权威服务器，测试鼠标回调和账户同步。"""
import json
from pathlib import Path
import sys
import tempfile
import threading
from types import SimpleNamespace
import tkinter as tk

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from chess_platform.accounts import AccountRepository
from chess_platform.gui_v2 import GraphicalClient
from chess_platform.network import GameTCPServer,RemotePlatform
from chess_platform.platform import MatchPlatform


def run():
    with tempfile.TemporaryDirectory() as directory:
        accounts = AccountRepository(Path(directory)/"accounts.sqlite",iterations=1000)
        accounts.register("NetBlack","GUI-Network-Only!")
        accounts.register("NetWhite","GUI-Network-Only!")
        platform = MatchPlatform(accounts=accounts,seed=1)
        server = GameTCPServer(("127.0.0.1",0),platform)
        thread = threading.Thread(target=server.serve_forever,kwargs={"poll_interval":.01},daemon=True)
        thread.start()
        roots,apps,clients = [],[],[]
        try:
            for seat,name in [("black","NetBlack"),("white","NetWhite")]:
                remote = RemotePlatform(*server.server_address,seat)
                clients.append(remote)
                root = tk.Tk()
                roots.append(root)
                app = GraphicalClient(root,remote)
                apps.append(app)
                app.auth_seat.set(seat)
                app.username.set(name)
                app.password.set("GUI-Network-Only!")
                app.buttons["登录"].invoke()
                root.update_idletasks()
            black,white = apps
            black.service.poll()
            black.buttons["新局"].invoke()
            black.auto_play = False
            assert platform.session.config.kind == "reversi"
            for app,row,col in [(black,3,4),(white,3,3)]:
                app.service.poll()
                app.refresh()
                app.root.update_idletasks()
                size,left,top,step,_ = app.geometry()
                app.click_board(SimpleNamespace(x=left+(col-.5)*step,y=top+(row-.5)*step))
            black.service.poll()
            white.service.poll()
            assert black.service.session.position == white.service.session.position
            assert platform.session.history_length == 2
            assert black.service.player_info()[0]["label"] == "NetBlack"
            result = {"status":"passed","two_tk_clients":True,"challenge_login_buttons":True,
                      "mouse_callbacks_over_tcp":True,"same_board_after_each_side_moved":True,
                      "effective_moves":platform.session.history_length,
                      "verification_method":"application-owned GUI callbacks over real TCP"}
            (ROOT/"results/gui_network_smoke.json").write_text(json.dumps(result,indent=2)+"\n",encoding="utf-8")
            print(json.dumps(result,indent=2))
        finally:
            for app in apps:
                if not app.closed:
                    app.close()
                app.finish_workers()
            for client in clients:
                client.close()
            server.shutdown()
            server.server_close()
            thread.join(timeout=2)
            platform.close()


if __name__ == "__main__":
    run()
