# WeFlow-Harness v5.12.0 (The Grass Agent <-> Spartina Forge) 深度架构与工程落地白皮书

> **版本**：`v5.12.0`（可运行开源生产级框架 · `30` 项本地 MCP 工具 · `.18` / `.141` / `.15` 集群 `102` 项生产 MCP 工具实装同步版）  
> **参考工程体系**：`aliyun/ai-agent-handbook`（全生命周期 `Agent = Model + Harness`）、`Tencent/LoopForge`（分权 SOP + `0-Token` 确定性门禁 + 受控 RSI）、`DeepSeek dsh-superagent`（事件驱动极速路由）、`AgentContinue v4.4.0`（Multi-Assistant Connector Hub: ChatGPT/Dot + Google Gemini + Anthropic Claude + DeepSeek/Kimi/GLM/MiniMax）与 `studio.spartina.tech`（C 端数字商品与系列短视频增长引擎）

---

## 一、 核心架构演进：为什么 `Agent = Model + Harness + Federation`？

在多节点推理基础设施（`.18` 校园网关 `Qwen3.8-Flash-Next 262K xhigh` + 10× RTX 3090、`.141` `RTX A5000 24GB + 250GB RAM` 原生 `1,048,576` 上下文 `Qwen4-35B-A3B Strata`、以及 `.15` `6× RTX 3090 + 2× Tesla V100S = 208GB` 空闲算力池）就绪之后，决定系统上限的核心竞争力是 **Harness 控制面、多 Agent 联邦协同协议、以及真实用户通道的安全闭环**。

遵循阿里云 **《AI Agent Handbook》全生命周期五阶段** 与 **Tencent LoopForge** 治理哲学，WeFlow-Harness v5.3.0 构建了 12 大工程支柱：

1. **Architecture & Anti-499 三层模型路由总线**：
   - 将客户端/systemd drop-in 的 `campus_gateway` 推理超时由 `180s` 完整对齐网关上游 `300s` 限额，探针超时由 `3s` 提升至 `5s`，根除 EasyConnect 抖动或 `xhigh` 深思考导致的假 `499` 中断。
   - 支持 `flash_primary` / `a5000_primary` / `local_primary` / `local_only` 四模态热切换，具备严格 Jinja `system` 消息合并与上下文溢出自动升舱至 `.141` 1M 原生窗口。
2. **Build · 动态上下文编译器与渐进式技能披露**（`weflow/context_compiler/`）：
   - `DynamicContextCompiler` 维持 KV-Cache 前缀稳定性，`ProgressiveSkillRegistry` 按调用方角色（`client / welcoming / sales / dev`）隔离技能边界，`ScratchpadOffloader` 通过 SHA-256 指针无损卸载长文本。
3. **4 级 Fail-Closed RBAC Hybrid RAG 与硬护栏**（`weflow/rag/engine.py`）：
   - SQLite WAL + FTS5 CJK-Bigram BM25 + 稠密向量 RRF，在 SQL `WHERE domain IN (...)` 物理隔离四层域，`0.64` `0-Token` 硬拒答配合隐私/报价/广告法护栏。
4. **Elephant-Goldfish Method (`EGM`) 规格冻结与客观门禁**（`weflow/egm/`）：
   - 独立冷审包、设计/实现 SHA-256 冻结清单与防篡改完成回执（`egm-verify`），已穿透接入 Spartina Forge API、OpenCode 执行器与 Grass A2A/MCP。
5. **个人微信纯净 Win32/UIA 超级驱动 + 双域隔离 1:1 私聊 + 事件驱动主动总线**（`weflow/wechat/`）：
   - **零数据库解密 / 零 SQLCipher 密钥提取 / 零 DLL 注入**；内置 `WeChatSafetyShield` 限速/静默时段/熔断与资金操作硬阻断（`FORBIDDEN_FINANCIAL`）。
   - **v5.3 新增 `ContactDirectory`（`weflow/wechat/contact_context.py`）**：严格区分 `dm:<contact_id>`（每人 1:1 私聊隔离记忆，绝不跨客户串台）与分层 `global:internal` / `global:public` 上下文，并支持加好友通过事件（`on_friend_accepted`）自动建档私聊路由。
   - **v5.3 新增 `ProactiveEventBus`**：支持事件通配匹配（`forge.task.*`、`crm.lead.*`）、严重级别过滤、防刷屏冷却防抖（`debounce_s`）与审批拦截（`require_approval`），突破纯定时汇报限制。
6. **External Agent Federation（外部 Agent 协同认领枢纽）**（`weflow/forge_bridge/federation_client.py` & `.18` `packages/agent_federation.py`）：
   - 统一能力注册表与原子租约队列（`register -> enqueue -> claim -> heartbeat -> complete -> expired_lease_reclaim`）：
     - **ChatGPT / Dot**：通过同事自研的 **`AgentContinue v4.3.0`**（OpenAI `tunnel-client` + Windows 26 工具 MCP + `research_ssh zye-18` + Win32 Computer Use）或 Forge SSH 桥脚本 `scripts/forge-agent-bridge.py` 认领浏览器实机社媒运营任务（小红书/LinkedIn/Instagram/Facebook）。
     - **Gemini / Claude / Codex / OpenCode**：直连 Streamable-HTTP MCP（`.18:8030/mcp`，`63` 项工具）或本地 Stdio MCP（`weflow mcp`，`30` 项工具）。
7. **24/7 Autonomous RSI 自主递归探索引擎**（`packages/rsi_engine.py` & `LocalRSIEngine`）：
   - 系统空闲时自动扫描 AgentOps 异常轨迹、`:19443` `499` 健康指标、C 端 6-SKU 产能与 `.15` 空闲 208GB 算力机会，受高水位制动开关（`max_open_proposals`）保护并经过审批门禁派发至联邦任务队列。
8. **AgentOps 轨迹脱敏与受控自进化门禁**（`weflow/agentops/`）：
   - 失败轨迹自动收割 Golden Cases，策略更新必须满足零 RBAC 泄露、零护栏退化、`<= 25%` Token 膨胀方能 `PROMOTE`。
9. **闭环多模态工坊与 C 端数字商品 + 9:16 系列视频工厂**（`weflow/multimodal/`、`weflow/c_end_studio/`）：
   - 对接 `.18` 多卡 ComfyUI（Wan2.2 14B T2V/I2V、LTX-2.3 22B、Qwen-Image 2512/Edit 2511、Flux1-Krea、Hunyuan3D v2.1）、`studio.spartina.tech` 6 大数字商品 SKU 与 `Spartina Video MCP (:8010/mcp)`。
10. **受监管多平台分发与并发 Git Worktree + AST 冲突自愈**（`weflow/distribution/`、`weflow/git_pool/`）。

---

## 二、 本地开源仓（`v5.3.0`）与生产集群（`.18` / `.141` / `.15` / Windows）全量对照

| 模块领域 | 本地开源实现 (`WeFlow-Harness v5.3.0` · 30 MCP 工具) | 生产节点实装 (`Spartina Forge` + `Grass` + `Windows` · 63 MCP 工具) |
| :--- | :--- | :--- |
| **1:1 私聊双域上下文与加好友建档** | `weflow/wechat/contact_context.py` (`ContactDirectory`) | `.18` `grass/agent/contact_dm.py` (`/api/v1/contacts*`) |
| **事件驱动主动触达总线** | `weflow/wechat/contact_context.py` (`ProactiveEventBus`) | `.18` `grass/agent/event_triggers.py` (`/api/v1/events/*`) |
| **管理台认证与安全审计** | `WeChatGatewayServer` 令牌护栏 | `.18` `grass/agent/auth.py`（最小权限 `grass-auth.service` PAM 套接字） |
| **外部 Agent 联邦协同认领** | `weflow/forge_bridge/federation_client.py` (`LocalFederationHub`, `AgentFederationClient`) | `.18` `packages/agent_federation.py` + `scripts/forge-agent-bridge.py` + `AgentContinue v4.3.0` (`:39140`) |
| **24/7 Autonomous RSI 探索引擎** | `weflow/forge_bridge/federation_client.py` (`LocalRSIEngine`) | `.18` `packages/rsi_engine.py` (`/api/v1/rsi/*` + Console `/loops` 面板) |
| **三节点算力矩阵观测** | `AgentFederationClient.compatibility_matrix()` | `.18` `packages/compute_fabric.py` (`/api/v1/compute-fabric` + Console `/infra`) |
| **Context Engineering & AgentOps** | `weflow/context_compiler/` & `weflow/agentops/` | `packages/context_compiler.py` & `packages/agentops_flywheel.py` |
| **C 端 SKU & 系列推广视频工厂** | `weflow/c_end_studio/{catalog,series_video}.py` | `packages/c_end_studio.py` + `Spartina Video MCP (:8010/mcp)` |
| **LLM 路由与 Anti-499 超时加固** | `weflow/harness_proxy.py` + `FailoverRouter` | `packages/model_router.py` (300s/5s) + `.18` 7 处 systemd drop-in 同步 + Grass 300s |

---

## 三、 快速运行与 MCP 接入

```bash
# 1. 运行开源仓库全量测试套件
python -m pytest -v

# 2. 启动 30 工具 Stdio MCP 服务（供 Claude Code / OpenCode / Gemini CLI / AgentContinue 调用）
python -m weflow.cli mcp

# 3. 验证个人微信纯净驱动与本地网关
python -m weflow.cli wechat-probe
python -m weflow.cli wechat-gateway --host 127.0.0.1 --port 8765 --mock
```

---

## 四、 `v5.4.0` 升级说明（同步 Spartina Forge Phase K 与 Grass 实机强化）

- **微信身份解析与群隔离保护（`SenderIdentityResolver`）**：严格防止 UIA `is_group=False` 异常把已登记群聊误路由为免 `@` 私聊，仅对受信任 1:1 DM 开启免 `@` 触发并保留真实未知回退。
- **Grass 运行态 RSI 诊断器（`GrassRSIDiagnostician`）**：基于真实消息与项目绑定指标计算 `sender_unknown_rate`、待审批积压与仓库缺失项，仅输出 `proposal_only` 审计处方，严禁自改生产代码。
- **`AgentContinue v4.4.0` Multi-Assistant Hub 协同**：统一适配 ChatGPT/Dot、Google Gemini、Anthropic Claude、DeepSeek/Kimi/GLM/MiniMax，支持 `/readyz` 就绪探针并与 `.18` Forge Phase K Super-Agent Main Bot（11 只读工具 + 8 受控动作 + 67 MCP 工具 + 24/7 RSI 守护线程）对齐。

---

## 五、 `v5.5.0` 升级说明（同步 Spartina Forge Phase L 米草商业增长与数字分销中枢）

- **3 大事业部 × 9 大商业 Agent 统一矩阵**（`weflow/commerce/growth_engine.py`）：统一建模 `spartina_growth` / `spartina_fresh` / `spartina_commerce` 与 9 角色流水线（`Supplier / Product / Creative / Media / Distribution / Sales / Customer / Analytics / Settlement Agent`）。
- **12 个月象山红美人 + 云南四季水果接力日历**：覆盖全年时令产区衔接与高客单 B2B 企业团购线索 + `DRAFT_ONLY` 人工确认触达草稿。
- **双模单元经济模型 & 严禁虚构真实分账台账**：`UnitEconomicsCalculator` 提供 `agency_commission` 与 `direct_spread` 情景模拟；`CreativeAttributionLedger` 强制拦截 `DEMO`/`TEST`/`MOCK`/`SAMPLE` 订单并支持 Creative+Commerce RSI 实投归因蒸馏，并与 `.18` Forge Phase L（`75` 项生产 MCP 工具 + `:3001/commerce` 中枢 + `:8890` 157 条红美人视频实验室）全面同步。

---

## 六、 `v5.6.0` 升级说明（同步 Spartina Forge Phase M 全生态自愈哨兵与 `AgentContinue v4.5.0`）

- **全生态观测与真实自愈 RSI（`weflow/ecosystem/observatory.py`）**：
  - `WeChatGatewayHealthDiagnostic`：针对 Windows `:18765` 反向网关实时区分解读 `healthy_background_ready` 与 `popout_window_required`（精确定位 `window_found=false, popout_windows=0` 引发的 `409` 后台发送失败并给出双击弹出窗口自救指引）。
  - `SystemdHealthSentinel`：严格区分 `healthy`、`oneshot_idle`（定时一次性任务）、`standalone_port_active` 与真正 `failed` 服务。
  - `ResearchEnterpriseObservatory`：联动扫描 10 个活跃科研实验仓与 ComfyUI/Video Engine/Studio/Email MCP/Ophthalmic 微服务矩阵，汇总 5 通道自愈 RSI 信号。
- **`AgentContinue v4.5.0` 永久 Cloudflare Workers 中继对齐**：`AGENT_CONTINUE_V45_RELAY_SPEC` 与 `AGENT_CONTINUE_PROFILES` 全面支持 `cloudflare-worker` 永久 `https://<worker>.workers.dev/mcp`（`256 KiB` Chunking + `X-Agent-Continue-Relay: 1` 隔离），与 `.18` Forge Phase M（**82 项生产 MCP 工具** + `/infra` 四大观测新面板 + `@ecosystem` / `@research` / `@wechat`）同步。

---

## 七、 `v5.7.0` 升级说明（同步 Spartina Forge Phase N `.15` 8卡实时算力节点与音视频/壁纸商城产线）

- **轻量级 Zero-Idle-VRAM 跨节点客户端与规格（`weflow/aigc_bridge/node_worker.py`）**：
  - `NODE15_DEFAULT_SPEC` & `Node15WorkerClient`：标准库零依赖对接 `.15`（`192.168.51.15:8775`，`6x RTX 3090 + 2x Tesla V100S = 208.0 GB` 显存池），常驻 `0 MiB` 空闲显存以免阻塞 `.15` 科研训练，提供 `/health`、`/v1/telemetry`、`/v1/media/upscale-4k`（按需 CPU 4K WebP 超分 + `blurDataURL` LQIP 生成）与 `/v1/media/audio-inspect`（采样率 / peak dBFS / RMS 检查）。
- **`.18` 语音 / 音乐 / ASR / 视频引擎目录与 C 端 4K 前置门禁**：
  - `VoiceMusicVideoCatalog`：建模 `.18` `CosyVoice-300M-Instruct`（TTS）、`ACE-Step`（音乐生成）、`Whisper`（ASR）、`FFmpeg/FFprobe v7.0.2` 与 `Video Engine (:8021)` 组件就绪汇总。
  - `Storefront4KPreflightGate`：确定性 `0-Token` 门禁 `G_4K_RES_STRICT_V2`，强制校验 `>= 2160x3840` 与 `blurDataURL` 后再分发或上架 `wallmock-storefront`，并与 `.18` Forge Phase N（**90 项生产 MCP 工具** + 6 条 `/api/v1/aigc/*` 路由 + `/infra` 交互式 `.15` 4K 实测面板 + `@node15` / `@wallmock`）全面同步。

---

## 八、 `v5.8.0` 升级说明（同步 Spartina Forge Phase O 闭环自愈 RSI、Issue `#17` 双层分离与 `95` MCP 工具）

- **闭环 `0-Token` RSI 核验器（`weflow/rsi/reconciler.py`）**：新增 `ClosedLoopRSIReconciler`，基于实时 `0-Token` 谓词自动核销已自愈的 RSI 提案（如 `.15` Worker 在线、LoopForge 无待处理处方、Grass 调度连续成功、Issue `#17` 分离清单已生成）并自动解除高水位制动；同时诚实保留未解决项（如 Windows 微信未弹出独立窗口）。
- **`.15 v1.1.0` 批量 4K/Preview 分离与 `WallMockIssue17ManifestBuilder`**：`Node15WorkerClient.batch_4k_manifest` 与 `WallMockIssue17ManifestBuilder.validate_manifest_separation` 强制校验商城公开预览（`shopify_product_media`）与付费 4K 下载交付（`shopify_digital_product_delivery`）在角色、可见性与 `SHA-256` 上严格隔离。
- **`AgentContinue v4.5.0` 加固与 `.18` Forge Phase O 同步**：`AGENT_CONTINUE_V45_RELAY_SPEC` 记录 `node22_ws_hardening_commit="13231d6"`，与 `.18` Forge Phase O（**95 项生产 MCP 工具** + `/loops` 闭环核验按钮 + `/infra` Issue `#17` 实测面板）同步。

---

## 九、 `v5.9.0` 升级说明（同步 Spartina Forge Phase P Windows 实时联邦注册、零密钥 8 仓 GitHub 协同中枢与 `96` MCP 工具）

- **Windows `AgentContinue v4.5.0` 联邦心跳桥（`weflow/forge_bridge/federation_client.py` + `weflow federation-heartbeat` CLI）**：新增 `AgentContinueFederationBridge`，仅读取本机 `:39140/readyz` 公开元数据与永久 Cloudflare Workers 中继地址，将 `agentcontinue-win-v45` 实时注册至 Forge 联邦调度总线，并触发 `ClosedLoopRSIReconciler` `0-Token` 闭环核销 `rsi_agentcontinue_worker_relay_federation`。
- **零密钥 8 仓 GitHub 协同与 SPA 渲染加固**：配合 Forge Phase P 新增 `/api/v1/ecosystem/github-activity`（`96` 项生产 MCP 工具），在保持 Grass 最小权限零 PAT 隔离的前提下彻底消除 `HTTP 403` 观测盲区，并对 `/infra` SPA 状态读写进行全链路空安全加固。

---

## 十、 `v5.10.0` 升级说明（同步 Spartina Forge Phase Q 持久化联邦心跳看门狗、0 变更科研仓巡检、审批制 B2B CRM 脉冲、防抖闭环 RSI 与 `98` MCP 工具）

- **Windows 持续联邦心跳看门狗（`AgentContinueFederationBridge.send_heartbeat` / `run_heartbeat_loop` + `weflow federation-heartbeat --watch`）**：支持定时续约与 `404` 自动重注册，并写入 JSONL 运行日志；配合 Forge 侧只读中继存活探测（不伪造 `last_seen_at`）消除 `300s stale` 衰减与重复提案抖动。
- **0 变更只读科研仓巡检 & 审批隔离 B2B CRM 脉冲（`ResearchWorktreeAuditor` / `B2BCrmPulseBuilder`）**：只读比对 `git status --porcelain`（`zero_dirty_mutation=True`）产出各仓 checkpoint 建议，并以 `approval_gate_respected=True, rbac_isolated=True, external_messages_sent=0` 聚合红美人/艾岚岛、锦宏与桃源书院 B2B 脉冲队列。
- **防抖闭环 `0-Token` RSI 核销 & Console SPA RSC 加固**：`ClosedLoopRSIReconciler` 新增上述两项 `0-Token` 核验谓词与重复提案 `superseded` 折叠机制；与 `.18` Forge Phase Q（**98 项生产 MCP 工具** + `/loops` ↔ `/infra` 单跳无中止路由）全面同步。

---

## 十一、 `v5.11.0` 升级说明（同步 Spartina Forge Phase R · Grass PR `#1` 零密钥代理自愈、`AgentContinue v4.6.0` 对齐与移动端抽屉修复）

- **Grass 零密钥 Forge GitHub 代理自愈（`ForgeZeroSecretGitHubProxy`）**：配合 `Spartina-Technology/Grass` PR `#1` 在保持 `grass` 最小权限、零 GitHub PAT 的前提下，通过 `GET /api/v1/ecosystem/github-activity` 消除每 30 分钟 `HTTP 403` 采集报错并产出真实 `ActivityRecord`（Forge `grass_github_connector_error` 自动归 `False`）。
- **`AgentContinue v4.6.0` 安全边界与智能授权策略对齐（`AGENT_CONTINUE_V46_RELAY_SPEC` + `DotAutoAllowSafetyPolicy`）**：同步同事 `dfb18a7` / `0723d09`（Issue `#16` 中英双语推荐卡片识别与 `approvalAction` IPC 契约），在 `auto_allow=True` 下仍严格 fail-closed 拦截 OAuth/仓库绑定、CAPTCHA/2FA/密码、TOS 签字与支付/破坏性操作。
- **Console 窄屏抽屉路由修复 & 持续同步**：同步 `.18` Forge Phase R（`app-shell.tsx` `[pathname]` 卸载关闭抽屉、`/infra` v4.6.0 看板与 **98 项生产 MCP 工具**）。

---

## 十二、 `v5.12.0` 升级说明（同步 Spartina Forge Phase S Owner 意图记忆、TRAE 替代任务书编译器、102 MCP 工具 & Grass 通用私有仓零密钥代理）

- **Owner 意图与品味记忆库 + TRAE 替代任务书编译器（`OwnerIntentBriefClient` ↔ Forge `packages/owner_intent_memory.py`）**：从历史 B/C 端交付实战中沉淀 6 条不可妥协核心准则（4 级诚实测试、精品先审关键帧门禁、真实商品参考圣经、最小权限与科研只读红线、10 字段无喂词活体项目档案、`P0..P4` 自驱任务书编译），同步输出 `HMR-P08` 只读进度探针与 8 大项目 10 字段快照。
- **通用 12 仓零密钥私有仓代理 & `409` 防重入护栏（`ForgeZeroSecretGitHubProxy.query_repo` + `ReplyDedupeGuard`）**：配合 Forge `/api/v1/ecosystem/github-repo` 与 Grass `reporting/connectors.py` / `processor/event_processor.py` 彻底打通私有仓 `Spartina-Technology/HongMeiRen`（零 PAT 泄露）、消除 `409 window_unavailable` 重复调 LLM 风暴并修复 `/data/yingda/grass/reports` setgid 权限，全面同步 `AgentContinue v4.6.0` PR `#17` 合并提交 `cea641a` 与 **102 项生产 MCP 工具**。
