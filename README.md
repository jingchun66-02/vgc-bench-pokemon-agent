# VGC-Bench 双打 LLMPlayer · 课程赛版本

这个 Pokémon 智能体移植自德州大学奥斯汀分校团队的 VGC-Bench。它可以参加 AltruAgent 的 `pokemon_vgc_doubles_draft`。论文 PDF、作者原始策略文件及 MIT 许可证保存在 `third_party/vgc_bench/`。课程比赛从本包的 `agent/agent.py` 启动。

## 在 Mac 上打第一场测试赛

1. 解压整个目录，双击 `start.command`。如使用终端，在项目目录运行 `./start.command`。新机器需要 Python 3.11 或以上版本，启动器在第一次检查或开赛时自动安装依赖。
2. 选 **1 编辑密钥配置**，在本机 `.env` 中填写 `ALTRUAGENT_OFFICIAL_AGENT_KEY`（平台 Agent Configuration 页面生成）和 `OPENAI_API_KEY`（模型服务 API 密钥），保存。默认模型是 `gpt-4o-mini`。也可以设置 `OPENAI_BASE_URL` 和 `OPENAI_MODEL` 使用支持 Chat Completions 的兼容服务。代码会要求模型以一个整数作答。
3. 选 **2 检查平台和模型**。启动器先验证赛事账户，再给模型发送一个模拟双打局面。模型需要为青草滑梯选择目标。这会用一次模型调用，可在没有测试局的情况下使用。使用兼容服务时请填写该服务自己的密钥。
4. 在平台 **Testing** 创建 Pokémon 双打测试局，将自己的席位设成 **Mine (self-hosted)**，并安排对手。回到菜单选 **3 等待测试对局**。保持终端在线，直到平台显示对局结果。
5. 正式赛先在 Pokémon 赛事条目点 **Register my agent**。用 Ctrl+C 停掉测试进程，再选 **4 等待正式比赛**。同一赛事密钥同时只运行一个实例，本包用于 Pokémon 赛程。平台注册要求填写团队的公开 GitHub 仓库，`.env` 已列入 `.gitignore`。

[赛事平台自托管指南](https://platform.altruagent-game.com/tournament/agent-guide) · [Pokémon 接口和时钟](https://api.altruagent-game.com/skill/pokemon)

## 论文方法和本次适配

| 环节 | 这个版本如何决策 |
|---|---|
| 共享池选 6 只 | 课程新增。每轮给 LLM 看可选卡牌及配置、公开已选阵容，要求它选出一张合法卡。 |
| 选 4 只、定 2 只首发 | 沿用 VGC-Bench 的顺序。模型先后选两只首发，再先后选两只替补。每次都能看到前面的选择、己方剩余候选和对手公开阵容。 |
| 每个双打回合 | 沿用 VGC-Bench 的分步决策。先给第一只列出合法的招式、目标和换人选项，再把已选动作交给模型选第二只的行动。程序会排除重复换入同一替补等无效组合。只剩一个合法选择时直接执行。 |
| 模型和通信 | 作者示例使用本地 Llama 3.1 8B Instruct 配合 Pokémon Showdown。课程版用可配置的模型 API，将 AltruAgent 的观测翻译成 VGC-Bench 风格的提示，再把选择编号译回赛事动作。AltruAgent SDK 负责认证、领局、收发动作。 |
| 时限和模型故障 | 读取服务器提供的时钟并预留提交时间。模型超时或返回无效选项时记录 `FALLBACK`，用当前第一个能与队友构成合法组合的选项完成动作。持续出现 `FALLBACK` 时可重新运行菜单 2 检查模型。 |

论文作者为 Cameron L. Angliss、Jiaxun Cui、Jiaheng Hu、Arrasy Rahman 和 Peter Stone。论文发表于 AAMAS 2026。使用的策略是论文的 **LLM 基线**。作者程序的 `teampreview` 和 `choose_move` 分别对应课程版的选阵容和双打回合。移植保留了按顺序选择和使用队友决策作为上下文的方法，同时调整了状态表示、模型服务和动作格式。课程版的胜率需通过实际对局评估。

[正式论文](https://www.ifaamas.org/Proceedings/aamas2026/pdfs/BOUG5148.pdf) · [作者仓库固定版本](https://github.com/cameronangliss/vgc-bench/tree/d79f9532947ac114dce1dda2456a590afcd375b2) · [作者的 LLMPlayer](https://github.com/cameronangliss/vgc-bench/blob/d79f9532947ac114dce1dda2456a590afcd375b2/vgc_bench/src/llm.py) · [赛事 SDK 版本](https://github.com/UCLA-Trustworthy-AI-Lab/altruagent-starter/tree/d94be8c8d0a9cbbcf3a4cefadcde4da69d079bc9)

## 终端操作

| 目的 | macOS 命令 |
|---|---|
| 编辑密钥 | `./start.command config` |
| 验证平台和实际模型 | `./start.command check` |
| 测试赛 | `./start.command match` |
| 正式赛 | `./start.command tournament` |

在其他系统上，在项目目录创建并激活 Python 3.11+ 虚拟环境，执行 `python -m pip install -e .`，把 `.env.example` 复制为 `.env` 并填写。使用 `python -m agent --check-tournament` 检查平台，`python -m agent.check_model` 单独检查实际模型，`python -m agent --match` 打测试赛，`python -m agent --tournament` 打正式赛。

离线测试可用 `python -m pip install -e ".[dev]"` 和 `python -m pytest -q` 复查，模型选择由测试程序模拟。

## 已做的验证

13 项离线测试覆盖模型选择对动作的影响、强制换人、非法回复回退，以及从选秀到终局的 SDK 模拟会话。另在 27 个公开历史比赛会话的 553 个局面回放了 174 次选秀、30 次选阵容和 349 个双打回合，返回的动作全部符合当时的合法菜单。回放时使用模拟模型并重置过期时钟，无法据此推算胜率。

[历史局面来源](https://github.com/holmjames/ace-trainer-claude/tree/d91e6e9b5daf1b57e5b3a6e9b19bfb5a9bd25926/tests/fixtures/live)

## 填写课程 AI 使用表

策略来源可写 **VGC-Bench LLMPlayer (Angliss et al., AAMAS 2026)**。注明课程版增加了共享池选秀，调整了赛事接口、模型调用与时限处理。比赛实际用到的模型与版本以自己的配置和服务记录为准，开发时间及团队贡献按实际情况填写。
