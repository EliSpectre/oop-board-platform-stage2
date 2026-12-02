"""从真实运行结果构建完整设计文档；正文输出不使用边框。仅文档构建需第三方库。"""
import argparse
import json
from pathlib import Path
import shutil
import subprocess
import unicodedata
from uml_draw import UML

ROOT = Path(__file__).resolve().parents[1]
DIAGRAMS = ROOT/'docs/diagrams'
SOURCE = ROOT/'docs/report_source'
BUILD = ROOT/'tools/build/report'


def diagrams():
    u = UML(DIAGRAMS,'domain_uml',1200,900)
    u.box(20,20,530,'MatchPlatform : GameService <<Facade>>',
          ['+ players: list[Player]; accounts: Repository','+ replay: ReplayController | None'],
          ['+ start() / restart() / act() / step()', '+ register() / login() / configure_player()', '+ save() / load() / snapshot()'])
    u.box(670,20,510,'GameSession <<Originator>>',
          ['+ config; rules; position','- _history; _events; _undo_counts'],
          ['+ execute(action)', '+ seen_boards() / summary()'])
    u.box(20,355,530,'AccountRepository <<Repository>>',
          ['- connection: SQLite; lock: RLock'],
          ['+ register() / authenticate() / get()', '+ record_result() / revoke_result()', '+ attach_recording() / recordings()'])
    u.box(670,355,510,'Position <<Memento, frozen>>',
          ['+ board: bytes; turn: Stone','+ passes; captures; last_move; outcome'],
          ['+ at(row,col) / changed(**values)'])
    u.box(20,650,530,'RecordingStore : JsonGameStore',[],
          ['+ document(session) / decode(data,factory)', '+ save(session,path) / load(path,factory)'])
    u.box(670,650,510,'GameFactory', ['- _rules: dict[str, GameRules]'],['+ rules_for(kind): GameRules'])
    u.line([(550,120),(670,120)],end='arrow'); u.text(610,100,'1 session',17,True)
    u.line([(280,198),(280,355)],end='arrow'); u.text(300,290,'owns',17)
    u.line([(925,174),(925,355)],end='arrow'); u.text(940,280,'current / history',17)
    u.line([(550,180),(595,180),(595,690),(550,690)],end='arrow')
    u.line([(550,160),(635,160),(635,700),(670,700)],end='arrow',dashed=True)
    u.text(600,863,'Domain changes and account bookkeeping are committed through one application facade.',20,True)
    u.save()

    u = UML(DIAGRAMS,'rules_uml',1200,590)
    u.box(330,15,540,'GameRules <<abstract Strategy>>',[],
          ['+ initial_position(size): Position', '+ apply(position,action,seen): Position'])
    for x,title,methods in [(20,'GomokuRules',['+ apply() / has_five()']),
                            (420,'GoRules',['+ place() / group_and_liberties()', '+ score() / has_legal_placement()']),
                            (820,'ReversiRules',['+ flips() / legal_indices()', '+ apply() / score()'])]:
        u.box(x,300,360,title,[],methods)
        u.line([(x+180,300),(x+180,240),(600,240)])
    u.line([(600,240),(600,133)],end='triangle')
    u.text(600,550,'GameSession applies the same interface; each strategy defines its own initial position.',20,True)
    u.save()

    u = UML(DIAGRAMS,'players_ai_uml',1200,860)
    u.box(20,20,500,'Player <<composition>>',
          ['+ controller: MoveController','+ account_id; username'],
          ['+ choose(session): Action', '+ label / is_ai / level / record()'])
    u.box(680,20,500,'MoveController <<abstract>>',[],['+ choose(session): Action'])
    u.line([(520,110),(680,110)],end='arrow'); u.text(600,85,'1',17,True)
    u.box(20,310,350,'HumanController',[],['+ choose(): waits for input'])
    u.box(420,310,350,'AIController',['+ strategy; level'],['+ choose(session): Action'])
    u.line([(195,310),(195,255),(930,255)])
    u.line([(595,310),(595,255)])
    u.line([(930,255),(930,114)],end='triangle')
    u.box(825,310,355,'AIStrategy <<abstract>>',[],['+ choose(session): Action'])
    u.line([(770,385),(825,385)],end='arrow')
    for x,title,method in [(20,'RandomAI',['+ legal_actions() / choose()']),
                           (420,'HeuristicAI',['+ choose(): positional score']),
                           (820,'MCTSAI',['+ choose(): UCT MCTS', '+ solve_endgame(): alpha-beta'])]:
        u.box(x,620,360,title,[],method)
    # The concrete implementation reuses RandomAI's legal-actions/random state.
    u.line([(420,667),(380,667)],end='triangle')
    u.line([(1000,620),(1000,560),(200,560),(200,620)],end='triangle')
    u.line([(200,620),(200,480),(1000,480),(1000,404)],end='triangle')
    u.text(600,832,'HeuristicAI and MCTSAI inherit RandomAI; clients use only choose(session).',19,True)
    u.save()

    u = UML(DIAGRAMS,'replay_uml',1200,650)
    u.box(20,20,510,'RecordingStore : JsonGameStore',[],
          ['+ document(): v2 envelope + v1 game', '+ decode(): schema + event validation', '+ load(): GameSession'])
    u.box(680,20,500,'ReplayController',
          ['+ frames: list[ReplayFrame]; index'],
          ['+ current: ReplayFrame', '+ seek(index): str'])
    u.box(680,350,500,'ReplayFrame <<frozen>>',
          ['+ config; position; undo_counts','+ history_length; action_label'],[])
    u.box(20,350,510,'GameSession', ['+ recorded_players; recording_id'],['+ execute(action): str'])
    u.line([(530,125),(680,125)],end='arrow',dashed=True); u.text(600,105,'loads',17,True)
    u.line([(930,150),(930,350)],end='arrow'); u.text(945,270,'1..*',17)
    u.line([(800,150),(800,290),(275,290),(275,350)],end='arrow',dashed=True)
    u.text(600,603,'Frames are reconstructed by replaying every successful action, including undo and resign.',20,True)
    u.save()

    u = UML(DIAGRAMS,'network_sequence',1200,710)
    for x,title in [(20,'CLI / GUI'),(330,'RemotePlatform'),(655,'NetworkRoom'),(985,'MatchPlatform')]:
        u.box(x,20,195,title,[],[])
        u.line([(x+98,105),(x+98,675)],dashed=True)
    messages = [(118,428,155,'dispatch(Command)'),(428,753,215,'JSON command + revision'),
                (753,1083,300,'seat / turn / CAS check; dispatch'),(1083,753,375,'Reply + full snapshot'),
                (753,428,445,'revision + state + feedback'),(428,118,505,'render snapshot'),
                (428,753,585,'other client: poll()'),(753,428,640,'same authoritative state')]
    for a,b,y,label in messages:
        u.line([(a,y),(b,y)],end='arrow'); u.text((a+b)/2,y-12,label,16,True)
    u.text(600,701,'TCP JSON protocol; server owns the only mutable match; replay and file paths stay client-local.',18,True)
    u.save()
    (DIAGRAMS/'classes.puml').write_text('''@startuml
class GameService
class MatchPlatform <<Facade>>
class GameSession <<Originator>>
class Position <<Memento>>
abstract class GameRules { + initial_position(size)\n + apply(position,action,seen) }
class GomokuRules
class GoRules
class ReversiRules
abstract class MoveController { + choose(session) }
class HumanController
class AIController
class Player
abstract class AIStrategy { + choose(session) }
class RandomAI
class HeuristicAI
class MCTSAI
class AccountRepository <<Repository>>
class JsonGameStore
class RecordingStore
class ReplayController
class ReplayFrame
class RemotePlatform <<Proxy>>
class NetworkRoom
class GameTCPServer
GameService <|-- MatchPlatform
GameRules <|-- GomokuRules
GameRules <|-- GoRules
GameRules <|-- ReversiRules
GameSession --> GameRules
GameSession --> Position
MatchPlatform --> GameSession
MatchPlatform --> AccountRepository
MatchPlatform --> Player
Player --> MoveController
MoveController <|-- HumanController
MoveController <|-- AIController
AIController --> AIStrategy
AIStrategy <|-- RandomAI
RandomAI <|-- HeuristicAI
RandomAI <|-- MCTSAI
JsonGameStore <|-- RecordingStore
MatchPlatform --> RecordingStore
MatchPlatform --> ReplayController
ReplayController --> ReplayFrame
GameTCPServer --> NetworkRoom
NetworkRoom --> MatchPlatform
RemotePlatform ..> NetworkRoom : TCP JSON
@enduml
''',encoding='utf-8')


def verb(text):
    rows = []
    for row in text.strip().splitlines():
        line,width = '',0
        for char in row:
            step = 2 if unicodedata.east_asian_width(char) in {'W','F'} else 1
            if width+step > 96:
                rows.append(line)
                line,width = '    ',4
            line += char
            width += step
        rows.append(line)
    return '\n\\begin{Verbatim}\n'+'\n'.join(rows)+'\n\\end{Verbatim}\n'


def page(title,subtitle,mark):
    return '\n\\newpage\n'+rf'\pdfbookmark[0]{{{title}}}{{{mark}}}'+'\n'+rf'\pagetitle{{{title}}}{{{subtitle}}}'+'\n'


def build(repository,xelatex,ghostscript):
    for directory in [DIAGRAMS,SOURCE,BUILD]:
        directory.mkdir(parents=True,exist_ok=True)
    diagrams()
    subprocess.run([str(ghostscript),'-dBATCH','-dNOPAUSE','-dEPSCrop','-sDEVICE=pdfwrite',
                    '-sOutputFile='+str(DIAGRAMS/'tk_board.pdf'),str(ROOT/'results/gui_canvas.ps')],check=True,capture_output=True)
    trace = json.loads((ROOT/'results/demo_trace.json').read_text(encoding='utf-8'))
    def excerpts(chapter,commands):
        return '\n'.join(e['command']+'\n'+e['feedback'] for e in trace if e['chapter'] == chapter and e['command'] in commands)
    preamble = r'''\documentclass[UTF8,fontset=windows,11pt,a4paper]{ctexart}
\usepackage{amsmath,unicode-math,geometry,booktabs,fancyhdr,graphicx,caption,fancyvrb,array,xcolor}
\usepackage[hidelinks]{hyperref}
\geometry{left=18mm,right=18mm,top=21mm,bottom=20mm,headheight=14pt,headsep=10pt,footskip=24pt}
\setmainfont{Times New Roman}
\setmonofont{Consolas}[Scale=MatchLowercase]
\setCJKmonofont{SimSun}
\setmathfont{Cambria Math}
\unimathsetup{math-style=ISO,bold-style=ISO}
\linespread{1.10}
\setlength{\parindent}{2em}\setlength{\parskip}{3pt}
\setlength{\emergencystretch}{1em}
\renewcommand{\arraystretch}{1.22}\setlength{\tabcolsep}{5pt}
\captionsetup{font=small,labelsep=quad,skip=6pt,justification=centering,hypcap=false}
\graphicspath{{../diagrams/}{../../media/}}
\pagestyle{fancy}\fancyhf{}
\fancyhead[L]{\fontsize{8.5}{11}\selectfont 面向对象程序设计 / 大作业第二阶段}
\fancyhead[R]{\fontsize{8.5}{11}\selectfont 连牛\quad 2026214251}
\fancyfoot[L]{\fontsize{8}{10}\selectfont 棋类对战平台\quad 完整设计文档}
\fancyfoot[R]{\fontsize{8}{10}\selectfont\thepage\,/\,\pageref*{lastpage}}
\renewcommand{\headrulewidth}{0.4pt}\renewcommand{\footrulewidth}{0.3pt}
\newcommand{\pagetitle}[2]{\noindent{\heiti\fontsize{17}{22}\selectfont #1}\par
 \vspace{3pt}\noindent{\small\color{gray}#2}\par\vspace{9pt}}
\newcommand{\subhead}[1]{\par\vspace{6pt}\noindent{\heiti\fontsize{11.5}{15}\selectfont #1}\par\vspace{3pt}}
\newcommand{\filename}[1]{\texttt{\detokenize{#1}}}
\newcommand{\illustration}[3]{\par\vspace{3pt}\begingroup\centering
 \includegraphics[width=\linewidth,height=#2,keepaspectratio]{#1}\par
 \captionof{figure}{#3}\endgroup\par\vspace{3pt}}
\newcolumntype{L}[1]{>{\raggedright\arraybackslash}p{#1}}
\hypersetup{pdftitle={棋类对战平台 第二阶段完整设计文档},pdfauthor={连牛 2026214251},
 pdfsubject={计算机技术 / 深计硕61班 / Python 3}}
\fvset{fontsize=\fontsize{9}{12}\selectfont,frame=none,xleftmargin=1em,framesep=0pt}
'''
    body = r'''\begin{document}
\pdfbookmark[0]{项目概况与提交链接}{overview}
\pagetitle{棋类对战平台}{面向对象程序设计大作业\quad 第二阶段完整设计文档}
\noindent 姓名：连牛\qquad 学号：2026214251\par
\noindent 专业：计算机技术\qquad 班级：深计硕61班\par
\noindent 完成日期：2026年12月2日\qquad 版本：2.0.0

\subhead{1.1\quad 完成内容}
本阶段在第一阶段五子棋与围棋平台上扩展黑白棋、玩家与AI组合对战、账号和战绩、完整录像与只读回放。保留原有命令行和Tk图形界面、8至19路尺寸、悔棋、认负、提示开关、存读档及第一阶段全部57项测试。

完成两个第二阶段附加题：三级AI使用真实UCT蒙特卡洛树搜索，并以精确残局搜索辅助；网络对战采用权威服务器，支持两个独立客户端选择黑白座位、交替操作和同步局面。图形界面继续支持鼠标行棋，AI计算在工作线程执行。

\subhead{1.2\quad 验证摘要与产物}
115项测试在CPython 3.12.14与3.9.1上全部通过。标准8路黑白棋的固定种子换色测试中，二级对一级28胜4负，三级对二级31胜1负，每组32局；全部合法棋步和结果保存在仓库。另有真实服务器和两个独立客户端进程测试，以及本机和双客户端Tk事件循环验收。

源码和历史提交见下方仓库。\filename{docs/}包含本文、LaTeX源和UML；\filename{results/}包含原始输出；\filename{samples/}含可读录像。本地视频为\filename{media/第二阶段演示.mp4}，时长3分59.5秒、1280×720、H.264/AAC，展示主要功能及两个附加题。

\subhead{1.3\quad 提交链接}
代码仓库单独建立，保留第一阶段历史和第二阶段新增提交。演示视频由本人上传清华网盘；下方视频栏为可编辑PDF表单，上传后填写真实地址及提取码，再另存为提交版。

\begin{Form}
\noindent 代码仓库（公开）\par\vspace{3pt}
\noindent\TextField[name=repositoryurl,multiline=true,width=\linewidth,height=28pt,charsize=10pt,borderwidth=0]{}\par\vspace{6pt}
\noindent 清华网盘视频链接：待本人上传后填写\par\vspace{3pt}
\noindent\TextField[name=videourl,multiline=true,width=\linewidth,height=24pt,charsize=9pt,borderwidth=0]{}\par
\noindent\textcolor{gray}{\rule{\linewidth}{0.3pt}}\par
\end{Form}

\subhead{1.4\quad 演示形式}
视频根据真实客户端、后端及独立TCP进程的逐条执行状态自动渲染，带中文通用离线配音、指令与反馈；不是人工桌面录屏。完整状态轨迹、配音稿和制作脚本随仓库提供，视频保留本地，由本人上传。
'''
    body += page('需求对应与设计原则','在第一阶段接口基础上扩展，统一对待人类与AI','requirements')
    body += r'''\subhead{2.1\quad 第二阶段功能对应}
{\small\noindent\begin{tabular}{L{4.1cm}L{7.6cm}L{3.6cm}}
\toprule 要求 & 实现位置与行为 & 验证\\\midrule
黑白棋及翻转 & \filename{ReversiRules}，八方向夹击，强制跳过无棋步一方 & 规则、随机局面对照\\
满盘或双方无棋步结束 & 按棋子数结算，不使用围棋贴目 & 满盘、未满终局、平局\\
玩家/AI、AI/AI & \filename{Player + MoveController}，统一\filename{choose()} & CLI自动应答、GUI工作线程\\
一级、二级AI & 合法随机与角、机动性等评分 & 固定换色32局\\
三级AI附加题 & \filename{MCTSAI}，UCT树搜索、精确残局 & 树节点与32局强度测试\\
账号注册与登录 & \filename{AccountRepository}，本地SQLite，双座位身份 & 持久化、密码、身份隔离\\
展示与更新战绩 & \filename{MatchPlatform}终局记账与撤销 & 一局一次、加载不补计\\
录像关联账号 & 录像元数据和账号录像关联表 & 关联查询、跨进程读取\\
每一步记录与回放 & v2录像、只读\filename{ReplayController} & 前进、后退、跳转、禁修改\\
网络附加题 & \filename{NetworkRoom + RemotePlatform}，TCP、版本校验 & 两独立客户端、双GUI\\
兼容第一阶段 & 保留旧棋规、会话、v1读取、建造者 & 原57项测试全部保留\\
源码、文档与视频 & 新仓库、本文、本地MP4 & 文件校验与独立重放\\
\bottomrule\end{tabular}}

\subhead{2.2\quad 面向对象原则}
单一职责：棋规处理合法性与胜负；会话管理局面、悔棋和事件；账号仓储处理密码及事务；录像类验证数据；客户端处理输入和显示。业务模块不依赖Tk，网络服务器也不包含棋盘绘制逻辑。

开闭与多态：会话仍通过\filename{GameRules.apply()}落子；增加\filename{initial_position()}使黑白棋可有四子开局。注册第三个策略并补充类型选项即可扩展，五子棋与围棋接口保持兼容。AI返回同样的\filename{Action}，也必须经过普通规则检查。

组合优先：游客、登录用户与AI共用\filename{Player}，身份信息与\filename{MoveController}分开组合，不为每个身份和级别重复继承。工厂和账号仓储可注入；测试替换存储和搜索预算而无需修改客户端。

\subhead{2.3\quad 采用的模式}
策略：三种棋规与三级AI；工厂：\filename{GameFactory}、\filename{AIFactory}；备忘录：不可变\filename{Position}及历史栈；门面：\filename{MatchPlatform}；建造者：保留界面指挥者和两种建造者；远程代理：\filename{RemotePlatform}。Repository是持久化组织方式。\filename{Command}仅为命令数据对象，执行由门面分派，不将它夸称为完整GoF命令对象。
'''
    body += page('领域类图与核心职责','会话聚合、不可变局面、账号及录像边界','domain')
    body += r'''\illustration{domain_uml.pdf}{12.1cm}{领域核心类；普通箭头为关联，虚线为依赖}
\subhead{3.1\quad 核心类与函数}
\filename{MatchPlatform}继承第一阶段\filename{GameService}，扩展双玩家、账号和回放。\filename{start()/restart()}建立新对局ID；\filename{act()}先执行规则，再按终局变化记账，数据库失败则恢复领域状态。\filename{step()}只请求当前AI选择动作；\filename{snapshot()}向两个客户端提供同一显示数据结构。

\filename{GameSession.execute()}是棋局变更入口，处理落子、虚着、认负、悔棋和历史。\filename{Position}为冻结值对象，棋盘使用不可变\filename{bytes}，同时保存回合、提子、连续虚着、最后落点和结果。\filename{GameConfig}限制类型与8至19路尺寸，\filename{Stone}统一空、黑、白。

\subhead{3.2\quad 失败隔离与资源开销}
规则在临时棋盘计算，通过全部检查后才返回新局面。非法输入不追加事件，也不改变行棋方、额度或战绩。存档先完整解码和重放才替换当前局。19路棋盘仅361字节；棋规对象在每个工厂中复用，避免为每个格点创建独立对象。
'''
    body += page('三种棋规与第一阶段兼容','增加黑白棋策略，复用动作、会话与存档机制','rules')
    body += r'''\illustration{rules_uml.pdf}{7.5cm}{三种棋规共享接口，各自决定初始局面、合法性和计分}
\subhead{4.1\quad 黑白棋}
标准8×8开局中央白黑交叉四子，黑先。以空落点为起点，分别沿八个方向寻找连续对方棋子；只有后面由己方棋子封闭的方向才加入翻转集合。至少一个方向可翻转才合法，一次翻转所有被夹住的棋子。边界检查防止横向跨行。

落子后先检查对方合法着法；对方无着而己方有着时，行棋方仍为己方并输出被迫弃权提示，不允许任意跳过合法回合。棋盘满或双方均无合法着法时，按黑、白棋子数判胜负，相等为平局。\filename{ReversiRules.score()}不附加围棋贴目。每次实际落子事件已经包含由规则推导出的自动跳过，无需伪造额外用户命令。

保留8至19路通用尺寸；非8路属于扩展玩法，奇数尺寸的开局四子位于整数中点左上起的2×2区域。三级AI及强度验证限定标准8路，其他尺寸可选人类与一、二级AI。

\subhead{4.2\quad 五子棋与围棋}
五子棋为无禁手自由规则。以最后落点为中心沿四个轴双向数子，五连及以上即胜；先判获胜再判满盘平局。五子棋不允许虚着。

围棋用四邻连通块计算气，试下后先提邻接无气敌块，再检查己方无气与全局同形。\filename{seen_boards()}只包含当前有效历史，悔棋撤销的未来局面不再限制。连续两次虚着或双方均无合法落点后按面积计分：棋子加单色边界空域，白贴7.5，提子不重复计分。

围棋不自动猜测死子。双方虚着表示接受盘面，有争议的死子需要在结束前继续提净；本项目采用面积、全局同形、禁自杀的明确课程配置，并非完整职业竞赛规则实现。

\subhead{4.3\quad 悔棋与重开}
每次成功动作前保存完整局面，悔棋恢复提子、回合、翻转、连续虚着及结果。请求悔棋的一方每局最多3次，撤销不返还额度；重开清空额度并生成新对局ID。保留包含悔棋在内的事件，因此保存再读取无法绕过次数限制。
'''
    body += page('统一玩家接口与AI策略','人类输入和自动落子共享同一后端','players')
    body += r'''\illustration{players_ai_uml.pdf}{11.4cm}{玩家与控制器组合，AI策略可替换；继承箭头对应真实代码关系}
\subhead{5.1\quad 玩家与控制器}
\filename{Player}保存控制器及可选账号身份。\filename{HumanController}等待用户输入；\filename{AIController.choose()}委托策略。游客显示“游客”，登录用户显示用户名及战绩，AI显示级别。身份和控制模式只允许在未开局或结束后修改，禁止同一账号占据双方。

\filename{MatchPlatform.step()}取得当前玩家动作后仍调用\filename{act()}，不会直接改棋盘。人类与AI对战时，CLI和GUI在合法人类动作后自动应答；AI对AI支持\filename{step}单步或\filename{auto}连续执行。人类命令不能代替AI回合落子。GUI可暂停自动执行，搜索任务经工作线程运行，Tk绘制留在主线程。

\subhead{5.2\quad 一、二级策略}
一级\filename{RandomAI}均匀随机选择合法落点。标准黑白棋二级\filename{HeuristicAI}比较试下后的角、双方合法着法数量及棋子差；非8路使用通用位置评分。五子棋二级优先完成五连、阻止对方立即五连，再考虑邻接和中心；围棋一、二级遵守提子、同形和虚着规则。课程要求的稳定强度比较集中于标准黑白棋。
'''
    body += page('附加题：三级蒙特卡洛树搜索','真实选择、扩展、模拟、回传，并结合精确残局','mcts')
    body += r'''\subhead{6.1\quad 树与状态}
\filename{MCTSAI}使用两个64位整数表示黑白棋，位移掩码避免横向跨行。\filename{SearchNode}保存状态、父节点、来自哪一步、未扩展动作、子节点、访问次数及根方累计收益。最终动作仍交给普通\filename{ReversiRules}执行，位棋盘不是绕过规则的第二条写入通道。

\subhead{6.2\quad 一次搜索迭代}
每次\filename{choose()}在当前状态建立根节点，默认320轮。选择时在已扩展节点使用
\[
 U(c)=s\,\frac{W_c}{N_c}+0.65\sqrt{\frac{\ln(N_p+1)}{N_c}},
 \qquad s=\begin{cases}1,&\text{当前节点为根方回合},\\-1,&\text{当前节点为对方回合}.\end{cases}
\]
其中收益统一从根方视角累计。依据实际行棋方决定正负，能够处理黑白棋强制跳过造成的连续同色回合，不能简单每层翻转符号。选择未尝试动作扩展一个子节点，随后执行最多8步带随机性的模拟。

模拟每步随机抽取至多三个合法候选，再依据角、机动性、前沿子和空角邻接风险选较好者。终局收益取胜、负、平的1、-1、0；未终局用\filename{tanh(evaluate/100)}给出有界估计。沿父链回传同一根方收益并增加访问数。最终选择访问数最多的根子节点，均值用于并列决策。

\subhead{6.3\quad 精确残局}
空位不超过9时，\filename{solve_endgame()}使用极大极小与alpha-beta搜索到终局，仍按当前回合选择最大或最小。置换表保存深度完整状态的精确值、下界或上界；复用时按标记收紧窗口，避免把剪枝界当作精确值。终局比较先按胜负，再按棋子差。该部分属于MCTS的残局辅助，文档和运行记录明确标注，不将其说成随机模拟。

\subhead{6.4\quad 正确性与可复现性}
测试把位棋盘合法着法及翻转与通用规则在随机合法局面上对照，覆盖边界与强制跳过；精确残局结果与朴素完整极大极小对照。搜索记录保留算法名、根访问数、子节点访问数和均值。随机状态可注入种子，正式强度测试在算法源文件冻结后执行，保存其SHA-256摘要。

\subhead{6.5\quad 能力范围}
平台限制三级用于标准8路黑白棋。没有使用外部模型、训练数据或在线API；有限预算的MCTS也会失误。实测胜率说明对本项目二级策略的提升，不代表职业棋力或对任意玩家的保证。UCT思路参考Kocsis与Szepesvári原论文，具体预算、估值和残局策略为本项目实现。
'''
    body += page('AI强度测试与原始棋谱','固定种子、双方换色、完整保留全部结果','benchmark')
    body += r'''\subhead{7.1\quad 实验协议}
使用标准8路黑白棋，种子10000至10015，每个种子分别让待测AI持黑和持白，各组32盘。一级和二级按相同合法规则行棋；三级320轮、模拟深度8、空位不超过9时精确搜索。达到真实终局后按棋子数结算，未截取中间估值作为胜负。

算法确定后先进行少量开发验证，再执行本页固定种子的正式批次；两者文件分开，不混算，不挑选获胜棋谱。正式64局全部记录种子、级别、先后手、完整动作、黑白棋子数、胜负及耗时。

\subhead{7.2\quad 实际结果}
{\noindent\begin{tabular}{L{4.0cm}L{1.2cm}L{2.7cm}L{2.1cm}L{4.5cm}}
\toprule 对局 & 盘数 & 胜/平/负 & 胜率 & Wilson 95\%区间\\\midrule
二级 对 一级 & 32 & 28 / 0 / 4 & 87.50\% & 71.93\%--95.03\%\\
三级 对 二级 & 32 & 31 / 0 / 1 & 96.875\% & 84.26\%--99.45\%\\
\bottomrule\end{tabular}}

本机实测平均每盘耗时分别约0.016秒和8.385秒，属于整盘耗时，并非单步。该数值与机器、解释器和运行负载有关，不作为固定性能承诺。正式数据见\filename{results/ai_benchmark.json}，开发小批次见\filename{ai_pilot.json}。

\subhead{7.3\quad 原始记录示例}
下列摘录来自正式测试的第一盘。完整动作没有省略于原始文件中；此处只列用于识别实验的字段。
'''
    benchmark = json.loads((ROOT/'results/ai_benchmark.json').read_text(encoding='utf-8'))
    first = {k:v for k,v in benchmark['games'][0].items() if k not in {'moves','seconds'}}
    body += verb(json.dumps(first,ensure_ascii=False,indent=2))
    body += r'''\subhead{7.4\quad 结果解释与复核}
两个批次均明显高于随机对半胜率，说明在当前对手和固定协议下达到了连续多局优势。Wilson区间以每盘近似二项观察计算；同种子换色可能相关，样本量仍有限，因此不把区间解释为对任意对手的普遍结论。

\filename{tools/verify_submission.py}不用位棋盘搜索器，改用通用\filename{GameSession + ReversiRules}逐步重放64局，检查每步合法性、终局、棋子数与胜负，并验证源文件摘要。需要重新测量强度时可运行\filename{tools/benchmark_ai.py}，会重新计算所有盘并覆盖结果，不能只修改统计表。
'''
    body += page('账号管理、战绩与录像关联','本地事务持久化，身份不从录像自动恢复','accounts')
    body += r'''\subhead{8.1\quad 账号数据与密码}
\filename{AccountRepository}在指定数据目录建立SQLite数据库，默认\filename{data/accounts.sqlite}。用户表保存UUID、规范化用户名、随机盐、密码校验值、迭代次数、对局数与胜场；结果表以对局ID为唯一键；关联表记录账号与录像ID、路径。

用户名经NFKC及大小写归一进行唯一性判断，长度2至24，只允许文字、数字、下划线和连字符，不接受控制字符。密码8至128字符；生产默认PBKDF2-HMAC-SHA256迭代600000次、随机16字节盐，比较使用恒定时间比较。数据库没有明文密码，录制轨迹和命令历史也不记录密码。单元测试使用注入的小迭代预算以缩短验证时间，不改变生产默认值。

\subhead{8.2\quad 双座位身份与显示}
注册后分别将账号登录黑、白座位；未登录是游客。AI与账号互斥，同一账号不能同时占据双方。活动局中拒绝换账号和换控制器，防止临近终局替换计分对象。界面显示双方名称、AI级别及已登录账号的战绩。

\subhead{8.3\quad 一局一次记账}
\filename{MatchPlatform.act()}检测活动局转入终局后，通过\filename{record_result()}事务给参与的已登录账号各加一次对局，胜者加一次胜场，平局仅增加对局数。游客和AI不建立账号战绩。结果表对同一\filename{match_id}只接受一次记账，重复请求不累加。

仅当终局是当前会话真正登记的结果时，终局后悔棋才调用\filename{revoke_result()}撤销该次统计；重新完成后可再登记。新局或重开采用新ID。\filename{BEGIN IMMEDIATE}、进程内锁和SQLite WAL确保本项目并发线程中的结果与计数一致；数据库失败时恢复动作前状态。

\subhead{8.4\quad 读档不等于登录}
录像包含用于展示和关联的账号ID及用户名，不能用作登录凭据。读取时只保留当前已认证、且与录像ID匹配的身份；其他人类座位退回游客，AI按元数据恢复。读取已结束录像不补记战绩；对已读取的历史终局悔棋，也不撤销曾经登记的历史结果。

\subhead{8.5\quad 保存录像与隐私边界}
保存成功后，将录像ID与当前登录双方关联。账号可用\filename{recordings black|white}查询路径。网络保存把文件写到客户端选择的位置，服务器只关联\filename{client-download://<id>}。账号数据库与私人运行文件被Git忽略；仓库样例均是合成演示账号，无真实密码和密码校验值。
'''
    body += page('录像格式、兼容读取与只读回放','完整事件重放，导航不影响真实对局','replay')
    body += r'''\illustration{replay_uml.pdf}{8.8cm}{从验证后的存档构造不可变回放帧}
\subhead{9.1\quad 版本封装与写入}
第二阶段v2格式为\filename{ln-match-recording}，包含\filename{match_id}、双方类型与账号元数据，以及\filename{game}内原有v1棋局。内层记录配置、规则版本、全部成功动作和派生快照。第一阶段v1文件仍可直接读取，加载后默认游客；实际9事件围棋旧档已验证。

保留4 MiB上限、每局10000事件、严格字段与整数、重复键和非有限值拒绝。写入在目标同目录生成临时文件，刷新并同步后原子替换；替换失败保留旧文件。加载不使用\filename{pickle}，不执行存档代码。

\subhead{9.2\quad 校验顺序}
先校验外层类型、版本、ID和双玩家元数据；AI不能伪装成账号，双方账号不能重复，三级配置必须为8路黑白棋。随后让普通会话逐条执行事件，并比较最终派生快照。仅全部成功才替换当前对局。格式检验用于正确性和隔离，不声称对合法人工改写的录像具备签名防作弊能力。

\subhead{9.3\quad 回放行为}
\filename{ReplayController}从该棋类真实初始局面开始，每执行一个动作保存\filename{ReplayFrame}；第0帧为初始，后续包括落子、虚着、悔棋和认负。\filename{seek()}检查帧范围；\filename{next/prev}和GUI滑块调用同一入口。

回放只替换显示来源，不覆盖真实会话。回放中拒绝落子、重新开始、读档、AI执行和账号修改；退出后恢复原真实显示。导航不更新战绩，也不会触发AI应答。GUI提供前后帧、跳转、自动播放和退出；网络客户端的回放在本地完成，不改变服务器棋局。
'''
    body += page('附加题：局域网双客户端','权威服务器、远程代理与版本一致性','network')
    body += r'''\illustration{network_sequence.pdf}{9.1cm}{一次指令与另一客户端同步的时序；回放在客户端本地完成}
\subhead{10.1\quad 服务器与代理}
\filename{GameTCPServer}接收TCP连接，\filename{NetworkRoom}持有唯一可变\filename{MatchPlatform}，\filename{RemotePlatform}向CLI/GUI提供相同的分派与显示接口。双方连接时选择黑、白；已占座位拒绝重复占用。GUI定时拉取新快照，CLI可用\filename{show}主动刷新。

每个修改请求携带已知\filename{revision}，服务端先验证座位、回合、权限和版本，再执行动作并增加版本。过期请求拒绝且返回最新状态，客户端先同步再重试，不盲目重复落子。黑方作为房主选择新局/重开/导入；双方只能配置和登录自己的座位，落子、虚着、悔棋、认负由当前行棋方发起。

\subhead{10.2\quad 登录与文件边界}
账号在服务器本机先注册。远程登录先取得随机一次性nonce、盐和迭代数，客户端从密码派生密钥后发送HMAC证明，服务端比较并消费nonce，60秒过期；请求中没有明文密码或直接可重用校验值。活动局的已登录座位重连需再次证明原账号身份。

协议为有大小上限的UTF-8 JSON行，不接收可执行对象。下载录像写到客户端本地，导入上传验证后的数据，不允许客户端指定服务器任意文件路径。当前为可信课堂局域网设计，没有TLS，不作为公网生产认证系统。
'''
    body += page('图形界面与命令使用','沿用建造者规划，两个客户端共用服务接口','interface')
    body += r'''\noindent\begin{minipage}[t]{0.48\linewidth}\vspace{0pt}
\includegraphics[width=\linewidth]{tk_board.pdf}
\end{minipage}\hfill\begin{minipage}[t]{0.48\linewidth}\vspace{0pt}\raggedright
\subhead{11.1\quad 实际Canvas导出}
左图来自应用自身Tk Canvas，不标作完整桌面截图。黑白棋画在方格内，五子棋与围棋画在交点上；最后一步有标记，提示开关可隐藏黑白棋合法落点。

图形客户端包含棋种、大小、双方模式与级别、账号注册登录、战绩、棋局控制、存读档、回放滑块和历史。\filename{InterfaceDirector}仍通过\filename{GraphicalBuilder}生成组件规划；CLI使用\filename{ConsoleBuilder}。

本机Tk与两个TCP Tk客户端均在自身事件循环验收，覆盖登录按钮、鼠标回调、翻转、悔棋、回放与后台AI。1280×880窗口主要组件边界检查通过；未把这些检查说成人工桌面操作录像。
\end{minipage}

\subhead{11.2\quad 主要命令}
{\small\noindent\begin{tabular}{L{7.2cm}L{8.1cm}}
\toprule 输入 & 行为\\\midrule
\filename{new reversi 8} / \filename{new go 9} & 未开始或已结束时选择棋类与尺寸。\\
\filename{player white ai 2} & 设置白方为二级AI；\filename{human}恢复人类。\\
\filename{register demo_black} & 单独提示输入密码，不把密码写在命令中。\\
\filename{login black demo_black} / \filename{logout black} & 黑方登录或退出；白方对应\filename{white}。\\
\filename{play 3 4} / \filename{step} / \filename{auto} & 人类落子、当前AI一步、连续AI执行。\\
\filename{undo} / \filename{resign} / \filename{restart} & 悔棋、认负、重开；围棋另有\filename{pass}。\\
\filename{save "local_saves/a.json"} / \filename{load ...} & 保存局面与录像；验证后恢复。\\
\filename{replay "samples/recordings/pvp.json"} & 从第0帧进入只读回放。\\
\filename{next} / \filename{prev} / \filename{seek 3} / \filename{replayclose} & 前后帧、跳转、退出。\\
\filename{stats} / \filename{recordings black} & 显示战绩、登录账号关联录像。\\
\filename{hints off} / \filename{hints on} / \filename{show} & 提示开关、显示与网络同步。\\
\bottomrule\end{tabular}}

路径包含空格时加双引号，Windows路径建议使用正斜线。双人本机和人机组合均通过同一规则服务校验；GUI按钮只产生输入，不计算业务胜负。
'''
    body += page('真实输入输出：账号、规则与回放','由客户端逐条执行，不手写预期输出来替代结果','io1')
    body += r'''\subhead{12.1\quad 双账号注册与黑白棋}
以下是\filename{results/demo_trace.json}中的实际反馈。演示账号为合成数据；注册和登录后的密码输入不进入轨迹。初始黑方在(3,4)合法翻转，(1,1)不夹子，因此拒绝。
'''
    body += verb(excerpts(0,['register demo_black','register demo_white','login black demo_black','login white demo_white','new reversi 8','play 1 1','play 3 4','play 3 3','resign']))
    body += r'''终局后黑方对局1、胜0，白方对局1、胜1；数据库关闭后重开仍可查询。四次非法操作的完整前后状态比较全部一致。
\subhead{12.2\quad 回放与加载}
'''
    body += verb(excerpts(1,['replay "samples/recordings/pvp.json"','next','seek 3','play 4 3','replayclose','load "samples/recordings/pvp.json"']))
    body += r'''回放中的落子被拒绝，退出后仍是原终局；读取结束录像没有再增加账号对局数。独立交付校验器在新临时数据库重新执行全部121条本地指令，并逐条比较反馈和完整显示状态。
'''
    body += page('真实输入输出：AI、网络与旧功能','两独立客户端的最终局面一致，旧棋规仍可执行','io2')
    body += r'''\subhead{13.1\quad 人机自动应答}
白方为二级AI时，一次人类落子后实际反馈包含AI的应答。三级用相同接口参与对局，搜索预算及节点统计保存在对应轨迹中。
'''
    body += verb(excerpts(2,['play 3 4']))
    body += r'''\subhead{13.2\quad 三个真实进程的网络验收}
服务器进程143740，黑白客户端进程144420、144144，使用本机TCP。如下指令由各自独立客户端发出，而非两个变量模拟网络；最终版本均为4，双方完整显示状态一致。
'''
    body += verb('\n'.join(e['command']+'\n'+e['feedback'] for e in trace if e['chapter'] == 6))
    body += r'''最终棋盘SHA-256为\par
{\small\noindent\filename{c9158640ee76fbb4695a460dee251fc24f79f05282675fcbc2742643219b911d}}\par
详细记录见\filename{results/network_processes.json}，双方各自下载的实际录像位于\filename{samples/network/}。

\subhead{13.3\quad 第一阶段规则回归}
同一客户端继续执行五子棋五连；9路围棋提子后立即回提和自杀被拒绝，随后双方虚着结算。原始反馈如下，完整前置落子在\filename{demo_output.txt}中。
'''
    legacy = [e for e in trace if e['chapter'] == 5 and (e['command'] in ['play 3 5','play 2 3','play 1 1'] or e['command'] == 'play 2 2' and not e['ok'])]
    legacy += [e for e in trace if e['chapter'] == 5 and e['command'] == 'pass'][-1:]
    body += verb('\n'.join(e['command']+'\n'+e['feedback'] for e in legacy))
    body += page('测试覆盖与验收证据','两版解释器115项通过，另行验证GUI与交付一致性','tests')
    body += r'''\subhead{14.1\quad 单元及集成测试}
{\small\noindent\begin{tabular}{L{4.9cm}L{1.1cm}L{9.3cm}}
\toprule 分组 & 数量 & 主要覆盖\\\midrule
第一阶段原测试 & 57 & 五子棋7、围棋15、会话15、存档13、客户端7；保留原有断言。\\
第二阶段规则、AI、账号与录像 & 39 & 八向翻转、强制跳过、终局、位棋盘对照、精确残局、密码持久化、战绩一次登记及撤销、账号隔离、v1/v2、回放。\\
网络协议与双端 & 13 & 选座、过期版本、轮次、同步、登录挑战、重连、文件传输边界与损坏请求。\\
扩展CLI与入口 & 6 & 参数解析、人机自动应答、真实脚本流、密码隐藏、回放拒绝修改及入口运行。\\
合计 & 115 & CPython 3.12.14、CPython 3.9.1均通过。\\
\bottomrule\end{tabular}}

\subhead{14.2\quad 另外执行的验收}
\filename{tools/gui_smoke.py}在真实Tk事件循环中构建窗口并触发账号按钮、Canvas落点、悔棋、录像、回放和后台AI；检查棋盘、状态、历史、提示、滑块均处于窗口内。\filename{tools/gui_network_smoke.py}让两个图形客户端经真实TCP登录并落子，双方盘面一致。测试窗口均在结束时关闭。

\filename{tools/network_acceptance.py}启动服务器与两个独立子进程客户端，确认同步版本、完整状态及棋盘哈希相等。\filename{tools/build_demo_trace.py}执行125条演示指令，其中121条本地、4条来自独立网络进程；4次错误操作均保留原状态。演示轨迹无密码。

\subhead{14.3\quad 文件、棋谱与视频复核}
交付校验器检查文本LF规范化摘要、所有6个样例录像合法性、独立通用规则重放64盘强度棋谱、全121条本地演示重执行及4条网络轨迹对应关系；核对AI源摘要、测试收据、GUI收据与视频元数据。视频不在源码仓库中，缺少本地MP4时仍可复核代码和全部棋谱。

视频对各章节代表帧进行布局检查，并用FFmpeg完整解码，未发现解码错误。图形证据来自应用自身导出和事件循环测试；视频标明自动演示，没有把它描述为人工录屏。测试覆盖已实现的课程范围，不声称穷举所有19路棋局或公网故障。

\subhead{14.4\quad 原始证据位置}
\filename{results/unit_tests.txt}与\filename{compatibility_python39.txt}是完整测试输出；\filename{validation.json}汇总双版本与旧档；\filename{gui_smoke.json}和\filename{gui_network_smoke.json}记录图形验收；\filename{ai_benchmark.json}记录全部棋谱；\filename{submission_verification.json}记录独立交付复核结果。
'''
    body += page('运行复现、Git历史与提交准备','源码已独立发布，视频由本人上传后补填链接','delivery')
    body += r'''\subhead{15.1\quad 运行环境与命令}
日常对局只需Python 3.9及以上和标准库；图形模式需可用Tcl/Tk。Windows可用\filename{run.ps1 -Task gui}，脚本会探测解释器，也可传\filename{-Python}指定路径。
'''
    body += verb('''python -B main.py --ui gui
python -B main.py --ui cli
python -B -m unittest discover -s tests -v
python -B tools/verify_submission.py
python -B main.py --script samples/demo_commands.txt --data-dir local_saves

python -B main.py --server --host 127.0.0.1 --port 8765
python -B main.py --connect 127.0.0.1:8765 --seat black --ui gui
python -B main.py --connect 127.0.0.1:8765 --seat white --ui gui''')
    body += r'''最后三条分别在三个终端运行，黑方开局；跨电脑同一局域网时服务器显式绑定\filename{0.0.0.0}，客户端用服务器实际局域网IP。程序不自动修改防火墙或路由配置。普通运行不需要ReportLab、Pillow、LaTeX、FFmpeg或在线API，只有文档和视频制作才用这些工具。

\subhead{15.2\quad 演示时间表}
{\small\noindent\begin{tabular}{L{3.2cm}L{12.1cm}}
\toprule 时间 & 内容\\\midrule
0:00--0:35 & 双账号登录、黑白棋合法翻转、错误拒绝、终局战绩。\\
0:35--1:05 & 保存、逐帧回放、只读限制、读取不重复计分。\\
1:05--1:27 & 玩家对二级AI自动应答。\\
1:27--1:52 & 二级对一级整盘自动对弈及真实终局。\\
1:52--2:29 & 三级MCTS实际应答、预算与32局强度数据。\\
2:29--2:55 & 保留的五子棋五连、围棋提子、禁着与计分。\\
2:55--3:26 & 服务器和两个独立客户端的真实网络轨迹。\\
3:26--4:00 & 测试与交付材料说明。\\
\bottomrule\end{tabular}}

\subhead{15.3\quad 提交历史与当前状态}
第二阶段仓库从第一阶段最后提交\filename{aef8f554}继续，保留原五次提交；新增规则与AI、账号回放网络、测试与媒体、文档交付等真实提交，不回填开发日期。源码已推送到首页新仓库，第一阶段仓库独立保留。

本地MP4由本人上传清华网盘后，填写首页\filename{videourl}表单；也可使用\filename{tools/fill_links.py --video <URL>}生成提交版。提交ZIP按此前要求精简为设计PDF和提交说明；源码在GitHub，视频另行上传。本次准备不代交网络学堂，也没有上传第二阶段视频。
'''
    body += page('参考资料与实现边界','明确规则、算法和验证的适用范围','references')
    body += r'''\subhead{16.1\quad 需求来源}
课程文件《面向对象大作业说明-第二阶段.docx》，并继承第一阶段基本需求。提取文本及原文摘要保存在\filename{evidence/}。第二阶段明确列出三级MCTS和网络对战两个可选项，本项目均已实现；评分由课程教师依据实际验收确定，不把总加分范围直接当作本项目保证得分。

\subhead{16.2\quad 规则和算法参考}
\begin{enumerate}
\item World Othello Federation, \emph{Official Rules}. 标准8×8、八方向夹击、无合法棋步时弃权、双方不能落子时按棋子数判胜。\par
\href{https://www.worldothello.org/about/about-othello/othello-rules/official-rules/english}{世界黑白棋联盟官方规则}
\item L. Kocsis and C. Szepesvári, \emph{Bandit Based Monte-Carlo Planning}, ECML 2006, pp. 282--293. UCT选择与蒙特卡洛规划的原始论文。\par
\href{https://doi.org/10.1007/11871842_29}{doi:10.1007/11871842\_29}
\item S. Gelly and D. Silver, \emph{Monte-Carlo tree search and rapid action value estimation in computer Go}, Artificial Intelligence 175 (2011), pp. 1856--1875. 作为MCTS背景参考；本项目未声称实现RAVE或其整套围棋算法。\par
\href{https://www.cs.utexas.edu/~pstone/Courses/394Rspring13/resources/mcrave.pdf}{作者论文PDF}
\item British Go Association, \emph{Comparison of the Major Rules of Go}. 用于面积、贴目与自杀规则约定的参考。\par
\href{https://www.britgo.org/rules/compare.html}{英国围棋协会规则比较}
\item John Tromp, \emph{The Logical Rules of Go}. 全局同形与按现存盘面结算的参考；本项目额外禁自杀，并非完整Tromp--Taylor实现。\par
\href{https://tromp.github.io/go.html}{Tromp规则说明}
\item Renju International Federation, \emph{Go-moku rules and variants}. 用于第一阶段自由五子棋与禁手变体的区分。\par
\href{https://www.renju.se/rif/proof/chap5.pdf}{规则与变体说明}
\end{enumerate}
以上在线规则与算法来源于2026年12月2日核对。采用的具体规则、预算及文件格式以本文和源码中的显式约定为准。

\subhead{16.3\quad 当前边界与后续扩展}
三级仅支持标准8路黑白棋，通用棋盘的一、二级强度不由本批标准8路数据推断。围棋保留课程简化计分，不自动判死活。网络为单房间、双座位的可信局域网模式，不提供TLS、公网部署、匹配大厅和云账号。密码校验、本地事务和输入约束用于已实现范围，不能据此声称完整生产级安全审计。

后续可通过新\filename{AIStrategy}、\filename{GameRules}或服务代理扩展，而不是在按钮中加入新的棋规。录像版本继续显式迁移，账号验证与录像展示保持分离；这样能保留第一阶段兼容性并控制新增耦合。
\label{lastpage}
\end{document}
'''
    (SOURCE/'report.tex').write_text(preamble+body,encoding='utf-8')
    for number in [1,2]:
        result = subprocess.run([str(xelatex),'-interaction=nonstopmode','-halt-on-error','-output-directory='+str(BUILD),'report.tex'],cwd=SOURCE,capture_output=True)
        (BUILD/f'pass{number}.txt').write_bytes(result.stdout+result.stderr)
        if result.returncode:
            raise RuntimeError(result.stdout.decode('utf-8',errors='replace')[-6000:])
    from pypdf import PdfReader,PdfWriter
    from pypdf.generic import NameObject,NumberObject,DictionaryObject
    writer = PdfWriter()
    writer.clone_document_from_reader(PdfReader(BUILD/'report.pdf'))
    for pdfpage in writer.pages:
        for reference in pdfpage.get('/Annots',[]):
            widget = reference.get_object()
            if widget.get('/Subtype') == '/Widget':
                widget[NameObject('/BS')] = DictionaryObject({NameObject('/W'):NumberObject(0)})
    writer.update_page_form_field_values(None,{'repositoryurl':repository,'videourl':''},auto_regenerate=False)
    from pypdf.annotations import Link
    for reference in writer.pages[0].get('/Annots',[]):
        widget = reference.get_object()
        if widget.get('/T') == 'repositoryurl':
            writer.add_annotation(0,Link(rect=tuple(widget['/Rect']),url=repository))
            break
    destination = ROOT/'docs/设计文档.pdf'
    with destination.open('wb') as stream:
        writer.write(stream)
    fields = PdfReader(destination).get_fields()
    assert fields['repositoryurl']['/V'] == repository and fields['videourl']['/V'] == ''
    print('Created',destination)


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--repository',required=True)
    parser.add_argument('--xelatex',default=shutil.which('xelatex'))
    parser.add_argument('--ghostscript',default=shutil.which('gs') or shutil.which('rungs'))
    args = parser.parse_args()
    if not args.xelatex or not args.ghostscript:
        parser.error('Pass --xelatex and --ghostscript paths for document rendering.')
    build(args.repository,Path(args.xelatex),Path(args.ghostscript))
