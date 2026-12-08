# WeFlow-Harness v5.0.0 (The Grass Agent <-> Spartina Forge) 深度架构与工程落地白皮书

> **版本**：`v5.0.0`（可运行开源生产级框架 + `.18` / `.141` 全栈实装同步版）  
> **核心定位**：把部署好的本地/集群大模型（`Qwen3.8-Flash-Next`、`.141` `Qwen4-35B-A3B` 1M 原生上下文 + Vision、`bge-m3`、多卡 `ComfyUI`）从「只会聊天生成文本的裸模型」，升级为**有组织级数据流记忆与硬性事实护栏、能看图作图并跨平台合规投递草稿、能多 Agent 并发写代码且自动消解 Git 冲突**的完整 Super-Agent 系统。

---

## 一、 核心问题审视：大模型实地部署真正缺的是什么？

在完成高性能推理底座（262K `Qwen3.8-Flash-Next` 与 `.141` `Qwen4-35B-A3B` 1M Strata + Vision）部署之后，真实业务落地面临的并不是「算力微调」，而是四个硬性的 **Harness（系统工程缰绳与外部连接器）** 缺口：

1. **整一个数据流与硬性事实约束（RAG + Hard Guardrails）**：
   - 跨仓库（电商业务、外贸 B2B SEO 资产库、创意视觉商城、科研代码库）知识分散，裸模型回答问题缺乏组织事实锚定，容易在客户群或迎宾群发生跨客户报价串味、内网 IP/路径泄露或广告法绝对化用语违规。
   - **解法**：建立增量文件数据流同步引擎 + **4 级默认拒绝（Fail-Closed）RBAC 混合检索库**（SQLite WAL + FTS5 中英双字切分 BM25 + `bge-m3` 稠密向量 RRF 融合），在 SQL `WHERE domain IN (...)` 层物理阻断越权召回；在低置信度区间（经实测校准的余弦阈值 `< 0.64` 且低词法命中）执行 **0-Token 硬拒答（Hard Abstention）**；在生成后执行 **5 重确定性脱敏护栏 + 数字忠实度校验**。

2. **多模态理解、交互改图与杂志级排版闭环（Closed-Loop Multimodal Studio）**：
   - 传统脚本用 Pillow 在图片正中央硬贴半透明黑条白字，既丑陋又缺乏视觉审美品控；电商实拍商品图绝不允许被扩散模型擅自重绘篡改，而创意海报则需要支持自然语言指令改图。
   - **解法**：
     - **多 GPU ComfyUI 负载均衡池**：自动探测空闲显卡节点调度 `Z-Image-Turbo`（8 步快生）、`Qwen-Image-2512`（4 步 Lightning 原生海报构图）与 `Qwen-Image-Edit-2511`（`fp8_e4m3fn` 4 步指令精细改图）；
     - **实拍原图密码学锁定（`no_ai_allowed=True`）**：严格校验原图 SHA-256 字节零篡改，仅走视觉理解与外部画框版式包装；
     - **两阶段 Vision VLM 闭环**：第一阶段由多模态视觉模型提取画面场景、色调与双语卖点锚点，结合 RAG 真实商品规格生成文案；由 **HTML/CSS + Headless Chromium（Playwright 2x Retina）** 渲染小红书 3:4 多图轮播、微信公众号 16:9 头图与内联 CSS 正文、Instagram 4:5、LinkedIn 1.91:1 非对称杂志分栏卡；第二阶段由视觉模型对成片打分（可读性、重叠度、排版层级），若 `< 85` 分自动触发精简标题与二次重排（Auto-Repair）。

3. **合规、诚实的全平台内容分发中枢（Governed Social Publishing Hub）**：
   - 真正的生产系统绝不能依赖高封号风险的「无头浏览器强扫个人小红书二维码」，也绝不能让 AI 绕过人类审核直接在公网账号群发。
   - **解法**：
     - 统一接入 `REVIEW_REQUIRED` 人工审批台账与 **队列水位刹车（Watermark Brake）**：待审草稿达到上限时自动 `0-Token` 空转刹车，绝不刷屏淹没审核人；
     - **微信公众号（`wechat_oa`）**：走官方 `/cgi-bin/draft/add` 原生草稿箱 API，内联 Wenyan 风格排版并强制注入 **2025 年 9 月《人工智能生成合成内容标识办法》合规声明**；
     - **小红书（`xiaohongshu`）**：严格校验 `<=20` 字标题、`<=1000` 字正文与广告法违禁词，一键导出**创作者服务平台标准发布包**（`01_slide.png..0N_slide.png` + `copy_ready.txt` + `manifest.json`）并支持受控自建 Bridge；
     - **海外矩阵（`instagram` Graph v22.0 三步容器、`linkedin` 二步二进制图片上传、`pinterest` v5）**：全部走官方 API 契约与前置公网 HTTPS 校验。

4. **多 Agent 并发编辑与 Git 语义冲突自愈（Concurrent Git Worktree Auto-Healer）**：
   - 两个 Agent 同时改同一个仓库甚至同一个文件时，单纯开分支仍会在合并时撞上文本冲突或「Git 无冲突但跨文件函数签名/参数个数不匹配」的静默语义破坏。
   - **解法**：
     - **事前预防（Interface-Contract Pinning & Spec-First Footprint Leases）**：主架构师先锁定共享接口契约文件（`pin_interface_contract`），并发 Worker 各自进入独立 `git worktree`（`agent/<agent_id>/<task_id>`），在 SQLite 登记路径与 AST 符号租约并广播提交动态（`peer_commits`）；
     - **事中拦截（`git merge-tree` + Cross-File Python AST Semantic Arity Gate）**：无需污染工作区即可探测文本冲突，并用跨文件 Python AST 静态分析拦截「A 文件改了函数签名、B 文件仍按旧参数调用」的语义冲突；
     - **事后自愈（Autonomous 3-Way LLM + AST + 0-Token Pytest Conflict-Healer）**：当并发修改撞上同一文件 Rebase 冲突时，自动提取 `(Base, Target, Agent)` 三路源码交由大模型无损融合双方意图，随后**强制通过跨文件 AST 校验 + `pytest` 0-Token 客观测试门禁（`exit_code == 0`）** 后才允许快进更新主干，否则安全回滚确保主分支 100% 纯净。

---

## 二、 模型原生赋能：让「部署的模型本身」直接拥有上述全部能力

为了让任何接入方（IM 机器人、OpenCode Web IDE、CLI 脚本、第三方 OpenAI SDK 客户端）无需重复造轮子，整个 Harness 被直接下沉到了 **OpenAI `/v1/chat/completions` 网关层** 与 **MCP 协议层**：

1. **网关级虚拟受控模型（Harnessed Virtual Models）**：
   - `spartina-rag-client` / `weflow-rag-client`：客户群专用（`public_client` 域 + 0.64 硬拒答 + 隐私/广告法脱敏）；
   - `spartina-rag-welcoming` / `weflow-rag-welcoming`：迎宾群专用（公开宣传域 + 跨客户报价自动抹除）；
   - `spartina-rag-sales` / `weflow-rag-sales`：商务外贸专用（`public_client + private_company`）；
   - `spartina-rag-dev` / `weflow-rag-dev`：跨全量工程与科研仓库的混合检索增强模型；
   - `spartina-agent-publisher` / `weflow-agent-publisher`：**模型原生自主工具调用多模态发布官**——客户端只需向 `/v1/chat/completions` 发送一句自然语言需求，底层模型自主调用 `rag_query_facts` -> `vision_understand_image` -> `create_and_stage_multimodal_campaign`，驱动 ComfyUI 生图/改图、Qwen4 Vision 审图、Playwright 渲染海报并将多平台草稿自动写入内容分发中心待审台账！

2. **统一 MCP 工具总线（Streamable-HTTP `:8030/mcp` & `weflow mcp` Stdio）**：
   - 将 RAG 检索、数据流增量同步、多模态创作、草稿入库、契约锁定与 Git 冲突自愈统一暴露为标准 MCP 工具，使 **The Grass Agent**、**OpenCode Web 工作台** 与 **Forge Worker** 共享同一套事实库与执行底座。

---

## 三、 本地开源仓库与生产集群的对应关系

| 架构能力模块 | 本开源仓库可运行实现 (`WeFlow-Harness v5.0.0`) | 生产集群落点 (`spartina-forge` + `grass`) |
| :--- | :--- | :--- |
| **组织数据流与 4 级 RBAC RAG** | `weflow/rag/engine.py` | `packages/org_dataflow.py` + `packages/rag_engine.py` |
| **多模态生图/改图/Vision/海报闭环** | `weflow/multimodal/studio.py` | `packages/multimodal_studio.py` |
| **多平台合规分发与审批水位台账** | `weflow/distribution/connectors.py` | `packages/distribution/adapters/{wechat_oa,xiaohongshu,instagram,linkedin,pinterest}.py` |
| **多 Agent Git Worktree 与冲突自愈** | `weflow/git_pool/coordinator.py` | `packages/workspace_manager/concurrent_coordinator.py` |
| **模型原生 `/v1` 赋能网关** | `weflow/harness_proxy.py` (`weflow serve`) | `packages/harness_gateway.py` + `apps/api/console_main.py` |
| **MCP 协议服务与 CLI** | `weflow/mcp_server.py` + `weflow/cli.py` | `packages/mcp_adapter/server.py` (`forge-mcp-http.service :8030`) |
| **IM 事件流、A2A 与 LoopForge RSI** | `weflow/pipeline/`, `weflow/orchestration/`, `weflow/forge_bridge/` | `grass/agent/*` + `packages/loopforge_engine.py` |

---

## 四、 快速验证命令

```bash
# 1. 运行全量 27 项无 Mock 端到端测试（覆盖 SQLite FTS5+向量 RAG、实拍锁、Vision 自愈、小红书导出包、Git 冲突自愈、MCP 与 CLI）
python -m pytest -v

# 2. 运行端到端演示脚本
python examples/quickstart_demo.py

# 3. 查看 CLI 全部子命令
python -m weflow.cli --help
```
