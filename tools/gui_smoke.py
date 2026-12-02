"""在应用自身事件循环中验证GUI控件、账户、AI、回放与布局边界。"""
import json
from pathlib import Path
import sys
import tempfile
import time
from types import SimpleNamespace
import tkinter as tk

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from chess_platform.accounts import AccountRepository
from chess_platform.gui_v2 import GraphicalClient
from chess_platform.platform import MatchPlatform


def run():
    (ROOT/"results").mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory() as directory:
        accounts = AccountRepository(Path(directory)/"accounts.sqlite",iterations=1000)
        platform = MatchPlatform(accounts=accounts,seed=7,ai_iterations=16)
        root = tk.Tk()
        app = GraphicalClient(root,platform)
        try:
            root.update()
            app.username.set("GuiBlack")
            app.password.set("GUI-Test-Only!")
            app.buttons["注册"].invoke()
            app.password.set("GUI-Test-Only!")
            app.buttons["登录"].invoke()
            assert platform.players[0].username == "GuiBlack"
            app.kind.set("黑白棋")
            app.size.set("8")
            app.buttons["新局"].invoke()
            app.auto_play = False
            root.update()
            size,left,top,step,reversi = app.geometry()
            app.click_board(SimpleNamespace(x=left+3.5*step,y=top+2.5*step))
            assert platform.session.position.at(3,4) == 1
            app.buttons["悔棋"].invoke()
            assert platform.session.position.board.count(0) == 60
            app.execute("play 3 4")
            file = Path(directory)/"recording.json"
            app.path.set(str(file))
            app.buttons["保存录像"].invoke()
            app.buttons["回放文件"].invoke()
            app.buttons["下一帧"].invoke()
            assert platform.replay.index == 1
            app.buttons["退出回放"].invoke()
            assert platform.replay is None
            app.execute("resign")
            app.white_mode.set("AI 2级")
            app.buttons["新局"].invoke()
            app.auto_play = False
            app.execute("play 3 4")
            app.buttons["AI一步"].invoke()
            deadline = time.monotonic()+10
            while app.ai_busy and time.monotonic() < deadline:
                root.update()
                time.sleep(.01)
            assert not app.ai_busy and platform.session.history_length == 2
            app.hints.set(False)
            app.refresh()
            assert not app.hint_label.cget("text")
            app.hints.set(True)
            app.refresh()
            root.update_idletasks()
            geometry = {}
            for name,widget in [("board",app.canvas),("status",app.status),("history",app.history),("hints",app.hint_label),("timeline",app.slider)]:
                box = {"x":widget.winfo_rootx()-root.winfo_rootx(),"y":widget.winfo_rooty()-root.winfo_rooty(),"width":widget.winfo_width(),"height":widget.winfo_height()}
                assert box["x"] >= 0 and box["y"] >= 0
                assert box["x"]+box["width"] <= root.winfo_width()+1,(name,box)
                assert box["y"]+box["height"] <= root.winfo_height()+1,(name,box)
                geometry[name] = box
            (ROOT/"results/gui_canvas.ps").write_text(app.canvas.postscript(colormode="color"),encoding="utf-8")
            result = {"status":"passed","python":sys.version.split()[0],"register_login_buttons":True,
                      "board_click_flip":True,"undo":True,"recording_buttons":True,"replay_navigation":True,
                      "ai_background_worker":True,"hint_toggle":True,"component_geometry":geometry,
                      "verification_method":"application-owned Tk event loop; not native desktop capture"}
            (ROOT/"results/gui_smoke.json").write_text(json.dumps(result,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
            print(json.dumps(result,ensure_ascii=False,indent=2))
        finally:
            if not app.closed:
                app.close()
            app.finish_workers()
            platform.close()


if __name__ == "__main__":
    run()
