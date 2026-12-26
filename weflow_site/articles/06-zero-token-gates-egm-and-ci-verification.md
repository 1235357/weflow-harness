---
title: Which version passed the checks?
slug: 06-zero-token-gates-egm-and-ci-verification
chapter: 06
diagram: 04-multimodal-sticker-memory-transport
panel_slug: ch06
---

# Which version passed the checks?

The tests passed on Friday. On Monday a teammate fixed a label in a diagram and asked if the page was ready to publish. Friday’s result belongs to the file as it looked on Friday.

Start with the files that changed. A test can confirm that the diagram still builds. To find a label hidden behind a box, someone also needs to open the page at the width a reader will use.

[Read the saved test results →](lab/index.html#notebook-receipts)

{{FIGURE:ch06}}

## What did each check inspect? {#four-verification-scopes-that-never-substitute-for-one-another}

For a change to this page, there are four useful records. The [review procedure](https://github.com/1235357/egm-agent-skill) keeps the version under review fixed so that a reviewer can tell which result belongs to which files.

| Verification Stage | Exact Input Inspected | What Passing Proves | What It Cannot Prove |
| :--- | :--- | :--- | :--- |
| Frozen Cold Review (`weflow/egm/gate.py`) | Immutable SHA-256 manifest (excluding `concepts.md` & chat logs) | Ambiguities & failure modes surfaced in isolated context | That code compiles or passes unit tests at runtime |
| Zero-Token Unit & Export Gates (`tests/`) | Python runtime + `.drawio` XML + `.svg` hashes + Node `vm` | Exit code `0`, zero overlaps, light palette lock | Visual layout clarity on real viewports |
| Local Browser Visual QA (`dist/`) | Live HTTP preview at `1280px` / `500px` / `390px` | Zero horizontal overflow, readable fonts, DOM interaction | Remote GitHub Actions Windows parity |
| Cross-OS GitHub Actions (`ci.yml`) | Fresh `windows-latest` & `ubuntu-latest` checkouts | Portable `UTF-8`, `LF`, dep pins, reproducible manifest | Live org Pages admin configuration |

## Why the same export differs on Windows {#worked-cross-os-determinism-calculations-crlf-vs-lf-and-cp1252}

Two people can see the same 100 lines and still have different files. If every line ends in a newline, replacing each LF with CRLF adds exactly 100 bytes. The file digest changes too. Writing UTF-8 with explicit LF line endings makes the byte comparison meaningful.

A different problem can appear after the tests pass. Windows may refuse to remove a temporary database while a connection is still open. Close the connections before cleanup and check whether the failure disappears.

## What the desktop adapter accepts {#protocol-agnostic-media-multimodal-compliance-transportadapter}

A test can pass a sample image through the sticker pipeline and inspect the resulting contact sheet. To check that a real desktop received a message, the reviewer needs an observation on the receiving side. The transport rules live in `weflow/wechat/transport_adapter.py` and the image conversion lives in `weflow/multimodal/sticker_vision.py`.

## Which files did the reviewer see? {#contrastive-pair-self-certified-skip-vs-exit-code-0-receipt}

Compare the file list and digests that went into the review with the ones that came out. When a file changes, Friday’s result still describes Friday’s files. The current run needs its own exit code, record of skipped tests and review of the changed inputs. The checks are in `weflow/egm/gate.py`.

## What needs a browser? {#coursework-synthesis-mscs-software-reliability-verification-harnesses}

The links under an appendix used to pass a destination check even when the next button looked blank. On a narrow screen the label had the same blue as the button. Open the page, move to the button with a keyboard and read the label before following it. That last step tests what a person can actually see.

{{NOTES_BRIDGE}}

## What the tests cover {#honest-evidence-and-verification-boundary}

| Aspect | Where to look | What remains open |
| :--- | :--- | :--- |
| EGM runtime gates & cold packet exclusion | `tests/test_egm_runtime.py` (`test_egm_runtime`) | Adversarial OS filesystem attacks on unprivileged local machines |
| Multi-stage Win32 UIA & Sticker Vision pipeline | `tests/test_wechat_driver.py` & `tests/test_v610_multimodal_memory_transport.py` | Physical proprietary desktop client UI tree mutations across OS versions |
