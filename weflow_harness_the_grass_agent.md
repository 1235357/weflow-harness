# WeFlow-Harness Technical Architecture Overview (`v6.3.0`)

**Showcase repository:** [1235357/weflow-harness](https://github.com/1235357/weflow-harness) (`Apache-2.0`)
[Copyright 2026 Zhentong Ye, Yingda Yu & Spartina Technology](LICENSE)

---

## 1. System Topology: Edge, Hub, and Control Plane

`WeFlow-Harness` decouples autonomous workflows into three fault-isolated runtime layers across **20 subpackages** and **6 top-level modules** (**78** Python files total organizing **16** core pillars):

1. **Thin Edge Capture (`weflow/edge_heartbeat.py`, `weflow/wechat/`)**:
   - Captures UI Automation tree changes on standalone client popouts (`PopoutWindowManager`, `WeChatEventStore` tail-anchor delta detection) without local SQLite decryption or DLL injection.
   - Polls health metrics and trims working-set memory using minimal lazy imports (`< 85` `sys.modules` on `import weflow`, `0` eager `weflow.*` submodules).
2. **Stateful Memory & Isolation Hub (`weflow/power_context/`, `weflow/memory/`, `weflow/rag/`)**:
   - `PowerContextEngine._resolve_scopes` enforces symmetric two-way filtering between corporate namespaces (`org:*`, `project:*`) and private scopes (`enterprise_access: false, isolated: true`).
   - `LosslessContextLedger` preserves an append-only archive while rejecting private scopes on `grass_enterprise` channels (`PermissionError`) and marking private turns non-eligible (`rsi_eligible = 0`) on dual-mode channels.
   - `HybridRAGStore` scores vectors on authorized rows and selects up to 40 FTS5 matches within the same role and project scope before RRF (`k = 60`), abstaining at `0` LLM tokens when scores fall below calibrated confidence (`vec < 0.64 && bm25 < 4.5` with dense vectors, or `bm25 < 0.35` lexical-only).
3. **Fail-Closed Control Plane (`weflow/mcp_server.py`, `weflow/git_pool/`, `weflow/distribution/`)**:
   - `WeFlowMCPServer` exposes **34** JSON-RPC 2.0 tools (**11** `WEFLOW_PURE_READ_TOOLS` read-only + **23** outside the allowlist). `RoleToolPruner` filters `read_only_tools_only` BEFORE `threshold = 20` and fails closed to `[]` if `read_only_tools=None`.
   - `DynamicContextCompiler` stabilizes the `16`-hex `prefix_hash` across turns while spilling oversized workspace facts into `ScratchpadOffloader` content-addressed chunks (`scr_<12hex>`).
   - `ConcurrentGitCoordinator` runs cross-file Python AST arity verification and Bors-style sequential merge queues.
   - `GrowthDistributionRegistry` tracks **16** platform records using five readiness labels (`DOCUMENTED` -> `AUTHORIZED` -> `TESTED` -> `PUBLIC_VERIFIED` -> `PRODUCTION_READY`), enforcing `EMERGENCY_STOP`, owner approval, SQLite `BEGIN IMMEDIATE` daily quota reservation, explicit `AMBIGUOUS_MANUAL_CHECK` timeout reconciliation, and `N/A` reporting without external fabrication.

---

## 2. Public Sanitization & Verification Contracts

All diagrams (`docs/diagrams/01..06*.drawio`), exported SVGs (`weflow_site/figures/drawio/`, `weflow_site/figures/panels/`), static showcase pages (`weflow_site/`), and browser parity fixtures (`weflow_site/lab/fixtures/verified-weflow-fixtures.json`) follow strict public-repository gates:

- **Tier-A (`docs/diagrams/*.drawio`)**: Strictly printable ASCII XML with zero private LAN IPs, cluster node suffixes, host filesystem paths, or internal group/client names, and explicit orthogonal `<mxPoint>` edge routing with `0` pairwise vertex overlaps.
- **Tier-B (Static Site, Fixtures & Docs)**: Zero leaked RFC1918 addresses, cluster suffixes, internal codenames, non-credit author tokens, or private literal tokens; all verification checks execute deterministically across both Windows and Linux without network access.

---

## 3. Verification Commands & Interactive Showcase

- **Fixture Parity Check**: `python weflow_site/export_lab_fixtures.py --check`
- **Python Test Suite**: `python -m pytest -q tests`
- **Browser Engine & Light Policy Tests**: `node --test "weflow_site/lab/tests/*.test.mjs"`
- **Public Static Build & Link Audit**: `python weflow_site/build_site.py --out dist --public`
