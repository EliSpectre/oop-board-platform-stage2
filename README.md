# 棋类对战平台 第二阶段

连牛 · 2026214251 · 计算机技术 · 深计硕61班

在第一阶段五子棋、围棋基础上，增加黑白棋、三级AI、账号战绩、录像回放和局域网双客户端。支持玩家对玩家、玩家对AI和AI对AI，命令行与Tk图形界面共用同一个后端。两个第二阶段附加题均已实现：MCTS三级AI、网络对战。

- 第二阶段公开仓库：[EliSpectre/oop-board-platform-stage2](https://github.com/EliSpectre/oop-board-platform-stage2)
- 完整设计文档：[docs/设计文档.pdf](docs/设计文档.pdf)
- 视频：本地 `media/第二阶段演示.mp4`，3分59.5秒，交由本人上传清华网盘，尚无第二阶段网盘链接。

视频未提交到Git。视频是从真实客户端/后端及独立TCP进程状态自动渲染的演示，带中文配音和真实反馈；不是人工桌面录屏。制作脚本、原始状态与配音稿均在仓库中。

## 运行

普通运行只需Python 3.9+标准库，GUI需可用Tcl/Tk。无需API密钥或第三方Python包。

```sh
python -B main.py --ui gui
python -B main.py --ui cli
```

Windows还可使用 `powershell -ExecutionPolicy Bypass -File .\run.ps1 -Task gui`，或双击 `launch_gui.pyw`。`run.ps1`支持gui、cli、test、demo、verify、server、client；可传 `-Python "解释器路径"`。旧Conda环境若SQLite DLL搜索路径缺失，包初始化只为当前进程登记自身DLL目录，不修改系统配置。

## 一次人机对战

```text
player white ai 2
new reversi 8
play 3 4
```

白方自动应答。AI对AI可先设置 `player black ai 2`、`player white ai 1` 再开局，输入 `auto` 连续执行，或 `step` 执行当前AI一步。GUI提供同等模式、鼠标落子、单步与自动暂停。

| 命令 | 行为 |
|---|---|
| `new gomoku 15` / `new go 9` / `new reversi 8` | 开新局；未开始或结束后选择棋种、8至19路尺寸 |
| `player black human` / `player white ai 3` | 开局前或结束后设置控制器；三级仅8路黑白棋 |
| `play 3 4` / `pass` | 落子；围棋虚着 |
| `undo` / `resign` / `restart` | 悔棋、认负、按当前配置重开 |
| `register demo_black` | 单独提示密码，不将密码写入命令 |
| `login black demo_black` / `logout black` | 登录/退出黑座位；白方使用white |
| `stats` / `recordings black` | 展示战绩、已登录账号的关联录像 |
| `save "local_saves/a.json"` / `load "..."` | 保存与恢复局面及全部录像；父目录须已存在 |
| `replay "samples/recordings/pvp.json"` | 进入只读回放 |
| `next` / `prev` / `seek 3` / `replayclose` | 前后帧、跳转、退出回放 |
| `hints off` / `hints on` / `show` / `quit` | 提示开关、显示、退出 |

注册/登录在终端使用独立隐藏密码输入，GUI使用密码框。脚本输入时密码另占一行，不能加在命令后；仓库不存真实账户密码。路径含空格应加双引号，Windows建议用正斜线。

## 三种规则

- 黑白棋：八方向夹击全部翻转，无合法步一方自动跳过；双方无着或满盘时按棋子数结算。推荐标准8路；8至19路为扩展玩法，奇数棋盘的四子开局使用整数中点左上起的2×2区域。
- 五子棋：自由规则，无禁手，五连及以上获胜，满盘无胜者为平局。
- 围棋：四邻连通块提子、禁自杀、全局同形禁着，双方连续虚着后面积计分、白贴7.5。没有自动死子识别，应在结束前继续行棋提净争议死子。

每方每局最多请求悔棋3次，额度不会因悔棋返还；重开才重置。悔棋恢复提子、翻转、回合及终局等完整状态。

## AI与实测

一级从合法点均匀随机选择；二级使用角、机动性和棋子差等浅层评分。三级为真实UCT MCTS，默认每步320轮、模拟深度8，包含选择、扩展、带随机性的模拟和回传；空位不超过9时使用带上下界置换表的alpha-beta精确残局。三级限定标准8路黑白棋。

固定种子10000至10015，每个种子双方换色，共64盘，全部保留，没有删掉失败局：

| 对手 | 胜/平/负 | 胜率 |
|---|---|---|
| 二级对一级 | 28 / 0 / 4 | 87.50% |
| 三级对二级 | 31 / 0 / 1 | 96.875% |

完整动作、耗时、源码SHA-256在 `results/ai_benchmark.json`。有限对手和样本不能代表对任意玩家的保证。`tools/verify_submission.py`使用通用棋规独立重放全部64盘，核对合法性及结果。重新测量可运行 `python -B tools/benchmark_ai.py --pairs 16 --seed 10000 --iterations 320`，这会覆盖正式结果文件。

## 账号与回放

账号默认存于 `data/accounts.sqlite`，可用 `--data-dir`指定目录。PBKDF2-HMAC-SHA256默认600000次、随机盐；SQLite事务保存对局、胜场和录像关联。终局按唯一对局ID记一次；仅撤销本会话实际登记的终局才回退计数。读取已结束录像不补计分，撤销已加载的历史终局也不撤销过去账目。

双方账号须在开局前登录，活动局不允许切换。同一账号不能占双方，游客与AI不建账户战绩。v2录像带身份展示元数据及内嵌v1棋局；v1旧档继续可读。录像里的身份不是登录凭证，只保留当前已经认证且匹配的账号，其余人类座位成为游客。

回放构造独立不可变帧，支持前后和任意跳转，不改变真实棋局、AI或战绩。保存与加载实行大小限制、严格JSON、全事件重放和派生快照比较；原子替换失败保留旧文件。没有使用pickle。

## 网络附加题

在三个终端分别运行：

```sh
python -B main.py --server --host 127.0.0.1 --port 8765
python -B main.py --connect 127.0.0.1:8765 --seat black --ui gui
python -B main.py --connect 127.0.0.1:8765 --seat white --ui gui
```

黑方负责开局，双方只控制自己座位。GUI自动轮询最新状态，CLI用show刷新。一个权威服务器校验座位、回合及revision，过期指令拒绝并返回最新局面。录像下载到客户端本地，导入上传数据，不允许客户端指定服务器文件路径。客户端回放不影响服务器。

跨电脑在可信局域网内使用时，服务端显式绑定 `--host 0.0.0.0`，客户端使用服务器实际IP。程序不自动改防火墙。当前不支持TLS、公网匹配大厅或云账号。远程账号先在服务器本机注册，远程登录通过盐、PBKDF2和一次性nonce HMAC证明，协议不发送明文密码。活动局账号座位重连需要重新认证。

真实验收启动了1个服务器和2个独立客户端进程，双方版本4、完整状态和棋盘哈希一致，见 `results/network_processes.json`。另有2个Tk客户端真实TCP登录及鼠标回调检查。

## 测试与复现

```sh
python -B -m unittest discover -s tests -v
python -B tools/verify_submission.py
python -B main.py --script samples/demo_commands.txt --data-dir local_saves/demo_accounts --ai-seed 24
python -B tools/network_acceptance.py
```

115项测试在CPython3.12.14和3.9.1均通过：原第一阶段57项，第二阶段39项，网络13项，扩展CLI6项。GUI检查需可用Tk：`tools/gui_smoke.py`、`tools/gui_network_smoke.py`。这些工具创建自己的测试窗口并在结束时关闭。

独立交付检查还会重新执行121条本地演示指令、比对4条真实网络轨迹、通用规则重放64盘强度棋谱、校验6个样例录像与文件摘要。本地MP4为可选文件，克隆仓库不含视频也能复核代码。文本摘要统一按LF行尾计算。

## 结构与模式

`model/rules/reversi/session`为领域层，`ai/players`为可替换决策与玩家组合，`accounts/recordings/storage`为持久化，`platform`为门面，`app_cli/gui_v2`为客户端，`network`为权威房间与远程代理。保留第一阶段 `GameService` 和旧接口。

采用策略、工厂、备忘录、门面、建造者和远程代理。完整类图、算法、关键函数、实际输入输出、验证边界与参考资料在设计PDF中。仓库保留第一阶段全部5次提交和第二阶段真实新增提交。

## 文档、视频与提交

`docs/report_source/report.tex`可编辑，UML同时提供PDF、SVG、PlantUML源。制作PDF需ReportLab、pypdf、XeLaTeX和Ghostscript；制作视频需Pillow、FFmpeg和离线TTS；这些不影响普通运行。`tools/build_report.py --help`、`tools/make_video.py --help`查看参数。

视频上传后：

```sh
python -B tools/fill_links.py --video "真实第二阶段清华网盘链接"
```

会生成 `docs/设计文档_提交版.pdf`，保留表单与可点击链接，原设计PDF不覆盖。也可在PDF首页直接填写视频链接并另存。第一阶段视频链接没有复用到第二阶段。按此前要求，最终提交ZIP仅保留设计PDF与提交说明，代码从公开仓库获取，视频单独由本人上传。

本地账号数据库、私人存档、MP4/WAV和临时构建文件均被Git忽略。
