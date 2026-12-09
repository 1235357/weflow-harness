# WeFlow-Harness v5.15.0（The Grass Agent <-> Spartina Forge）统一超级智能体架构白皮书

> **版本**：`v5.15.0`（Apache-2.0 开源框架 · `weflow/super_harness` 五架构统一编排 · `30+` 本地 MCP 工具 · 同步 `.18` / `.141` / `.15` 生产集群）  
> **参考开源工程**：`Tencent/LoopForge`、`DeepSeek dsh-superagent`、`aliyun/ai-agent-handbook`、`Toonflow` 与 `AgentContinue`

---

## 一、 核心架构演进：为什么 `Agent = Model + Harness`？

当多节点推理底座就绪之后，真正决定交付质量与商业产出的上限在于 **Harness 控制面**：

1. **算力极简收敛（双擎 Qwen3.8-Flash-Next 262K 互备）**
   - 仅保留两个常驻大模型节点：**主节点 `.18:19443`**（`nvidia/Qwen3.8-Flash-Next-FP4-Local`，262K 上下文）与 **热备节点 `.141:18085`**（`RTX A5000 24GB + 250GB DDR5 RAM` Strata 异构推理 `Qwen3.8-Flash-Next-UD-Q5_K_XL`，262K + Vision）。
   - 向量模型 `bge-m3` (`:8764`) 迁移至纯 CPU 运行（`CUDA_VISIBLE_DEVICES=` + `-ngl 0`），停用旧常驻本地 LLM (`:8761/:8762/:8763`)，释放 `.18` RTX 3090 显存用于 ComfyUI 多模态图像/视频与科研任务。

2. **五大开源架构深度融合（`weflow/super_harness` & `packages/autonomous_mission_hub.py`）**
   - **DeepSeek Harness / Super-agent**：`Source -> Trigger -> Thread -> Eval(Gate) -> Ticket -> Channel` 事件驱动流水线与 Inline/Spill 上下文管理。
   - **Tencent LoopForge**：`WatermarkBrake` 水位制动开关 + 五环 SOP 编排 + `0-Token` 客观脚本门禁 + RSI 复盘处方自愈。
   - **Alibaba AI Agent Handbook**：围绕每个自驱发现机会建立 `Constrain -> Verify -> Correct` 三重护栏与 AgentOps 轨迹闭环。
   - **Toonflow DeliverableLedger**：按真实交付产物形态统一归类 `code`（代码/小程序）、`video`（Video MCP / 短视频成片）、`image`（ComfyUI / 海报/壁纸）、`grass`（微信群上下文与 `@雨影` 汇报）。
   - **Grass 微信协同窗口**：支持 UIA `Group Chat History` / `ChatRecordItemView` 转发聊天记录解析、同群最新 N 条升序上下文注入、`@雨影\u2005` 主动群汇报与极简频道表达（Channel Brevity）。

---

## 二、 开源仓（`weflow/`）与 Spartina Forge 生产集群对照

| 领域 | 开源模块 (`WeFlow-Harness v5.15.0`) | 生产实装 (`.18` Forge + `Grass` + `.141` + `.15` + Win) |
| :--- | :--- | :--- |
| **五架构自驱引擎与交付台账** | `weflow/super_harness/engine.py` | `spartina-forge/packages/autonomous_mission_hub.py` (`/api/v1/hub/summary`) |
| **双擎 262K 容灾路由** | `weflow/edge_offload.py` + `models.py` | `spartina-forge/packages/model_router.py` (`qwen38-flash-next` ↔ `qwen38-a5000`) |
| **转发聊天记录 & `@mention` 引擎** | `parse_forwarded_chat_history` / `format_mention_prefix` | `grass/gateway/chat_meta.py` + `sender.py` + `agent/chat_context.py` (`query_recent`) |
| **4 级 RBAC Hybrid RAG** | `weflow/rag/engine.py` | `spartina-forge/packages/rag_engine.py` (`bge-m3` CPU `:8764` + FTS5) |
| **闭环多模态 & C 端工厂** | `weflow/multimodal/` + `weflow/c_end_studio/` | `spartina-forge/packages/phase_f_studio.py` + ComfyUI `:8400` + Video MCP `:8018` |
| **并发 Git Worktree 自愈** | `weflow/git_pool/coordinator.py` | `spartina-forge/packages/git_pool.py` + AgentContinue 联邦队列 |
| **Win32/UIA 微信驱动与瘦边缘守护** | `weflow/wechat/` + `edge_heartbeat.py` | Windows UIA 网关 `:18765` + 极轻量 Python `-S` 心跳守护 |

---

## 三、 视觉优先一体化控制台与内嵌 Grass BFF

Spartina Forge 控制台（`:3001`）已升级为面向用户的可视化控制台：
- **六大主工作台**：`总览 /`（`按项目视图` ⇄ `按交付形式` 自由切换 + 5 步流水线 + `主动找活` + `@雨影` 汇报）、`项目视图 /projects`、`交付工坊 /studio`（代码/视频/图片/Grass 四类可视画廊）、`Grass 小草 /grass`（通过 Next.js 服务端 BFF `/api/grass/*` 安全内嵌，彻底消除 `:8900` 直连拒绝与原生 `window.prompt()` 弹窗）、`自动进化 /loops`、`双擎算力 /infra`（双 LLM 卡片 + 10× RTX 3090 显存条形图）。
- **渐进式说明（`<InfoTip />`）**：大段架构解释全部收纳到悬浮 `?` 气泡中，保持首屏清爽直观。

---

## 四、 快速验证命令

```bash
# 本地开源测试套件
pytest -q tests

# 统一超级智能体专项验证
pytest -q tests/test_v515_unified_super_harness.py
```
