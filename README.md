# jz-agent 建筑市政智能助手

面向建筑与市政工程技术人员（施工员、资料员、技术负责人、投标编制人员）的本地桌面 Agent。应用把高频、重复的技术工作拆成三个工作流，全部在本机完成，生成文件保存在本机，不依赖云端服务：

| 工作流 | 解决的问题 | 输出 |
| --- | --- | --- |
| 01 规范问答 | 施工现场规范条文分散、查证耗时 | 结论 + 规范依据（标准号/章节/条文要点）+ 实施要点，标注置信度与检索耗时 |
| 02 技术标终稿 | 施工组织设计/技术标从零起草耗时 | 十二章正式技术标 `.docx`（封面、目录域、8 张表、约 9000+ 字、4 类工程方案模板） |
| 03 施工资料整编 | 资料目录不清、竣工前缺项漏项 | 分卷组卷目录 `.docx/.csv`；对照目录核查已收集资料，输出完整性核查报告 `.docx` 与缺失清单 `.csv` |

内置知识库：65 条精选规范条文要点，覆盖 37 部现行标准/规范性文件（GB 50300、GB 50204、GB 50666、GB 50268、CJJ 1、CJJ 2、JGJ 46、JGJ 59、住建部令第 37 号等）；4 类工程资料目录共 195 个条目（房屋建筑、市政道路、给排水管道、桥梁工程）。

> 知识库为施工常用条文的要点摘录，用于快速检索与技术标编制，条文以正式发布文本、施工图设计文件及项目所在地主管部门要求为准。

## 目录结构

```
jz-agent/
├─ main_gui.py                 桌面入口（本地服务 + Edge/Chrome 应用窗口）
├─ main_cli.py                 命令行入口
├─ jzagent/
│  ├─ kb.py                    中文二元组 BM25 检索
│  ├─ qa.py                    工作流一：规范问答（离线抽取式，可选大模型润色）
│  ├─ bid.py                   工作流二：技术标终稿生成
│  ├─ docs.py                  工作流三：组卷目录 + 完整性核查
│  ├─ docx_kit.py              Word 排版工具（中文样式、表格、页码、目录域）
│  ├─ server.py                Bottle 本地 API（127.0.0.1）
│  ├─ gui.py                   桌面外壳与进程生命周期
│  ├─ cli.py                   命令行实现
│  ├─ paths.py / config.py / util.py / version.py
│  ├─ data/kb_standards.json   规范条文要点库
│  ├─ data/doc_catalogs.json   施工资料目录（由 scripts/build_catalogs.py 生成）
│  └─ web/                     工作台前端（原生 HTML/CSS/JS）
├─ packaging/                  PyInstaller 版本资源、图标、Inno Setup 脚本
├─ scripts/
│  ├─ build_catalogs.py        生成资料目录数据
│  ├─ make_icon.py             生成应用图标与 favicon
│  └─ build_windows.py         一键构建 PyInstaller + Inno Setup 安装包
├─ tests/
│  ├─ test_source.py           源码级全工作流 + HTTP API 验证
│  └─ verify_installed.py      已安装程序的实物验证
├─ docs/使用说明.md            随安装包分发的用户手册
└─ build_tools/                本地构建/冒烟测试产物（不进入安装包）
```

## 源码运行

环境：Windows 10/11 x64、Python 3.12（开发验证环境为 3.12.8）。

```bash
python -m pip install bottle python-docx pyinstaller
python main_gui.py                 # 桌面模式：启动本地服务并打开应用窗口
python main_cli.py --serve --port 18765   # 仅启动本地服务，浏览器访问 http://127.0.0.1:18765/
python main_cli.py qa "混凝土试块留置组数有什么要求？"
python main_cli.py bid --project "浏阳市某片区市政道路改造工程" --type 市政道路 --duration 240 --out ./out
python main_cli.py docs catalog --type 给排水管道 --project "某雨污分流工程" --compiler 王敏 --out ./out
python main_cli.py docs audit --type 房屋建筑 --project "某安置房工程" --have-file have.txt --out ./out
```

桌面模式优先用 Edge/Chrome 的 `--app` 无地址栏窗口承载工作台（独立配置目录 `数据目录/browser_profile`）；未找到 Chromium 内核浏览器时回退默认浏览器。关闭应用窗口后进程自动退出。

## 命令行参考

```
jz-agent-cli.exe [--data-dir DIR] [--serve --port N]
  qa "问题" [--top-k 5] [--json]
  bid [--input 参数.json] [--project 名称] [--type 房屋建筑|市政道路|给排水管道|桥梁工程]
      [--location ...] [--client ...] [--bidder ...] [--duration 天数] [--start-date YYYY-MM-DD]
      [--quality 目标] [--manager ...] [--tech-leader ...] [--out 目录] [--json]
  docs types
  docs catalog --type 类型 --project 名称 [--compiler 编制人] [--reviewer 审核人] [--out 目录] [--json]
  docs audit   --type 类型 --project 名称 (--have "名称1;名称2" | --have-file 清单.txt) [--out 目录] [--json]
```

## 本地 HTTP API（127.0.0.1，仅本机访问）

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| GET | `/api/health` | 版本、数据目录、知识库规模、支持类型 |
| GET/POST | `/api/kb/stats`、`/api/qa` | 问答：`{question, top_k, use_llm}` |
| POST | `/api/bid` | 技术标：项目参数 JSON，返回产物路径与统计 |
| GET/POST | `/api/docs/types`、`/api/docs/catalog`、`/api/docs/audit` | 资料整编 |
| GET/POST | `/api/config` | 读取/保存设置（API Key 只写不读） |
| GET | `/api/outputs`、`/api/download/<name>` | 输出文件列表与下载 |
| POST | `/api/ping` | 页面心跳（用于浏览器回退模式的进程生命周期） |

## 数据目录

默认 `%LOCALAPPDATA%\JZAgent`（可用 `--data-dir` 或环境变量 `JZAGENT_DATA_DIR` 覆盖）：

- `config.json`：检索条数、可选大模型配置（API Key 仅保存在本机）；
- `outputs/`：生成的 `.docx` / `.csv`；
- `logs/jz-agent.log`：运行日志（滚动，1MB × 4）；
- `runtime.json`：桌面模式运行信息（端口、PID、模式）；
- `browser_profile/`：应用窗口的浏览器配置目录。

卸载程序只移除安装目录内的程序文件，不删除上述用户数据目录。

## 构建安装包

```bash
# 需要已安装 pyinstaller，并准备 Inno Setup 6 的 ISCC.exe
python scripts/make_icon.py          # 如修改了图标生成逻辑
python scripts/build_windows.py      # PyInstaller 构建 GUI/CLI + Inno 编译
# 安装包输出：..\release\JZAgent-Setup-1.0.0.exe（即 D:\mulu\WorkBuddy\release）
```

构建产物：

- `build/dist/jz-agent/jz-agent.exe`：桌面程序（窗口模式，PyInstaller onedir）；
- `build/dist/jz-agent-cli/jz-agent-cli.exe`：命令行程序（控制台模式）；
- `release/JZAgent-Setup-1.0.0.exe`：安装程序（可选自签名，见 `tests/verify_installed.py` 同级的验证报告）。

## 验证

```bash
python tests/test_source.py          # 源码级：37 项断言（问答、技术标、资料整编、HTTP API）
python tests/verify_installed.py     # 安装包实物验证：安装 → 运行 → 三工作流 → 卸载
```

## 已知边界

- 规范问答为检索增强的要点答复，默认离线抽取式；配置 OpenAI 兼容大模型后可润色生成，模型异常时自动回退离线结果。置信度“低”时只给出检索建议，不输出条文依据。
- 技术标终稿中的工期、劳动力与机械配置为按工程类型编制的基准计划，递交前请结合招标文件评分办法、工程量清单、图纸与现场条件核对。
- 施工资料目录为通用目录，各地城建档案主管部门可能有细化表格与编号规则，使用前应结合当地要求调整。
- 安装程序使用项目自签名证书（测试用途），Windows 可能提示“未知发布者”，不影响功能；正式对外分发应改用受信任的代码签名证书。
