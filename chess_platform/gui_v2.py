"""三棋种GUI：账户、AI、回放和网络代理共享相同的服务接口。"""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import queue
import tkinter as tk
from tkinter import ttk
from tkinter.scrolledtext import ScrolledText
from .commands import Command
from .commands_v2 import ExtendedCommandParser
from .model import GameError
from .platform import MatchPlatform
from .rules import GameFactory
from .views import GraphicalBuilder,InterfaceDirector


class GraphicalClient:
    def __init__(self,root,service=None):
        self.root,self.service = root,service or MatchPlatform()
        self.parser,self.rules = ExtendedCommandParser(),GameFactory()
        self.executor = ThreadPoolExecutor(max_workers=1,thread_name_prefix="chess-worker")
        self.messages = queue.Queue()
        self.ai_busy,self.poll_busy,self.closed = False,False,False
        self.auto_play,self.replay_play = False,False
        self._updating = False
        self.hints = tk.BooleanVar(value=True)
        self.root.title("棋类对战平台 · 连牛 2026214251 · 第二阶段")
        self.root.geometry("1280x880")
        self.root.minsize(1120,800)
        self.root.protocol("WM_DELETE_WINDOW",self.close)
        style = ttk.Style(root)
        style.theme_use("clam")
        style.configure("TFrame",background="#f5f3ed")
        style.configure("TLabel",background="#f5f3ed",font=("Microsoft YaHei",10))
        style.configure("TButton",font=("Microsoft YaHei",9),padding=(6,4))
        style.configure("TCheckbutton",background="#f5f3ed")
        self.shell = ttk.Frame(root,padding=14)
        self.shell.pack(fill="both",expand=True)
        self.shell.columnconfigure(0,weight=1)
        self.shell.columnconfigure(1,weight=0)
        self.shell.rowconfigure(2,weight=1)
        for part in InterfaceDirector().construct(GraphicalBuilder()).components:
            getattr(self,"build_"+part)()
        self.root.after(100,self.tick)
        self.refresh()
        self.log("选择棋种与双方控制器；账号请在开局前登录。")

    def build_header(self):
        ttk.Label(self.shell,text="棋类对战平台",font=("Microsoft YaHei",22,"bold")).grid(row=0,column=0,sticky="w")
        mode = "网络客户端" if getattr(self.service,"is_remote",False) else "本机双人 / 玩家-AI / AI-AI"
        ttk.Label(self.shell,text="第二阶段 · "+mode,foreground="#53666c").grid(row=0,column=1,sticky="e")

    def build_controls(self):
        bar = ttk.Frame(self.shell)
        bar.grid(row=1,column=0,columnspan=2,sticky="ew",pady=(9,10))
        self.kind,self.size = tk.StringVar(value="黑白棋"),tk.StringVar(value="8")
        self.black_mode,self.white_mode = tk.StringVar(value="人类"),tk.StringVar(value="人类")
        ttk.Combobox(bar,textvariable=self.kind,values=("五子棋","围棋","黑白棋"),state="readonly",width=7).pack(side="left",padx=(0,5))
        ttk.Spinbox(bar,from_=8,to=19,textvariable=self.size,width=3).pack(side="left",padx=(0,8))
        for label,variable in [("黑方",self.black_mode),("白方",self.white_mode)]:
            ttk.Label(bar,text=label).pack(side="left",padx=(3,3))
            ttk.Combobox(bar,textvariable=variable,values=("人类","AI 1级","AI 2级","AI 3级"),state="readonly",width=6).pack(side="left")
        self.buttons = {}
        for label,callback in [("新局",self.new_game),("重开",lambda:self.execute("restart")),
          ("悔棋",lambda:self.execute("undo")),("虚着",lambda:self.execute("pass")),
          ("认负",lambda:self.execute("resign")),("AI一步",self.ai_step),("AI连走/暂停",self.toggle_auto)]:
            button = ttk.Button(bar,text=label,command=callback)
            button.pack(side="left",padx=3)
            self.buttons[label] = button

    def build_board(self):
        self.canvas = tk.Canvas(self.shell,width=690,height=650,bg="#dcc394",highlightthickness=0)
        self.canvas.grid(row=2,column=0,sticky="nsew",padx=(0,14))
        self.canvas.bind("<Configure>",lambda event:self.draw_board())
        self.canvas.bind("<Button-1>",self.click_board)

    def build_status(self):
        self.side = ttk.Frame(self.shell,width=420)
        self.side.grid(row=2,column=1,sticky="nsew")
        self.side.columnconfigure(0,weight=1)
        self.side.rowconfigure(3,weight=1)
        self.status = ttk.Label(self.side,text="",wraplength=410,justify="left")
        self.status.grid(row=0,column=0,sticky="ew",pady=(0,6))
        auth = ttk.Frame(self.side)
        auth.grid(row=1,column=0,sticky="ew",pady=(0,7))
        auth.columnconfigure(1,weight=1)
        self.auth_seat = tk.StringVar(value="black")
        self.username,self.password = tk.StringVar(),tk.StringVar()
        ttk.Label(auth,text="账号座位").grid(row=0,column=0,sticky="w")
        ttk.Combobox(auth,textvariable=self.auth_seat,values=("black","white"),state="readonly",width=7).grid(row=0,column=1,sticky="w")
        ttk.Label(auth,text="用户名").grid(row=1,column=0,sticky="w")
        ttk.Entry(auth,textvariable=self.username).grid(row=1,column=1,sticky="ew",padx=(6,0))
        ttk.Label(auth,text="密码").grid(row=2,column=0,sticky="w")
        ttk.Entry(auth,textvariable=self.password,show="●").grid(row=2,column=1,sticky="ew",padx=(6,0))
        row = ttk.Frame(auth)
        row.grid(row=3,column=0,columnspan=2,sticky="ew",pady=(4,0))
        for label,name in [("注册","register"),("登录","login"),("退出账号","logout")]:
            button = ttk.Button(row,text=label,command=lambda op=name:self.auth(op))
            button.pack(side="left",fill="x",expand=True,padx=2)
            self.buttons[label] = button

    def build_history(self):
        ttk.Label(self.side,text="操作记录",font=("Microsoft YaHei",10,"bold")).grid(row=2,column=0,sticky="w")
        self.history = ScrolledText(self.side,width=43,height=6,font=("Microsoft YaHei",9),wrap="word",relief="flat",bg="#fffef9")
        self.history.grid(row=3,column=0,sticky="nsew",pady=(3,7))
        self.history.configure(state="disabled")
        default = Path(__file__).resolve().parents[1]/"local_saves/stage2.json"
        default.parent.mkdir(exist_ok=True)
        self.path = tk.StringVar(value=str(default))
        ttk.Entry(self.side,textvariable=self.path).grid(row=4,column=0,sticky="ew")
        files = ttk.Frame(self.side)
        files.grid(row=5,column=0,sticky="ew",pady=5)
        for label,name in [("保存录像","save"),("读取局面","load"),("回放文件","replay")]:
            button = ttk.Button(files,text=label,command=lambda op=name:self.file_command(op))
            button.pack(side="left",expand=True,fill="x",padx=2)
            self.buttons[label] = button
        playback = ttk.Frame(self.side)
        playback.grid(row=6,column=0,sticky="ew")
        for label,callback in [("上一帧",lambda:self.execute("prev")),("下一帧",lambda:self.execute("next")),
             ("播放/暂停",self.toggle_replay),("退出回放",lambda:self.execute("replayclose"))]:
            button = ttk.Button(playback,text=label,command=callback)
            button.pack(side="left",fill="x",expand=True,padx=1)
            self.buttons[label] = button
        self.frame_value = tk.DoubleVar(value=0)
        self.slider = ttk.Scale(self.side,from_=0,to=1,variable=self.frame_value,command=self.seek_frame,state="disabled")
        self.slider.grid(row=7,column=0,sticky="ew",pady=5)
        commandbar = ttk.Frame(self.side)
        commandbar.grid(row=8,column=0,sticky="ew")
        commandbar.columnconfigure(0,weight=1)
        self.command = ttk.Entry(commandbar)
        self.command.grid(row=0,column=0,sticky="ew",padx=(0,5))
        self.command.bind("<Return>",self.enter_command)
        ttk.Button(commandbar,text="执行",command=self.enter_command).grid(row=0,column=1)

    def build_hints(self):
        footer = ttk.Frame(self.shell)
        footer.grid(row=3,column=0,columnspan=2,sticky="ew",pady=(8,0))
        ttk.Checkbutton(footer,text="操作提示",variable=self.hints,command=self.refresh).pack(side="left")
        self.hint_label = ttk.Label(footer,text="",wraplength=1100,foreground="#5d666b")
        self.hint_label.pack(side="left",fill="x",expand=True,padx=(8,0))
        self.message = tk.StringVar(value="准备就绪")
        ttk.Label(self.shell,textvariable=self.message,wraplength=1220,foreground="#1b5d4f").grid(row=4,column=0,columnspan=2,sticky="ew",pady=(5,0))

    def log(self,message):
        self.message.set(message)
        self.history.configure(state="normal")
        self.history.insert("end",message+"\n")
        self.history.see("end")
        self.history.configure(state="disabled")

    def send(self,command):
        reply = self.service.dispatch(command)
        self.log(("成功：" if reply.ok else "错误：")+reply.message)
        self.refresh()
        return reply

    def execute(self,text):
        try:
            command = self.parser.parse(text)
            if command.name == "quit":
                self.close()
                return
            if command.name == "hints":
                self.hints.set(command.args[0] == "on")
                self.refresh()
                return
            if command.name in ("undo","replay","replayclose"):
                self.auto_play = False
            if command.name == "show":
                if hasattr(self.service,"poll"):
                    self.service.poll()
                self.refresh()
                return
            if command.name == "help":
                from .commands_v2 import extended_help
                self.log(extended_help())
                return
            if command.name in ("register","login"):
                self.log("请使用独立的账户输入框，密码不会写入操作记录")
                return
            self.send(command)
        except GameError as exc:
            self.log("错误："+str(exc))

    def new_game(self):
        if self.ai_busy:
            self.log("AI正在计算，请稍候或暂停连走")
            return
        for seat,value in [("black",self.black_mode.get()),("white",self.white_mode.get())]:
            command = Command("player",(seat,"human")) if value == "人类" else Command("player",(seat,"ai",int(value.split()[1][0])))
            if getattr(self.service,"is_remote",False) and self.service.seat != (1 if seat == "black" else 2):
                continue
            reply = self.service.dispatch(command)
            if not reply.ok:
                self.log("错误："+reply.message)
                return
        kind = {"五子棋":"gomoku","围棋":"go","黑白棋":"reversi"}[self.kind.get()]
        try:
            reply = self.send(Command("new",(kind,int(self.size.get()))))
            self.auto_play = reply.ok and any(p["kind"] == "ai" for p in self.service.player_info())
        except ValueError:
            self.log("错误：棋盘大小必须为整数")

    def auth(self,name):
        seat,user,password = self.auth_seat.get(),self.username.get(),self.password.get()
        self.password.set("")
        args = (user,password) if name == "register" else (seat,user,password) if name == "login" else (seat,)
        self.send(Command(name,args))

    def file_command(self,name):
        self.auto_play = False
        reply = self.send(Command(name,(self.path.get(),)))
        if reply.ok and name == "load" and self.service.session:
            self.kind.set(self.service.session.config.title)
            self.size.set(str(self.service.session.config.size))

    def enter_command(self,event=None):
        line = self.command.get()
        self.command.delete(0,"end")
        self.execute(line)

    def seek_frame(self,value):
        if self._updating or not self.service.replay:
            return
        self.send(Command("seek",(round(float(value)),)))

    def toggle_replay(self):
        self.replay_play = not self.replay_play

    def toggle_auto(self):
        self.auto_play = not self.auto_play
        self.log("AI自动连走已"+("开启" if self.auto_play else "暂停"))

    def ai_step(self):
        if self.ai_busy or self.closed:
            return
        self.ai_busy = True
        def work():
            try:
                reply = self.service.dispatch(Command("step"))
                self.messages.put(("ai",reply))
            except Exception as exc:
                from .service import Reply
                self.messages.put(("ai",Reply(False,"AI计算失败："+str(exc))))
        self.executor.submit(work)

    def tick(self):
        if self.closed:
            return
        while not self.messages.empty():
            kind,result = self.messages.get()
            if kind == "ai":
                self.ai_busy = False
                self.log(("成功：" if result.ok else "错误：")+result.message)
                if not result.ok:
                    self.auto_play = False
            else:
                self.poll_busy = False
                if isinstance(result,Exception):
                    self.log("同步失败："+str(result))
                    self.auto_play = False
        if getattr(self.service,"is_remote",False) and not self.poll_busy and not self.ai_busy:
            self.poll_busy = True
            def poll():
                try:
                    self.service.poll()
                    self.messages.put(("poll",True))
                except Exception as exc:
                    self.messages.put(("poll",exc))
            self.executor.submit(poll)
        if self.replay_play and self.service.replay:
            replay = self.service.replay
            if replay.index < len(replay.frames)-1:
                self.service.dispatch(Command("next"))
            else:
                self.replay_play = False
        game = self.service.display_session
        if self.auto_play and not self.ai_busy and not self.service.replay and game and not game.position.outcome:
            if self.service.player_info()[game.position.turn-1]["kind"] == "ai":
                if not getattr(self.service,"is_remote",False) or self.service.seat == 1:
                    self.ai_step()
        self.refresh()
        self.root.after(300,self.tick)

    def refresh(self):
        self.status.configure(text=self.service.view_status())
        self.hint_label.configure(text="点击棋盘落子；黑白棋绿色点为合法落点。三级MCTS限8路黑白棋；回放只读，账户需开局前登录。" if self.hints.get() else "")
        self._updating = True
        if self.service.replay:
            self.slider.configure(state="normal",to=max(1,len(self.service.replay.frames)-1))
            self.frame_value.set(self.service.replay.index)
        else:
            self.slider.configure(state="disabled")
        self._updating = False
        self.draw_board()

    def geometry(self):
        game = self.service.display_session
        size = game.config.size if game else 8
        reversi = game is None or game.config.kind == "reversi"
        width,height = max(self.canvas.winfo_width(),200),max(self.canvas.winfo_height(),200)
        side = min(width,height)-120
        return size,(width-side)/2,(height-side)/2,side/(size if reversi else size-1),reversi

    def draw_board(self):
        self.canvas.delete("all")
        size,left,top,step,reversi = self.geometry()
        self.canvas.configure(bg="#3f8265" if reversi else "#dcc394")
        side = step*(size if reversi else size-1)
        grid = "#285d45" if reversi else "#705633"
        for i in range(size+1 if reversi else size):
            x,y = left+i*step,top+i*step
            self.canvas.create_line(left,y,left+side,y,fill=grid)
            self.canvas.create_line(x,top,x,top+side,fill=grid)
        radius = min(step*.4,29)
        for i in range(size):
            offset = .5 if reversi else 0
            self.canvas.create_text(left+(i+offset)*step,top-radius-20,text=str(i+1),font=("Consolas",10),fill="#fff8e8" if reversi else "#51422d")
            self.canvas.create_text(left-radius-22,top+(i+offset)*step,text=str(i+1),font=("Consolas",10),fill="#fff8e8" if reversi else "#51422d")
        game = self.service.display_session
        if not game:
            self.canvas.create_text(left+side/2,top+side/2,text="选择棋种与玩家，开始新局",font=("Microsoft YaHei",18,"bold"),fill="#fff8e8")
            return
        p = game.position
        if reversi and self.hints.get() and not p.outcome:
            for index in self.rules.rules_for("reversi").legal_indices(p):
                row,col = divmod(index,size)
                x,y = left+(col+.5)*step,top+(row+.5)*step
                self.canvas.create_oval(x-4,y-4,x+4,y+4,fill="#a5d7a7",outline="")
        for index,value in enumerate(p.board):
            if not value:
                continue
            row,col = divmod(index,size)
            offset = .5 if reversi else 0
            x,y = left+(col+offset)*step,top+(row+offset)*step
            self.canvas.create_oval(x-radius+2,y-radius+3,x+radius+2,y+radius+3,fill="#326a50" if reversi else "#ac9168",outline="")
            self.canvas.create_oval(x-radius,y-radius,x+radius,y+radius,fill="#20272d" if value == 1 else "#fffdf5",outline="#11151a" if value == 1 else "#a7aaa2",width=1)
            if p.last_move == (row+1,col+1):
                self.canvas.create_oval(x-3,y-3,x+3,y+3,fill="#ee9950",outline="")

    def click_board(self,event):
        game = self.service.display_session
        if not game:
            self.log("错误：尚未开始游戏")
            return
        if self.ai_busy:
            self.log("AI正在计算，请稍候")
            return
        size,left,top,step,reversi = self.geometry()
        if reversi:
            row,col = int((event.y-top)//step),int((event.x-left)//step)
        else:
            row,col = round((event.y-top)/step),round((event.x-left)/step)
        if not (0 <= row < size and 0 <= col < size):
            self.log("错误：请点击棋盘以内")
            return
        self.execute(f"play {row+1} {col+1}")

    def close(self):
        self.closed = True
        self.auto_play = False
        self.root.destroy()

    def finish_workers(self):
        self.executor.shutdown(wait=True,cancel_futures=True)


def run_gui(service=None):
    try:
        root = tk.Tk()
    except tk.TclError as exc:
        raise RuntimeError("GUI需要带完整Tcl/Tk的Python；也可使用--ui cli") from exc
    app = GraphicalClient(root,service)
    try:
        root.mainloop()
    finally:
        app.finish_workers()
        if service is None:
            app.service.close()
