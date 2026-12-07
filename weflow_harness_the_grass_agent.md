# WeFlow-Harness v4.1（旗舰实例：The Grass Agent）全栈开源架构与 The Forge 生产融合工程全书

> **版本演进**：`v3.0 (Gateway)` → `v4.0 (DeepSeek dsh-superagent + Toonflow + 三层 LLM + Forge A2A 融合)` → **`v4.1 (对齐米草科技 Grass/Forge/Org-Data-Hub 三元组织架构 + Forge Console Linear/Vercel 级重塑与 /infra 基础设施控制台)`**  
> **联合研发**：Zhentong Ye · Yingda Yu (`Spartina Technology`)  
> **开源代码库**：本目录即规范开源 Git 仓库（`weflow/` 模块化 Python 包 + `tests/test_weflow_v4_e2e.py` 10 大端到端验收套件）  
> **生产锚点**：`.18` 服务器（`Forge Console :3001` + `Forge API :8767` + `Forge MCP :8030` + `Grass :8900` + `OpenCode :8999` + `ComfyUI :8400` + `Video MCP :8010`）与 `.141` A5000 节点（`Strata Qwen4-35B-A3B :18085`）

---

## 目录

1. **第一卷：真实 B2B 客户「冷读」视角 —— 为什么旧版 Agent 在真实群聊里活不过 3 分钟？**
2. **第二卷：从 Gateway 到 Super-Agent Harness —— 融合五大特性、DeepSeek `dsh-superagent` 与 Toonflow**
3. **第三卷：事件、准入与授权内核 —— `Source → Trigger → Thread → Eval(Gate/Assessment) → Mandate → Ticket → Channel`**
4. **第四卷：双层调度与上下文缓存 —— `Router ↔ Worker`、多对多订阅直通、`Inline & Spill` 链式召回与角色工具裁剪**
5. **第五卷：多模态内容生产层 —— 基于 Toonflow 的 Asset/Canvas/Task-Identity 治理（桥接 ComfyUI & Video MCP）**
6. **第六卷：三层高可用 LLM 算力底座 —— 西北大学 `Qwen3.8-Flash-Next` ↔ `.141` Strata `Qwen4-35B-A3B` ↔ `.18` 本地兜底**
7. **第七卷：与 `The Forge` 无缝有机融合 —— 统一 `/v1` 代理、OpenCode 262K 跃迁与双向 Google A2A 异步总线**
8. **第八卷：忠实对齐 Yingda 组织架构本意 —— Grass / Forge / Organization Data Hub 三元分工与 Console UI 重塑（Phase C）**
9. **第九卷：开源工程结构、10 大场景 E2E 自动化验证与生产可回退发布清单**

---

## 第一卷：真实 B2B 客户「冷读」视角 —— 为什么旧版 Agent 在真实群聊里活不过 3 分钟？

在把「The Grass Agent」真正放进企业微信/微信客户群（如「艾岚岛红美人」项目交付群、外贸 B2B 询盘群、内部研发群「自适应」）之前，我们必须切换到一个**完全不懂代码、极度珍惜注意力的真实 B2B 客户/老板的「冷读（Cold-Read）」视角**来审视旧版 v3.0 与早期 Grass 的致命短板：

| 真实 B2B 现场场景 | 客户的直觉体验（冷读痛点） | 底层根因 | v4.0 架构级根治方案 |
|---|---|---|---|
| **客户连续发 3 条碎句**（「在吗」→「上次那个报价」→「能发我 PDF 吗？」） | 机器人第一秒就抢答「我在，请问有什么可以帮您？」，紧接着三条并发回复把群刷屏，显得极其智障 | 缺乏自适应碎句防抖（Debounce）与在途推理抢占（Preemption Epoch） | `AdaptiveBurstDebouncer`：非句末标点自动延长合并窗口（`2.5s`），句末标点极速收口（`0.5s`），新消息递增 epoch 抢占旧草稿 |
| **研发在群里讨论架构**，突然弹出一段 600 字的 JSON / Traceback / 工具调用日志 | 客户和老板瞬间丧失信任——「这玩意太吵、太技术黑话，还把内部报错全抖出来了」 | 直接把单人终端 ReAct 输出塞进同步 IM 群，没有区分同步 IM 与异步 PR 信道 | DeepSeek **Channel 硬约束**：IM 强制 `≤100` 词、禁止分号拼接长句、仅允许「确认/交付/受阻/答疑」四类结构化用途；**Tech-to-Client 翻译器**自动把 Forge 工程回执转成人话 |
| **客户群里问了一句内部进度**，Agent 顺嘴提到了公司另一个客户的底价或服务器路径 | **灾难级商业事故**（一次串群泄密直接丢单） | 只靠 System Prompt 叮嘱「不要泄露」，没有物理数据层隔离 | **三域 RBAC 物理记忆防火墙**（`Public_Client` / `Private_Company` / `Internal_Dev`）+ `AgentProfile` 数据层工具白名单硬拒绝 |
| **Agent 挂载 96 个 MCP 工具**，问「今天星期几 / 上周任务进展」却直接胡编日期或跳过工具 | 老板觉得「AI 在一本正经胡说八道」 | 96 个 Tool Schema 淹没 3K 上下文窗口 + `MAX_TOOL_ROUNDS=3` 过早截断 + 超长工具返回直接撑爆窗口 | **角色动态工具裁剪**（96 → 12–22 工具，严格子集交集）+ 上下文升至 `24K` + 工具循环升至 `8` 轮 + **`Inline & Spill`** 超长返回落盘卡片 |
| **后台跑代码/生成视频任务**，Grass 死等 15 秒轮询，期间群里发新问题全卡死 | 客户以为机器人死机了 | 单 Session 串行阻塞 + 同步轮询 Forge MCP | **Router ↔ Worker 双层解耦** + **Google A2A HMAC 异步推送 Webhook**（Forge 完结主动推回 Grass） |
| **做短剧/宣传视频只改第 7 镜**，结果女主换脸、整集重渲、算力账单对不上 | 内容团队觉得「只能做 Demo，不能进生产」 | 把昂贵多模态生成当普通函数调用，无资产锚点与依赖图 | **Toonflow 三层架构**（不可变 Asset 锚点 + DAG 画布局部标脏 + Task-Identity 确认/提交/验收/采用状态机） |

> **v4.0 第一宪法（源自 DeepSeek Harness）**：**占用尽量少的人类注意力，交付尽量高的确定性价值。** 每一条发往微信群的消息、每一次后台任务的立项，都必须按它消耗的人类注意力来计价。

---

## 第二卷：从 Gateway 到 Super-Agent Harness —— 三大前沿体系的有机融合

v4.0 不再做零散补丁，而是将业界最成熟的三条技术脉络收束为一套自洽的工程内核：

1. **Super Agent 五大产品特性（腾讯技术工程体系）**：
   - **统一性**：跨微信、飞书、GitHub、Forge Console，用户面对的是同一个持续在线的「小草（Grass）」，Session 彻底退化为系统内部细节。
   - **连续性**：跨天/跨周的长期任务由 `Ticket` + `Layered Memory` + `Mandate` 承载，不因对话中断而失忆。
   - **机动性**：前台 `Router` 非阻塞、自动批处理（Batching），后台千帆竞发、前台随时秒回。
   - **统筹性**：`Router` 负责意图分派（`<30` 词轻量指令）与跨任务汇总，绝不亲自下场写代码或等渲染。
   - **主动性**：围绕团队预设 `Policy` 与三档接单模式（`Observe` / `Auto` / `Off`），在经过冷启动验证后主动接住线上报错与群聊待办。
2. **DeepSeek Harness (`dsh-superagent`) 控制流与并发范式**：
   - 严格区分 **控制面 vs 数据面**、**Fast Path（确定性代码）vs Slow Path（大模型语义研判）**。
   - 用 `Trigger → Thread → Eval(Gate+Assessment) → Mandate → Ticket → Channel` 管住「何时介入、授权边界、何时发声」。
   - 用 **多对多订阅直通（Subscription Fast-Path）** 省去 ~37% 重复路由 Token，用 **Worker 交回（Handback）** 守住单任务边界，用 **`Inline & Spill` 对象引用图** 实现有限窗口下的按需链式召回（Chain of Recall）。
3. **Toonflow 多模态内容生产范式**：
   - 为 `.18` 自建的 `ComfyUI (:8400)` 与 `spartina-video-mcp (:8010)` 引入 **Asset 层（不可变形象锚点 + 事实/候选账本）**、**Canvas 层（DAG 局部失活）**、**Task-Identity 层（花费确认→提交→运行→待复核→采用/退回）** 与 **Code / System Prompt / On-Demand Skill 三层规则分工**。

---

## 第三卷：事件、准入与授权内核（`weflow/pipeline/`）

```mermaid
flowchart LR
    S["Source (WeChat/Feishu/GitHub/Forge)"] --> TR["Trigger (不可变+幂等)"]
    TR --> DB["AdaptiveBurstDebouncer & ReplyDAG"]
    DB --> TH["Thread (平台原生序列点)"]
    TH --> SUB{"已订阅 Ticket?"}
    SUB -- "Yes (Fast Path)" --> WK["直通 Worker (对照 Mandate)"]
    WK -- "超范围 Handback" --> EV["Eval"]
    SUB -- "No (Slow Path)" --> EV["Eval"]
    subgraph EV [两层准入 Eval]
      G["1. Fast-Path Gate (零LLM, 仅读元数据)"]
      A1["2a. 卡片快筛 (固定截断预览)"]
      A2["2b. 完整研判 (只读+三前提核验)"]
      G -- "明确请求" --> OK["创建 Ticket + 冻结 Mandate"]
      G -- "推断候选" --> A1 --> A2
      A2 -- "OBSERVE 默认" --> LOG["仅记后台观察日志"]
      A2 -- "AUTO 模式" --> OK
    end
    OK --> CH["Channel Guard (<=100词 / 静默投机 / 4类用途)"]
```

### 3.1 Fast-Path Gate（零 LLM 权限屏障）
- **铁律**：`FastPathGate.evaluate(trigger, policy)` **绝不读取消息正文**（彻底免疫 Prompt Injection 提权），仅依据平台提取的结构化三元组——`sender_kind/sender_id`、`scope_id`（群/仓库）、`addressed_directly`（是否 `@`/私聊）——查表输出 `EXPLICIT_REQUEST` / `INFERRED_CANDIDATE` / `REJECTED`。
- 名单内成员直接 `@` 或私聊固定为 `EXPLICIT_REQUEST`；其余组合按群/仓库准入表决定（例如核心研发群允许旁听未 `@` 讨论，普通大群忽略，外部客户群仅允许显式求助）。

### 3.2 Slow-Path Assessment 与三档接单模式
- 仅 `INFERRED_CANDIDATE` 进入两步研判：
  1. **卡片快筛（Card Fast-Filter）**：确定性代码截取前 160 字拼装候选卡片（不调模型摘要），快速过滤掉 80%+ 日常寒暄。
  2. **完整研判（Full Judgement）**：仅开放只读权限，逐项核实**三前提**——(1) 针对当前项目提出明确诉求；(2) 已确立客观目标状态；(3) 不涉及未决产品/视觉设计取舍。
- **三档模式**：默认 `OBSERVE`（只写后台影子日志，零打扰）；维护者抽检影子日志确认误报率合格后切至 `AUTO`；高压封版期一键切 `OFF`。

### 3.3 不可变 `Mandate` 与唤醒重验
- `Ticket` 立项时将当时策略版本号、准入级别、触发者、命中规则、核准范围冻结为不可变 `Mandate`。
- **策略中途变更**：运行中的 Ticket 不强行中止（避免留下脏分支），但收紧剩余范围；已结束的 Ticket 收到后续人类跟帖准备唤醒时，必须调用 `reverify_mandate_for_wakeup` 对照最新 `PolicySnapshot` 逐项重验（机器人/CI 消息永不唤醒已结束 Ticket）。

### 3.4 Channel 护栏与投机静默执行（Speculative Silent Execution）
- 代码层强制校验 `ChannelGuard.send()`：
  - 仅放行 `confirm`（每 Ticket 至多 1 条）、`deliver`（仅 `READY/CLOSED` 状态）、`blocked_ask`（仅 `BLOCKED` 状态且单一结构化问题）、`answer`（绑定原 `trigger_id`）。
  - 同步 IM 信道硬性上限 **`≤100` 词**，禁止分号拼接长句；详细 diff/日志/对比方案统一沉降到异步 GitHub PR 或 Forge 控制台。
  - **投机静默执行**：对于报错排查等根因未明的主动规则，立项不发回执，后台先尝试复现修复；验证通过才首次发交付消息，无法复现则静默关闭（`SILENT_DROPPED`），人类零打扰。

---

## 第四卷：双层调度、上下文缓存与角色工具裁剪（`weflow/orchestration/`）

1. **单常驻 `Router` + 多隔离 `Worker`**：
   - `Router` 永不亲自执行重耗时工具，分派指令限制 **`<30` 词**，非阻塞并支持密集事件自动批处理（Batching，利用模型 Prefill 并行把均摊决策耗时从 6.4s 压至 1.6s）。
   - **多对多订阅直通（Fast-Path）**：Ticket 立项自动订阅源头群 Thread，Worker 提 PR 后自动订阅 PR Thread；后续评论与 CI 状态直通订阅该 Thread 的所有 Worker，省去 Router 重复转发与约 **37%** 读缓存 Token。
   - **Worker 范围交回（Handback）**：直通跟帖若偏离原 `Mandate`（例如修超时顺便要求改分页），由熟悉代码上下文的 Worker 主动交回 `Eval` 重新立项，严防需求蔓延。
2. **`Inline & Spill` 链式召回对象图（`InlineSpillGraph`）**：
   - 任何超长消息或工具输出（生产默认阈值 `GRASS_TOOL_SPILL_MAX_CHARS=6000`）原子写入磁盘 `data/tool_spills/<spill_id>.txt`，会话内只注入 **首尾预览 + 总字数 + `spill_id` + 下一跳关联对象 ID（`next_hop_ids`）**，模型按需沿引用图逐跳展开，永不撑爆 32K 本地备援窗口。
3. **角色动态工具裁剪（`RoleToolPruner` / 生产已部署 `agent/tool_pruner.py`）**：
   - 严格保持 `scoped ⊆ allowed_tools`（永不突破 `AgentProfile` 权限边界）；针对内部研发群 `["*"]` 的 95+ 工具集，按意图动态裁剪至 **12–22 个**核心+领域工具；问及「有哪些工具」自动跳过裁剪以保证自知接地。

---

## 第五卷：多模态内容生产层 —— Toonflow 架构映射（`weflow/media/`）

面向 `.18` 自建的 **ComfyUI (`:8400`, GPU 3)**、**`spartina-video-mcp (:8010)`** 与 **`Story` / `spartina-video-engine`**，v4.0 引入 Toonflow 四大支柱：
1. **Asset 层（`MediaAsset`）**：角色脸型/服装、场景空间、品牌视觉规范全部固化为带版本号的不可变参考锚点；明确区分 `user_fact`（人类确认事实）与 `ai_candidate`（AI 候选），代码层禁止 AI 静默覆盖 `user_fact`。
2. **Canvas DAG 层（`ToonflowMediaCanvas`）**：以有向无环图记录 `Setting → AssetRef → RenderShot → Assembly` 依赖；上游任意一镜改动调用 `mark_upstream_changed()`，**仅把受影响的下游节点标脏（`stale=True`）**，未受影响分镜直接复用，杜绝整集重渲。
3. **Task-Identity 媒体任务状态机（`MediaTask`）**：严格拆分为 `DRAFT_PENDING_CONFIRM → SUBMITTED → RUNNING → GENERATED_UNVERIFIED → ADOPTED | REJECTED | FAILED_REFUNDED`，未获显式算力预算确认（`user_confirmed=True`）禁止向 ComfyUI 提交；未通过人工/QC 复核的产物绝不进入下游画布。
4. **三层规则分工**：参数校验/幂等/文件校验/预算闸写进 **Code**；每轮必须遵守的确认与状态纪律写进 **System Prompt**；分镜脚本/运镜/行业视觉规范写进按需加载的 **Skill**。

---

## 第六卷：三层高可用 LLM 算力底座（`.18` + 西北大学 `c3dgx0` + `.141` RTX A5000）

| 层级 | 节点与端点 | 模型与推理引擎 | 上下文 / 思考模式 | 角色与实测特征 |
|---|---|---|---|---|
| **Tier 1 主力** | 西北大学 `c3dgx0` → Windows EasyConnect 反向隧道 → `.18` Caddy `https://192.168.51.18:19443/v1` | `nvidia/Qwen3.8-Flash-Next-FP4-Local` (vLLM) | **262,144** / `reasoning_effort=xhigh` / 严格 CA 校验 | 生产主力；64 次完整推理 **100% HTTP 200**，p50=6.03s，零错误 |
| **Tier 2 高速局域网备援** | `.141` (`w-Precision-7960-Tower`, RTX A5000 24GB + **256GB 8通道 DDR5** + Xeon w5-3423 AMX) → `http://10.33.112.141:18085/v1` | **`Qwen4-35B-A3B` (`UD-Q4_K_M`)** on **Strata `v0.2.28` (`strata-q4-lite` CUDA 13)** | **262,144** / FP16 KV 流式 (`--kv-resident 32768`) / **`--ple-io ram`** / **MTP 草稿层 (`--spec 3`)** | 按实证成功方案部署：动态热专家缓存池 + 20B PLE 表锁入 256GB 内存零磁盘 I/O + MTP 投机解码，突破 `llama.cpp` 瓶颈 |
| **Tier 3 本机兜底** | `.18` 本机 loopback `:8763` / `:8762` | `Qwen3.8-27B Q4_K_M` (`:8763`) & `Qwen3-Coder-30B-A3B` (`:8762`) | 32,768 / `enable_thinking=false` | 校园 VPN 与局域网双断时的最后防线，零外部依赖 |

- **双向互备与零重启热切换**：Forge (`POST /api/models/routing-mode`) 与 Grass (`POST /api/v1/agent/llm_mode`) 支持 `flash_primary` / `local_primary` / `local_only` 毫秒级热切换 + 熔断器（`cooldown=45s`, `threshold=1`）+ 32K 备援窗口溢出的 `413` 显式保护（绝不静默截断）。

---

## 第七卷：与 `The Forge` 无缝有机融合（`.18` 生产已上线验证）

v4.0 在 `.18` 生产环境通过四大契约打通 `The Grass Agent (:8900)`、`The Forge (:8767/:8030)`、`OpenCode (:8999)` 与自建媒体服务（`ComfyUI :8400` / `spartina-video-mcp :8010`）：

1. **统一 OpenAI 容灾代理（Forge `GET /v1/models` + `POST /v1/chat/completions`）**：
   - 双认证（`X-Forge-Token` 或标准 `Authorization: Bearer`），支持 `stream=True` SSE 与 `tools`，底层直连 `FailoverOpenAIGateway`。
   - **立竿见影的红利**：已将 `.18` 的 **OpenCode (`:8999`)** 接入 `forge-gateway/qwen38-flash-next`（保留 `local-qwen` 备份与 `opencode.json.bak-m2-20261207`），编码上下文从 **4K 暴涨至 262K**（64×）且天然继承自动容灾与零重启热切！
2. **双向 Google A2A 异步总线**：
   - 双方均暴露标准 `GET /.well-known/agent.json`。
   - Grass 通过 Forge `POST /a2a/tasks/send`（或 MCP `forge_a2a_dispatch`）派单，Forge 自动补全 `p12_` 认领前缀并持久化 `callback_url`，彻底消灭脆弱前缀硬编码。
   - Forge `worker_daemon.py` 在 `q.complete()` 后通过非阻塞线程向 Grass `POST /a2a/webhook` 发送 **HMAC-SHA256 签名（`X-Forge-Signature`）** 终态推送，Grass 自动入库 `forge_review`、记录通知并完成 **Tech-to-Client 人话翻译**，彻底淘汰 15 秒阻塞轮询！
3. **媒体与工作流 MCP 桥接（Forge MCP `:8030`）**：
   - 新增只读安全工具 `forge_media_health`（实时探测 ComfyUI `:8400` 显存/队列与 `spartina-video-mcp :8010`）与 `forge_media_list_workflows`，为后续 Toonflow Canvas 媒体编排铺平道路。
4. **Grass M1 生产升级（已合并部署于 `/data/yingda/grass` `main`）**：
   - `agent/tool_pruner.py`（角色动态裁剪 + `Inline & Spill` 落盘卡片）、`context_max_tokens: 3000 → 24000`、`MAX_TOOL_ROUNDS: 3 → 8`、`processor/debounce.py`（Fast-Path `EvalGate` + `AdaptiveBurstDebouncer`），全部配备环境变量一键热回退开关。

---

## 第八卷：忠实对齐 Yingda 组织架构本意 —— 三元分工、Grass V1.2 演进与 Forge Console 重塑

技术可扩展性（Scalability）充分借鉴 DeepSeek Harness、Toonflow 与业界前沿开源范式，但在**产品本意、职责边界与管理界面克制原则**上严格忠实于 Yingda 的组织架构设计：

### 8.1 米草科技三大核心系统职责边界（绝不互相吞并）
| 核心系统 | 产品定位 | 核心动作 | 明确边界（绝不越界） |
|---|---|---|---|
| **Grass（小草，`:8900`）** | **Organization Intelligence Assistant（组织信息官）** | `Read & Report`（`Query / Retrieve / Summarize / Notify`） | 仅读取授权的组织项目/GitHub/Forge/CRM/GPU/知识库并主动汇报；**默认不修改代码、不发营销邮件、不执行任意 Shell**；已落地 V1.1（品牌形象 + 6 项目同步 + 分层记忆隔离 + 投递回执），V1.2 演进独立 Linux `grass` 只读服务账户、GitHub App 只读接入与 L1–L4 四层渐进检索 |
| **Forge（`:3001` / `:8767`）** | **24h Continuous Production Platform（持续生产中心）** | `Schedule & Execute`（One-time / Scheduled / Continuous 任务） | 统一管理商业软文、短视频、客户开发、邮件运营、科研实验监控与代码任务的 Task/Executor/Project/Artifact/Timeline；不接管各专业模型内部实现，通过标准 MCP 与 A2A 调度专业 Agent 与确定性程序 |
| **Organization Data Hub** | **Federated Organization Data Layer（联邦式组织数据层）** | `Discover & Retrieve`（零冗余搬迁，统一 `project_id` 目录） | 跨越 Ubuntu `.18`、Windows 工作站、GitHub、Vercel 与业务库，分为 Organization Registry / Operational DB / Knowledge Store / Artifact Store / Event Store 五类权威数据源，Grass 消费事实、Forge 产出新事实 |

### 8.2 三大人类管理控制台克制原则 & Phase C Forge Console UI 重塑
遵循「不堆砌臃肿多套 GUI，仅保留 **Grass Console**、**Forge Console** 与**内嵌于 Forge 的 Infrastructure Console**」原则，我们对 `http://192.168.51.18:3001` 完成了全栈视觉冷读与生产级重塑：
- **根治暗黑/浅色 CSS 碰撞与不可见标题**：消除 `globals.css` 未分层 `body` 规则覆盖 Tailwind 工具类的致命缺陷，引入 **Daylight Porcelain（默认浅色）+ Obsidian Dark（一键切换、AAA 徽章对比度校准）** 设计 Token 体系。
- **Linear / Vercel / Trigger.dev 级侧边栏应用壳（`AppShell`）**：彻底淘汰拥挤顶栏与重叠「更多 ▾」菜单，按「核心控制 / 持续生产 / 基础设施」三组收束全部路由，顶栏与侧栏底部实时展示主力 LLM（`qwen38-flash-next · 256K`）与 GPU 空闲数，并一键直达 `Grass 小草助手 (:8900/ui)`。
- **消除陈旧硬编码与工程噪声**：总览页将写死的 `LLM: llama.cpp :8762` 替换为实时 `/api/infra/overview` 脉搏条；`/progress` 与 `/tasks` 完成语义徽章、中文相对时间、防列头竖排换行与可折叠原始遥测重绘（仍严格遵守「无遥测不推算进度、完成不代表已验收」的真实性铁律）；`/opencode` 增加已注册工作区智能首选、加载遮罩与新窗口兜底；`/chat` 修正默认模型文案。
- **落地第 3 控制台支柱 `/infra`（算力与模型基础设施）**：基于新增的 `GET /api/infra/overview`（5s 缓存并行探活），一站式提供 **三层 LLM 零停机热切换交互按钮**、**10× RTX 3090 显存/算力/温度网格**、以及 **Forge / OpenCode / Grass A2A / ComfyUI / Video MCP / `.141` Strata Qwen4** 全链路实时健康监控。

---

## 第九卷：开源工程验证与回滚清单

### 8.1 本地开源包 10 大端到端场景验证
```bash
python -m pytest tests/test_weflow_v4_e2e.py -v
```
覆盖：(1) DM 碎句防抖与抢占；(2) Reply-DAG 与环境流局部性；(3) DeepSeek Gate + Observe/Auto/Off 三档；(4) Router↔Worker 订阅直通与 Worker Handback；(5) 策略变更后已关闭 Ticket 唤醒重验；(6) Channel 100 词上限与投机静默执行；(7) `Inline & Spill` 链式召回与角色工具裁剪；(8) 三域 RBAC 物理防火墙；(9) Toonflow 不可变资产、DAG 局部标脏与任务身份状态机；(10) 三层 LLM 容灾热切与 Google A2A HMAC 签名。

### 8.2 `.18` 生产可随时回退矩阵
- **Layer 0（零重启热切 LLM）**：`POST /api/models/routing-mode` / `POST /api/v1/agent/llm_mode`（`flash_primary` ↔ `local_primary` ↔ `local_only`）。
- **Layer 1（环境变量热开关）**：`/etc/grass-agent.env` 中设 `GRASS_ROLE_TOOL_SCOPING=0`、`GRASS_TOOL_SPILL_MAX_CHARS=0`、`GRASS_MAX_TOOL_ROUNDS=3`、`GRASS_DM_DEBOUNCE_ENABLED=0`。
- **Layer 2（OpenCode 一键还原）**：`cp /home/yingda/.config/opencode/opencode.json.bak-m2-20261207 /home/yingda/.config/opencode/opencode.json && sudo systemctl restart forge-opencode-web`。
- **Layer 3（Git 完整回退）**：Forge `git checkout pre-ui-v4-redesign-20261207`（仅回退 Phase C 前端与 `/infra`）或 `pre-m2-forge-fusion-20261207`（回退至 M2 前）；Grass `/data/yingda/grass/deploy/ubuntu/rollback.sh`（或 `pre-m1-m2-harness-20261207`）。


---

## 十二、v4.2 Phase D 演进：.141 原生 1M 上下文 Strata 底座 + 真实 B2B 工作流迁移至 Forge + Co-Driver 协同架构（已实测上线）

### 12.1 算力底座突破：.141 RTX A5000 Strata `Qwen4-35B-A3B` 升级至理论极限原生 **1,048,576 (1M) 上下文**
- **GGUF 权重实测验证**：解析 `trunk40.gguf` 元数据证实 `qwen4exp.context_length = 1048576`（原生 1M 上下文，结合 Gated DeltaNet + Qwen Sparse Attention `head_count_kv = 2`，无需任何 YaRN 降质插值）。
- **物理资源账本（24GB VRAM + 256GB DDR5）**：
  - 全精度 FP16 KV Cache 在 1M 上下文下仅占用 **20.00 GiB 页锁定主存**（`--kv fp16 --kv-resident 32768 --ple-io ram`），显存占用维持 **21,906 / 24,564 MiB**（仍余 2.2 GiB 显存、195 GiB 可用内存），保留 7,812 个 GPU 常驻专家与 8.05 GiB 锁页内存互补层，**零 SSD 读取**。
- **跨机实测基准（`.18` → `http://10.33.112.141:18085/v1/chat/completions`）**：
  - 短提示解码：**135.4 tok/s** 引擎纯解码（120.7 tok/s 跨机端到端 HTTP），MTP 接受率 76.8%（149/194），专家缓存命中率 95.3%。
  - **81,324-Token 大海捞针长上下文实测**（超越 32K 显存驻留窗口 2.5 倍，真实触发页锁定 RAM KV 流式读取）：Prefill **2,801.7 tok/s**（总耗时 29.33s），81K 上下文下解码仍达 **90.1 tok/s**，埋藏于第 ~2,800 token 的验证码 **`SPARTINA-HONGMEIREN-1M-CTX-948271` 100% 精准召回**。
- **三层故障切换与 EasyConnect 免疫**：通过可一键回滚的 systemd drop-in (`v156-qwen4-1m-tier.conf`) 将 `qwen4-a5000 (1M Native)` 接入 Tier-2 自动回退链（`qwen38-flash-next 262K` → `qwen4-a5000 1M Native` → `qwen38-27b 32K` → `qwen3-coder 32K`），并在 `packages/model_gateway/failover.py` 中精准识别 `.18:19443` 网关 `503 windows_easyconnect_relay_unavailable`，使 Windows 重启或 EasyConnect 短时抖动完全不影响 Forge 持续执行；同时 OpenCode (`:8999`) 已解锁 `forge-gateway/qwen4-a5000 (1,048,576 ctx)`。

### 12.2 真实 B2B 工作流迁移至 Forge（基于 7,769 行艾岚岛红美人实战复盘）
针对旧工作流中「人工在 ChatGPT 与本地 TRAE-CN 间复制粘贴 600 行 `# EXECUTE` 提示词」「单一微信扫码阻塞导致整条研发线停工」「后端测试通过与原生模拟器通过混报」「V1.3 235 → V1.4 229 指标静默漂移」「对客汇报与内部成本/IP 路径混杂泄露」等真实痛点，在 `.18` Forge 上新增 100% 向后兼容的 **`packages/b2b_control.py`** 与 **`/projects`** 控制台：
1. **多项目 B2B 托管矩阵与 V1.6 20 字段 `status.json` 契约**：支持 `Spartina Fresh` / `Spartina Growth` / `Spartina Commerce` / `Platform` 四大 Playbook 模板一键孵化新 B2B 项目（预置 `hongmeiren` 艾岚岛红美人 V1.5 真实基线、`jinhong-crm` M3.1、`spartina-forge`、`spartina-studio`）。
2. **结构化 `EXECUTE` Mission DAG + 阻塞自动分流**：提交含 `idempotency_key` 与 `human_gate` 的多阶段任务，人工门禁（`wechat_qr` / `appid` / `spend_approval` / `client_confirm` / `oauth_connect` / `prod_publish`）自动归入**统一人工决策收件箱**，所有非阻塞阶段保持 `runnable` 并行推进。
3. **四级诚实测试台账与自动指标漂移告警**：物理隔离 `backend_api` / `static_compile` / `browser_preview` / `native_simulator` / `visual_qa` 五个层级；拒绝用 `PREVIEW_TEST` 冒充原生模拟器通过，并在无对账说明的 PASS 下滑时自动触发 `DRIFT ALERT`。
4. **Co-Driver 租约围栏 + 共享黑板 + AgentContinue v4.1.0 零复制接入**：
   - 分支/Worktree 原子租约（Lease Fencing）防止外部 ChatGPT/Dot 与本地 Qwen3.8/Qwen4-1M 并发覆写；
   - 安装 `/usr/local/bin/forge-ctl`（JSON CLI，当日即可通过 AgentContinue Windows Bridge 的 `ssh_exec` 驱动 Forge）+ 注册 7 个原生 MCP 工具（`forge_b2b_*`，同时暴露于 stdio 与 Streamable HTTP `/mcp`）；
   - 控制台一键生成带确定性 `stopMarkers`（`[FORGE_MILESTONE_COMPLETE:<id>]`、`[FORGE_NEEDS_HUMAN:<id>]`）的 Dot 协同提示词包。
5. **Grass V1.2.1 双受众 RBAC 播报隔离**：`GET /api/v1/projects/{id}/report?audience=client|internal` 自动剥离对客版中的内网 IP、服务器路径、云成本报价、开发工具扫码细节与 Owner 内部阻塞，确保 Grass 只读播报边界绝对安全。

### 12.3 回滚保障（Layer 0–3）
- **Layer 0（零停机热切）**：`POST /api/models/routing-mode` 或 Forge Console `/infra` 页面一键切换。
- **Layer 1（1M Tier-2 开关回退）**：删除 `/etc/systemd/system/forge-*.service.d/v156-qwen4-1m-tier.conf` 并 `systemctl daemon-reload`。
- **Layer 2（.141 Strata 上下文回退）**：恢复 `/opt/qwen4-strata/control/qwen4.json.bak-256k` 与 `strata-qwen4-a5000.service.bak-256k`。
- **Layer 3（Git 完整回退）**：Forge `git checkout pre-phase-d-forge-20261207`（或 `pre-ui-v4-redesign-20261207` / `pre-m2-forge-fusion-20261207`）。


---

## 十三、v4.3 Phase E 演进：吸收腾讯 LoopForge 工程级 RSI + 打通 B 端与 C 端 (`studio.spartina.tech`) 双引擎商业飞轮

### 13.1 深度对标腾讯开源 `LoopForge` (`github.com/Tencent/LoopForge`) 的五项落地吸收
腾讯轻量云团队用 LoopForge 支撑内部 20+ 业务、单月 200+ 需求交付并用它 24 小时维护自身仓库，其与 DeepSeek `dsh-superagent` 相比最关键的跃迁在于**“把人的工程好习惯沉淀成带硬门禁、可自进化的系统运行秩序”**。Spartina Forge 在 Phase E 新增 **`packages/loopforge_engine.py`**、**`/api/v1/loops/*`**、4 个 **`forge_loop_*` MCP 工具**与全新 **`/loops`** 控制台，完整吸收其五大核心机制：
1. **五层解耦 SOP 蓝图（岗位角色 / 流程拓扑 / 执行引擎 / 运行沙箱 / 交付契约）** + **三挡权限模式**（`confirm_every` 每次确认 / `smart_delegate` 独立无工具风险代批 / `auto_bounded` 授权边界直通）。
2. **内环 0-Token 客观脚本门禁**：绝不听信模型自称“我测过了”，只认编译器、单测、密钥扫描与 4K 分辨率校验脚本的 `Exit Code = 0`，未过关自动携带实证日志打回上游节点在重试上限内自愈。
3. **主副驾随时介入（Pause / Resume / Takeover）**：人类运维可在任意 SOP 运行轨迹上执行「暂停介入 → 修改 → 恢复续跑」或「直接接管」，不破坏现场上下文。
4. **外环工程级 RSI（Recursive Self-Improvement 递归自进化）**：每次运行结束后自动基于门禁结果与返工次数计算 `0–100` 健康度评分，面向 `quality_gate / role_rule / sop_topology` 三类目标自动开出结构化「改进处方」；人工审阅后点击 **「一键应用处方」** 即原子升级 SOP 版本（`v1 → v2 → ...`）并同步写入项目黑板，实现“单次运行靠内环改对代码，跨次运行靠外环改强流程”。
5. **八环错峰定时自转 + 队列水位刹车片（Watermark Brake）**：“敢于回答「本轮无事可做」才靠谱”——除 LoopForge 经典 5 环研发自举（09:00 只读调研、整点禁 LGTM 初审、半点 Bot CI 自愈、02:00 只增单测、周一 03:00 满 10 刹车架构守护）外，原创接入 **3 环 Spartina Studio C 端视觉与站群自转工厂**（04:00 4K 壁纸+壳配对、08:00 站群冷读巡检、10:00 IG/Pinterest 短视频），待审队列达到水位上限立刻 0-Token 熔断停手。

### 13.2 C 端旗舰 `Spartina Studio` (`https://studio.spartina.tech/zh/wallpapers`) 冷读诊断与双引擎未来路线
通过真实浏览器逐页冷读 `studio.spartina.tech`（仓库 `Yingda-Yu/wallmock-storefront@ba09daa`，PR #88），识别出 4 项最核心的 C 端商业卡点与 Forge 闭环解法：
- **现状亮点**：温暖高端极简视觉定位（「同一设计。由内而外。」），已上线 10 大主题 160 款壁纸预览（0 死图）、Live 3D Case Studio（iPhone 15/17 实时旋转）与 5 款真实供应商壳预览；且 `.18` ComfyUI `:8400` 已就绪 `flux1-krea-dev`、`hidream_i1_full`、`qwen_image_2512`、`hunyuan_3d_v2.1`、`wan2.2_14B`、`ltx-2.3-22b` 完整多模态算力集群。
- **核心卡点（P0/P1）**：① **可售 SKU = 0**（壁纸不可下载、手机壳暂不可加购，IG/Pinterest 流量落地无转化）；② 预览图仅 `359×639` 非原生 4K 且缺 `blurDataURL` 导致长页滚动出现黑框占位；③ 3D Studio 仅 2 款概念图案，尚未打通 160 款壁纸库同图案配对；④ 缺少持续 15s 种草短视频供给。
- **Spartina 未来双引擎战略（一套 Forge + 1M Strata + LoopForge 底座同时驱动 B/C 两端）**：
  - **B 端现金流引擎（Spartina Fresh + Growth）**：`HongMeiRen`（已验证推送至 `Spartina-Technology/HongMeiRen` 167MB，冲刺前 10 笔真实成交）+ `JinHong CRM / Universal Email MCP` → 用标准化 Playbook 复制 5→30→100 家果园与工业外贸客户，赚取实施费 + 佣金现金流。
  - **C 端高毛利品牌引擎（Spartina Studio / Commerce）**：用 `.18` 空闲 3090 算力 + LoopForge C 端 3 环 SOP 夜间自动产出 **原生 4K 壁纸 + 3D 手机壳 UV 套装 + 15s IG/Pinterest Reels**，优先跑通「4K 壁纸 Club 邮箱解锁留资 → Printful/Gelato POD 配套手机壳 Stripe 真实结账」的首 10 单 C 端闭环。


---

## 10. Phase F Deep Harness Engineering (v4.4 — Live on `.18` Forge `544d1ca` + `.141` Strata)

Directly aligned to real production deployment & data-feedback priorities (empowering existing models with harness infrastructure instead of blind fine-tuning):

1. **Pillar 1 — Production Dataflow ETL + 4-Tier Fail-Closed RBAC Hybrid RAG (`packages/rag_engine.py`, `weflow/rag/rbac_hybrid_rag.py`)**
   - Multi-format incremental ETL (`.md`, `.txt`, `.json`, `.pdf` PyMuPDF, `.docx` python-docx) with Anthropic-style Contextual Headers and Toonflow Provenance Locking (`user_fact > verified_system > ai_candidate`).
   - **924 / 924 chunks 100% embedded** via live `.18` `bge-m3 (:8764)` + SQLite FTS5 CJK-bigram BM25 + RRF + `bge-m3` Semantic Intent Router.
   - 4-tier storage-level RBAC (`public_client`, `welcoming_showcase` 迎宾群, `private_company`, `internal_dev`), empirically calibrated **0-token Hard Abstention Gate (`0.64`)**, 5 deterministic policy guardrails + Post-Gen Numeric Faithfulness audit + SQLite audit log.
2. **Pillar 2 — SOTA Multimodal Graphic-Text Co-Editing Studio (`packages/multimodal_studio.py`)**
   - Multi-GPU ComfyUI Pool Load Balancer (`:8401` GPU#0 / `:8402` GPU#2 / `:8400` GPU#3) running Yingda's installed **`Z-Image-Turbo` (8-step)**, **`Qwen-Image-2512` (4-step Lightning)**, **`Qwen-Image-Edit-2511 FP8` (4-step Lightning — `27.33s` on 24 GB RTX 3090!)**, and **`FireRed-Image-Edit-1.1` (8-step)** + `no_ai_allowed` immutable real-photo anchor protection.
   - **Playwright Chromium `156`** HTML/CSS -> 2x Retina editorial posters (Xiaohongshu 3-slide carousel, WeChat OA 16:9 + Wenyan inline-CSS HTML, Instagram 4:5, LinkedIn 1.91:1 executive split card, Pinterest 2:3) in `5.56s`.
   - **Two-Stage `.141 Qwen4-35B-A3B` Vision Loop**: Stage-1 scene understanding + Stage-2 Post-Render Visual QC (**live score `92/100 PASS`** on `camp_20261207_230600_bef206aa`).
3. **Pillar 3 — Cross-Platform Social Publishing Adapters (`packages/distribution/adapters/`, `weflow/distribution/social_adapters.py`)**
   - Added **WeChat OA (`25`, native drafts + mandatory 2025-07 AI disclosure)**, **Xiaohongshu (`29`, 20-char/ad-law guard + 1-click Creator Studio export pack + optional controlled bridge)**, **Instagram (`03`, Graph API v22.0 3-step container + public HTTPS check)**, **Pinterest (`08`, v5 pins)**, upgraded **LinkedIn (`01`, native binary image upload)**, and added LoopForge Queue-Depth Watermark Brake (**12 total registered adapters**).
4. **Pillar 4 — Multi-Agent Concurrent Git/AST Worktree Coordinator & Bors Merge Queue (`packages/workspace_manager/concurrent_coordinator.py`, `weflow/git_pool/concurrent_coordinator.py`)**
   - Spec-First Footprint & Python AST Symbol Leases + per-repo `fcntl.flock` mutex + DeepSeek-style peer commit broadcast + zero-touch `git merge-tree --write-tree` + **Cross-File Python AST Semantic Arity Gate** + Bors sequential rebase / 0-token verify gate / `conflict_heal_packet` auto-eject.
5. **Verification**: **148 / 148 Forge unit & integration tests** passing on `.18`, **20 / 20 WeFlow-Harness v4.4 E2E tests** passing locally, **42 Forge MCP tools**, `forge-ctl` CLI, and `/harness` Console UI visually verified in Light & Dark modes with 0 console errors.
