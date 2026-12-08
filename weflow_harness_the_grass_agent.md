# WeFlow-Harness v5.2.0 (The Grass Agent <-> Spartina Forge) 深度架构与工程落地白皮书

> **版本**：`v5.2.0`（可运行开源生产级框架 · `24` 项本地 MCP 工具 · `49/49` 无 Mock 测试通过 · `.18` / `.141` 集群 `52` 项生产 MCP 工具实装同步版）  
> **参考工程体系**：`aliyun/ai-agent-handbook`（全生命周期 `Agent = Model + Harness`）、`Tencent/LoopForge`（分权 SOP + `0-Token` 确定性门禁 + 受控 RSI）、`DeepSeek dsh-superagent`（事件驱动极速路由与有向无环图编排）与 `studio.spartina.tech`（C 端数字商品与系列短视频增长引擎）

---

## 一、 核心认知升级：为什么 `Agent = Model + Harness`？

当底层推理基础设施（`.18` 262K `Qwen3.8-Flash-Next` + 10× RTX 3090 节点与 `.141` RTX A5000 1M 原生上下文 `Qwen4-35B-A3B` Strata + MTP + Vision）就绪之后，企业与个人开发者在**真实生产环境中最稀缺的不是继续微调权重，而是围绕模型构建工业级 Harness（驾驭系统、上下文编译引擎、安全隔离围栏与全平台连接器）**。

遵循阿里云 **《AI Agent Handbook》全生命周期五阶段体系**，WeFlow-Harness v5.2.0 从原型进化为完整的生产级 AgentOS 底座：

1. **Architecture（架构定界）**：`Agent = Model + Harness`，模型负责认知推理与工具决策，Harness 接管多租户权限边界、KV-Cache 前缀稳定性、故障切换与客观验收门禁。
2. **Build（上下文工程 · Handbook Ch. 5）**：
   - **`DynamicContextCompiler`**（`weflow/context_compiler/compiler.py`）：按「不可变系统前缀（KV-Cache 稳定哈希）→ 角色按需披露技能 → 工作区/RAG 事实 → 压缩保留近期对话」四段顺序编排，`est_tokens <= token_budget`。
   - **`ProgressiveSkillRegistry`**（`weflow/context_compiler/skills.py`）：按调用方角色（`client / welcoming / sales / dev`）、阶段（`plan / execute / verify / reply`）与意图动态披露最小必要 Skill 契约，从根源阻断向客户群暴露 `egm_gate`、`wechat_driver` 或 `git_conflict_heal` 等内部特权技能。
   - **`ScratchpadOffloader`**（`weflow/context_compiler/scratchpad.py`）：将超过阈值的长工具输出、长日志和早期历史对话自动卸载至基于 SHA-256 内容寻址的工作区文件，仅保留紧凑指针与无损切片句柄（`read_slice`）。
3. **Run（三层容灾执行内核与并发工程）**：
   - **三层异构模型路由总线**：支持 `flash_primary`（`qwen38-flash-next` → `.141` 1M `qwen4-a5000` → `qwen38-27b` → `qwen3-coder`）与 `a5000_primary` 一键切换，支持非首条/多条 `system` 消息自动合并（适配严格 Jinja 模板）与上下文溢出回退归因（`fallback_context_overflow`）。
   - **并发 Git Worktree 与跨文件 AST 冲突自愈**（`weflow/git_pool/coordinator.py`）：接口契约锁定（`pin_interface_contract`）、隔离 `git worktree` 租约、`git merge-tree` + 跨文件 Python AST 参数个数静态检查，以及三路 LLM + `0-Token pytest` 自愈合入。
4. **Govern（全链路可观测性、RBAC、EGM 门禁与微信安全红线）**：
   - **4 级 Fail-Closed RBAC Hybrid RAG 与硬护栏**（`weflow/rag/engine.py`）：SQLite WAL + FTS5 CJK-Bigram BM25 + `bge-m3` 稠密向量 RRF，在 SQL `WHERE domain IN (...)` 层物理隔离 `public_client / welcoming_showcase / private_company / internal_dev`，配合 `0.64` `0-Token` 硬拒答与 5 重隐私/报价/广告法脱敏护栏。
   - **Elephant-Goldfish Method (`EGM`) 冷审与防篡改回执门禁**（`weflow/egm/`）：规格 SHA-256 冻结（`egm-freeze`）、剥离历史草稿/概念干扰的冷审输入包（`egm-packet`）及独立 Readiness / Completion 验证回执（`egm-verify`），已穿透接入 `.18` Forge API、OpenCode 执行器与 Grass A2A/MCP 总线。
   - **个人微信纯净 Win32/UIA 超级驱动**（`weflow/wechat/`）：严格遵守**零数据库解密 / 零 SQLCipher 密钥提取 / 零 DLL 注入**安全红线，内置 `WeChatSafetyShield`（限速、随机抖动、静默时段、连续异常熔断）与**无条件资金操作硬阻断**（红包/转账全部 `FORBIDDEN_FINANCIAL` 拒绝），提供兼容 `GrassGatewayAdapter` 的本地 HTTP 网关与非侵入式 `Weixin.exe 4.x` 探针。
5. **Optimize（AgentOps 评估飞轮与受控自进化 · Handbook Ch. 13, 21, 23 + Tencent/LoopForge RSI）**：
   - **`TrajectoryStore`**（`weflow/agentops/tracer.py`）：SQLite WAL 全量记录运行轨迹 `trace` 与细粒度 `span`，入库前自动脱敏 `sk-*`、`ghp_*`、`Bearer` 凭证及内网私有 IP。
   - **`GoldenEvalFlywheel` & Controlled Self-Evolution Gate**（`weflow/agentops/eval_flywheel.py`）：一键将失败与低分 Badcase 轨迹收割为幂等 `GoldenCase` 回归集；任何 SOP 处方或策略演化必须通过严格门禁——`pass_rate` 不降、`rbac_violations == 0`、`guardrail_regressions == 0`、且平均 Token 膨胀 `<= 25%` 才允许 `PROMOTE`，否则强制 `REJECT_ROLLBACK`。

---

## 二、 B 端全流程与 C 端（`studio.spartina.tech`）数字商品 + 系列短视频工厂

WeFlow-Harness 同时打通 **B 端协同交付** 与 **C 端高毛利数字商品自动化增长** 两条业务线：

### 1. B 端全流程协同工作流（Co-Driver + 审批台账 + 多平台矩阵）
- 涵盖 `4` 级 RBAC 企业知识分流、Closed-Loop 多模态图文共创（`Z-Image-Turbo` / `Qwen-Image-2512` / `Qwen-Image-Edit-2511 FP8` + 实拍原图 SHA-256 密码学锁定 + `Qwen4 Vision` 品控 `>=85` 自动重排）、`REVIEW_REQUIRED` 审批台账与队列水位刹车（`NOOP_WATERMARK_BRAKE`），以及 12 平台适配器（微信公众号 `/cgi-bin/draft/add` 含 AI 标识合规、小红书一键创作包、Instagram v22、LinkedIn v2、Pinterest v5 等）。

### 2. C 端数字商品 6 大 SKU 类目与 9:16 系列短视频工厂（`weflow/c_end_studio/`）
面向 [studio.spartina.tech/zh/wallpapers](https://studio.spartina.tech/zh/wallpapers) 打造可低边际成本持续扩展的 AIGC 数字商品产线：
- **6 类标准化数字商品 SKU（`C_END_SKU_CATALOG`）**：
  1. `4k_wallpaper_drop`（9:16 + 16:9 + 21:9 多端 4K/5K 壁纸套装）
  2. `live_animated_wallpaper`（60fps 动态锁屏壁纸循环包）
  3. `printable_wall_art_set`（300 DPI 装裱印刷艺术三联画）
  4. `icon_widget_theme_pack`（iOS/Android 图标与组件美学套件）
  5. `creator_notion_template_pack`（创作者 Notion 视觉操作系统与封面集）
  6. `phone_case_merch_art`（9:16 出血线 POD 手机壳及周边衍生图库）
- **系列推广短视频编排器（`CEndSeriesVideoOrchestrator`）**：
  - 将单个 SKU Drop 自动编译为 3–5 集 `9:16` 系列短视频战役，每集包含**黄金 0–3s 强视觉钩子 + 3–9s 多设备真机联展 + 9–13s 商店导流收尾 + AI 内容合规声明 + 广告法极限词过滤**；
  - 直接生成兼容 `.18` **Spartina Video MCP (`http://127.0.0.1:8010/mcp`)** 的 `video_create_batch` 分镜脚本载荷，并支持按队列水位刹车稳妥推送草稿至 `SocialDistributionHub`。

---

## 三、 本地开源仓库（`v5.2.0`）与生产集群（`.18` / `.141`）对照总表

| 架构能力与工程模块 | 本地开源实现 (`WeFlow-Harness v5.2.0` · 24 MCP 工具) | `.18` / `.141` 生产集群落点 (`Spartina Forge` + `Grass` · 52 MCP 工具) |
| :--- | :--- | :--- |
| **动态上下文编排与按需技能披露** | `weflow/context_compiler/{compiler,skills,scratchpad}.py` | `packages/context_compiler.py` (`FORGE_DATA_ROOT/context_scratch`) |
| **AgentOps 轨迹脱敏与受控自进化** | `weflow/agentops/{tracer,eval_flywheel}.py` | `packages/agentops_flywheel.py` (`/api/v1/agentops/overview`) |
| **C 端 SKU 规划与系列推广短视频** | `weflow/c_end_studio/{catalog,series_video}.py` | `packages/c_end_studio.py` + `Spartina Video MCP (:8010/mcp)` (`/api/v1/cend/*`) |
| **组织数据流与 4 级 RBAC RAG** | `weflow/rag/engine.py` | `packages/org_dataflow.py` + `packages/rag_engine.py` (`:8764 bge-m3`) |
| **闭环多模态生图/改图/Vision/排版** | `weflow/multimodal/studio.py` | `packages/multimodal_studio.py` + 多卡 ComfyUI `:8400` + `.141` Qwen4 Vision |
| **多平台分发与审批水位刹车** | `weflow/distribution/connectors.py` | `packages/distribution/{engine,publications,adapters/*}.py` |
| **并发 Git Worktree 与 AST 冲突自愈** | `weflow/git_pool/coordinator.py` | `packages/workspace_manager/concurrent_coordinator.py` |
| **EGM 规格冻结、冷审包与防篡改回执** | `weflow/egm/{gate,packet,receipts,cli}.py` | `packages/egm/` + OpenCode & Grass A2A/MCP `egm_required` 门禁 |
| **个人微信纯净 Win32/UIA 超级驱动** | `weflow/wechat/{driver,anchor,anti_ban,backends,gateway_server}.py` | 本地 Windows 宿主网关直连 `.18` Grass `GrassGatewayAdapter` |
| **三层大模型路由与 OpenAI Harness 代理** | `weflow/harness_proxy.py` (`weflow serve`) + `weflow/forge_bridge/` | `packages/model_gateway/gateway.py` + `packages/harness_gateway.py` + `grass/agent/` |
| **MCP 协议与 Unified Studio 控制台** | `weflow/mcp_server.py` (24 tools) + `weflow/cli.py` | `packages/mcp_adapter/server.py` (52 tools on `:8030`) + Next.js Console `:3001` |

---

## 四、 极速验证与常用 CLI 命令

```bash
# 1. 运行全量 49 项零 Mock 端到端测试套件（含 Handbook Context、AgentOps 门禁、C 端系列视频、EGM 与微信驱动）
python -m pytest -v

# 2. 查看运行时状态与版本
python -m weflow.cli status

# 3. Context Engineering & AgentOps 受控演化门禁验证
python -m weflow.cli context-compile --role sales --stage execute --intent "规划 4K 壁纸 SKU 与系列推广视频"
python -m weflow.cli agentops-eval --baseline-pass 0.80 --candidate-pass 0.92

# 4. C 端数字商品 SKU 与 9:16 系列短视频脚本规划（直出 Video MCP 批次载荷）
python -m weflow.cli cend-sku-plan --ip "SpartinaAurora" --brief "极简海岸 4K 壁纸系列" --category 4k_wallpaper_drop --count 6
python -m weflow.cli cend-video-series --ip "SpartinaAurora" --brief "极简海岸 4K 壁纸系列" --episodes 4

# 5. EGM 门禁与纯净个人微信探针 / 网关
python -m weflow.cli egm-verify --root .weflow/egm_demo --stage completion --issue-receipt
python -m weflow.cli wechat-probe
python -m weflow.cli wechat-gateway --host 127.0.0.1 --port 8765 --mock

# 6. 启动 24 工具 Stdio MCP 服务 & OpenAI Harness 网关代理
python -m weflow.cli mcp
python -m weflow.cli serve --host 127.0.0.1 --port 8790
```
