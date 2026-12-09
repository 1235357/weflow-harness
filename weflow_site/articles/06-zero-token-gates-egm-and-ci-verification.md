---
title: Self-report is not verification in 0-token CI gates
slug: 06-zero-token-gates-egm-and-ci-verification
chapter: 06
diagram: 04-multimodal-sticker-memory-transport
panel_slug: ch06
---

# Self-report is not verification in 0-token CI gates

A language model reporting `"all tests and diagrams look clean"` proves fluency, not correctness. Small mistakes in real engineering suites—like relying on Windows Python's default `cp1252` locale when reading UTF-8 files, allowing Draw.io container vertices to overlap child boxes, or skipping cold isolated review—only surface when deterministic `exit_code == 0` scripts run across clean frozen inputs on both Linux and Windows runners.

**Learning goal.** *Discrimination model:* separate what source checks, frozen EGM reviews, local browser QA, and cross-platform CI each verify—and spot cross-platform traps (Windows `cp1252`, `CRLF` line endings, open SQLite handles locking `TemporaryDirectory`, stdlib `site.py` package shadowing). *Connection model:* trace how `weflow/egm/gate.py` enforces frozen SHA-256 manifests and cold review isolation before bounded local execution certifies completion.

{{FIGURE:ch06}}

## Four verification scopes that never substitute for one another

Following the [Elephant-Goldfish](https://github.com/1235357/egm-agent-skill) and `WeFlow` `0-token` engineering discipline, every verification stage owns an explicit, non-overlapping truth claim:

| Verification Stage | Exact Input Inspected | What Passing Proves | What It Cannot Prove |
| :--- | :--- | :--- | :--- |
| Frozen Cold Review (`weflow/egm/gate.py`) | Immutable SHA-256 manifest (excluding `concepts.md` & chat logs) | Ambiguities & failure modes surfaced in isolated context | That code compiles or passes unit tests at runtime |
| Zero-Token Unit & Export Gates (`tests/`) | Python runtime + `.drawio` XML + `.svg` hashes + Node `vm` | Exit code `0`, zero overlaps, light palette lock | Visual layout clarity on real viewports |
| Local Browser Visual QA (`dist/`) | Live HTTP preview at `1280px` / `500px` / `390px` | Zero horizontal overflow, readable fonts, DOM interaction | Remote GitHub Actions Windows parity |
| Cross-OS GitHub Actions (`ci.yml`) | Fresh `windows-latest` & `ubuntu-latest` checkouts | Portable `UTF-8`, `LF`, dep pins, reproducible manifest | Live org Pages admin configuration |

## Worked cross-OS determinism calculations (`CRLF` vs `LF` and `cp1252`)

Two Windows-specific bugs routinely break otherwise clean Python/JS suites in CI:

1. **Line-ending hash drift (`CRLF` vs `LF`):** A `100`-line JSON export written with Windows `os.linesep` (`\r\n`) differs by `100` bytes from Ubuntu `\n`, producing two completely different `SHA-256` hashes for identical data structures. Adding `.gitattributes` (`eol=lf`) and explicit `encoding="utf-8", newline="\n"` in every Python serializer eliminates drift across runners.
2. **Windows SQLite `PermissionError` (`WinError 32`):** Linux allows unlinking an open SQLite file; Windows holds a mandatory file lock until EVERY `sqlite3.Connection` (`including TrajectoryStore._conn` and `WeChatEventStore._conn`) closes cleanly prior to `TemporaryDirectory` cleanup.

## Protocol-agnostic media & multimodal compliance (`TransportAdapter`)

Just as CI gates refuse unverified scripts at `0` tokens, `weflow/wechat/transport_adapter.py` enforces a deterministic allowlist on desktop transport drivers: `FORBIDDEN_PROTOCOLS` blocks native DLL hooks, unofficial iPad protocols, and direct database decryption (`PermissionError`), permitting only OS accessibility (`Win32UIATransportAdapter`) or authorized enterprise callbacks while `StickerToImagePipeline` (`weflow/multimodal/sticker_vision.py`) normalizes stickers into compact horizontal PNG contact sheets (`<= 512px`) rather than shipping untrusted binaries.

## Contrastive pair (`学习观` Ch.32–33): self-certified skip vs exit-code 0 receipt

- **Valid EGM Completion (`weflow/egm/gate.py`):** Every cold review targets the current manifest SHA-256, `code-ledger` resolves blockers with verified manifest paths, and `run_tests` captures exact `before_digest == after_digest` with `0` skipped tests and `exit_code == 0`.
- **Invalid Verification Shortcut (Counterexample):** Declaring a release "verified" because an earlier commit passed CI before final edits or because one sub-test passed via skipped/mocked assertions fails `validate_completion()`.

## Coursework synthesis: MSCS software reliability & verification harnesses

*Author engineering synthesis (course materials do not implement `WeFlow-Harness`):*

- **CS 381 (`Software Design Principles and Practices`):** Separating pure-function contracts from side-effectful I/O and encoding invariants as automated test assertions (`test_diagrams_and_exports.py`, `test_site_build_and_contracts.py`) stops regression creep across commits.
- **CS 496-9 (`Special Topics in Agent AI`):** Deterministic `0`-token verifiers (XML parsers, AST checks, DOM contract tests) provide cheap, non-hallucinating feedback signals that anchor stochastic agent loops.

<details class="exercise-check">
<summary>Predict before opening feedback: Two Draw.io cards separated horizontally while wrapped in a background vertex</summary>

<p><strong>Scenario (unseen boundary):</strong> Suppose a contributor draws an attractive enclosing background rectangle (<code>vertex="1"</code>, <code>x=40, y=90, w=800, h=300</code>) around two non-overlapping child boxes inside <code>05-agent-first-mcp-readonly-and-scheduler.drawio</code>.</p>

<p><strong>Before opening this feedback, predict:</strong> Does the flat bounding-box checker in <code>tests/test_v620_agent_first_mcp_scheduler.py</code> allow an enclosing background <code>vertex="1"</code> rectangle? Check our diagram design rules or run <code>pytest</code> mentally before revealing.</p>

<div class="exercise-answer">
<p><strong>Expected outcome:</strong> It fails immediately with <code>AssertionError: Overlapping boxes</code>. Because <code>test_v620</code> and <code>test_v630</code> test ALL <code>&lt;mxCell vertex="1"&gt;</code> pairs flatly for bounding-box intersection, outer container rectangles intersect every enclosed child. Modeling swimlanes as left vertical header strips (<code>x=24, width=36</code>) completely outside card bounds avoids every intersection while preserving visual grouping.</p>
</div>

</details>

## Honest evidence and verification boundary

| Aspect | Verified Local Check | Unverified Boundary |
| :--- | :--- | :--- |
| EGM runtime gates & cold packet exclusion | `tests/test_egm_runtime.py` (`test_egm_runtime`) | Adversarial OS filesystem attacks on unprivileged local machines |
| Multi-stage Win32 UIA & Sticker Vision pipeline | `tests/test_wechat_driver.py` & `tests/test_v610_multimodal_memory_transport.py` | Physical proprietary desktop client UI tree mutations across OS versions |

[<- Previous: Chapter 05](05-atomic-quotas-killswitch-and-honest-telemetry.html) · [Explore Interactive Lab ->](lab/index.html) · [Back to Field Guide ->](guide/index.html)
