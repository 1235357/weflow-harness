# Check the bytes for one delivery attempt

A manifest describes the files a worker says it produced. An independent status record identifies the execution attempt. The [offline inspector](../weflow/forge_bridge/inspect_delivery.py) checks both records against the task you selected, then reads the actual files. It never starts a job, contacts the worker or approves delivery.

## Check a local export

Use a trusted checkout with Python 3.10 or later. Obtain the expected task ID from the request, the manifest from the worker and the status from a separate status lookup. Keep those JSON files outside the directory that contains the artifacts. Run this command from the repository root, replacing the sample values with your local inputs.

```sh
python -I -B -S weflow/forge_bridge/inspect_delivery.py --task-id edit --manifest manifest.json --status status.json --artifacts artifacts
```

The [manifest verifier](../weflow/forge_bridge/delivery_proof.py) checks the task and attempt identity, terminal state, timing fields, retry count and canonical manifest digest. The inspector requires the exact filenames, including case, and compares the byte count and SHA-256 of each file. It prints the declared names and check results. Keep filenames that contain sensitive data out of shared logs.

| Exit | What to do |
| --- | --- |
| `0` | All declared bytes match. Open the artifacts and assess the actual work. |
| `1` | Stop. Check the reason in the JSON result and obtain the correct inputs. |
| `2` | Correct the command arguments. |

## Reproduce a misleading size match

The following Python snippet runs the same command twice. Run it from the root of the checkout with Python. Only the fixture writes files, all inside a disposable folder. It changes one digit in the second run. The two small text files represent alternative observations of the same cut. No video or service credentials are involved.

```python
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

from weflow.orchestration.team_service import seal_sample

manifest, status = seal_sample()
script = Path("weflow/forge_bridge/inspect_delivery.py").absolute()
with TemporaryDirectory() as folder:
    root = Path(folder)
    (root / "artifacts").mkdir()
    (root / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    (root / "status.json").write_text(json.dumps(status), encoding="utf-8")
    command = [
        sys.executable, "-I", "-B", "-S", str(script),
        "--task-id", "edit", "--manifest", "manifest.json",
        "--status", "status.json", "--artifacts", "artifacts",
    ]
    for body in (b"Demo cut v2", b"Demo cut v3"):
        (root / "artifacts" / "cut.txt").write_bytes(body)
        result = subprocess.run(command, cwd=root, capture_output=True, text=True)
        print(result.returncode, result.stdout.strip())
```

The observed output was

```text
0 {"verified":true,"reason":"matched","files":[{"name":"cut.txt","bytes":11,"size_match":true,"hash_match":true}]}
1 {"verified":false,"reason":"file_mismatch","files":[{"name":"cut.txt","bytes":11,"size_match":true,"hash_match":false}]}
```

Both files contain 11 bytes. Only the first matches the digest that the manifest assigns to this attempt.

## Input limits and trust

- Supply a stable local snapshot on a regular filesystem. Use separate UTF-8 JSON files up to 64 KiB each. Duplicate fields, the same file supplied twice and a manifest copied into the status slot fail the check.
- Dedicate a flat directory to the one to four declared files, each 1 byte to 256 KiB. These limits come from the manifest format. A small reference file can establish the bytes of that reference only. It cannot establish the contents of a video behind a link.
- Use ordinary local paths without parent traversal. The inspector rejects symbolic links, Windows reparse points, hard-linked files, unexpected entries and network-style paths. Keep the input tree on a local disk. A mounted remote filesystem can look like a local directory.
- The check makes no network requests and needs no login. Export only the relevant records. The tool cannot establish who supplied them, whether they are current, or whether the two sources were truly independent. Keep writers out of the snapshot during inspection.

The same result dictionary is available from `weflow.forge_bridge.inspect_delivery.inspect_delivery(task_id, manifest, status, artifacts)`. See the [filesystem and receipt tests](../tests/test_inspect_delivery.py) for failure cases.
