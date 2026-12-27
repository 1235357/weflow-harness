# Run WeFlow Harness on one Linux server

[Overview](README.md) · [Chinese setup guide](docs/SELF-HOST.zh-CN.md) · [What the chat deployment adds](docs/DEPLOYMENT-STORY.md)

Give a coding agent with SSH access this task, or run the same commands yourself.

> On my Linux VM, inspect https://github.com/1235357/weflow-harness and follow DEPLOY.md. Install the single-operator team workflow and document service. Run team-check and verify repeated intake with one message ID. Verify an allowed lookup, a restricted lookup, an unrelated project and a missing token. Report the commit, listener, service PID and whether the service survives logout. Leave my accounts, network rules and documents untouched.

## 1. Check the machine

Use a normal SSH login on Ubuntu 22.04 or 24.04 with a home directory and user systemd. You need Git, Bash, tar, flock, timeout, systemd and the OS Python 3.10+ with SQLite FTS5. The default service requires no pip packages, model, GPU, cloud credentials or inbound application port. A minimal cloud image may need its administrator to install `git`, `python3` and `dbus-user-session` first.

```sh
id -un
/usr/bin/python3 --version
systemctl --user show -p Version
loginctl show-user "$(id -un)" -p Linger
```

A root-only console or a container without a user manager needs a regular login or the foreground option below. Leave port 8790 closed in the cloud security group. This guide assumes a trusted host and OS account. Other processes running as that user can read the documents and token.

## 2. Install

```sh
git clone --branch self-host-v1.2.0 --depth 1 https://github.com/1235357/weflow-harness.git
cd weflow-harness
git rev-parse HEAD
bash deploy/linux.sh
```

The installer runs a temporary search, archives only the runtime from the checked-out Git commit, creates a token in the owner's state directory and starts a [user service](deploy/weflow-harness.service) on **127.0.0.1:8790**. It checks the process ID against systemd on installation. The service runs the installed copy, so subsequent checkout edits stay separate.

```sh
python3 -I deploy/host.py verify
python3 -I deploy/host.py team-check
systemctl --user show weflow-harness.service -p ActiveState -p MainPID
```

Expect `ok=true`, a PID matching MainPID, and these results. The probe creates a temporary index. Your own documents stay separate.

| Observation | Meaning |
| --- | --- |
| `unauthenticated: 401` | The endpoint refused a request without a token. |
| `pickup: Thursday` | A public memo in the team project supplied a cited answer. |
| `wholesale: withheld` | An internal memo in the same project stayed out of the answer. |
| `other_project: withheld` | A public memo in another project stayed out too. |

**Team console.** Forward the port from your laptop using `ssh -N -L 127.0.0.1:18790:127.0.0.1:8790 user@your-server`. Open **http://127.0.0.1:18790/team** for the six-step sample. Run the [operator commands](docs/RUNTIME-MAP.md#operate) over SSH for the persistent case ledger. `team-check` checks an external denial, intake after restart, a duplicate reservation, a mismatched attempt and an unbound export. Keep the private user directory, including both team databases, on trusted local storage.

**After logout.** If `Linger=no`, the user manager can stop when the last session ends. An administrator can opt into boot and logout persistence with `sudo loginctl enable-linger "$(id -un)"` from the target user's shell. Reconnect and verify again. A service restart alone does not test a reboot.

## 3. Ask about a document

The following optional example adds one synthetic file to your actual index. Every holder of the local token can query all files you import here. Use only material you are willing to share within that boundary.

```sh
mkdir -p "$HOME/weflow-example"
printf 'Parcel pickup starts on Thursday.\n' > "$HOME/weflow-example/pickup.txt"
python3 -I deploy/host.py ingest "$HOME/weflow-example/pickup.txt"
python3 -I deploy/host.py ask pickup
python3 -I deploy/host.py ask quartzite
```

On a new index, look for `Thursday` and `[C1]` in the first response. In the second, `x_weflow_harness.abstained` is true and the citations list is empty. The first answer quotes matched passages directly. A citation names a passage in this response. It cannot tell you whether a claim in the passage is true.

Use UTF-8 text or Markdown. Importing the same full path replaces its previous chunks in one transaction. Moving or renaming a source creates a distinct document. Deleting a source file does not erase the stored copy. To ask without putting a question in shell history, run `python3 -I deploy/host.py ask` and type the question on stdin.

## 4. Connect a local client

The [server](deploy/host.py) accepts a small subset of chat completions. It sets project `team` and role `client` on every query and limits search to `public_client`. It accepts one user message up to 4,096 characters. Role changes, arbitrary project IDs, publishing, tools and streaming are unavailable. The wider developer CLI has different privileges.

```python
import json
from pathlib import Path
import urllib.request

root = Path.home() / ".local/share/weflow-harness"
token = (root / "token").read_text().strip()
req = urllib.request.Request(
    "http://127.0.0.1:8790/v1/chat/completions",
    data=json.dumps({"messages": [{"role": "user", "content": "pickup"}]}).encode(),
    headers={"Content-Type": "application/json", "Authorization": "Bearer " + token},
)
with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(req, timeout=30) as response:
    print(json.load(response)["choices"][0]["message"]["content"])
```

Keep the token out of chat, shell arguments, logs and Git. Use SSH to run the CLI remotely. Keep the server on loopback even if you add a client. This is a single-account service, with no public ingress or multi-user identity management.


## Recover a team conversation

Run `python3 -I -B -S examples/reconnect.py` to compare four temporary ledgers.
Open **http://127.0.0.1:18790/reconnect** through the same tunnel to inspect the decisions.
The [operator example](docs/RECONNECT.md#follow-a-real-local-transaction) writes one
sample case to the installed service. Save the original input until you confirm its ID.

## Recover an answer after reconnecting

After importing your first memo, submit a question under a fresh ID. A lookup with that ID reads the saved answer even after a restart. Give a new question its own ID.

```sh
id="pickup-$(date +%s)"
python3 -I deploy/host.py submit "$id" pickup
python3 -I deploy/host.py lookup "$id"
```

Prefer the browser? From your laptop, run `ssh -N -L 127.0.0.1:18790:127.0.0.1:8790 user@your-server`. Open `http://127.0.0.1:18790/` and unlock the desk using the token from your own private session. Keep the tunnel open. The browser uses the same local service. [Try Thursday versus Friday, check the API and read the retention rules](docs/LOCAL-INBOX.md).

The inbox stores the original answer. `ask` searches the current index. To check whether a chat message reached a gateway, use the receipt from that channel.

### Optional local generation

A separately managed and trusted model on the same host can receive the question and matched excerpts. The model itself controls its data retention and network behavior. Put a file named `model.json` in the state directory, with mode 0600. Use a real served model name and the port of your local chat-completions server.

```json
{"base_url":"http://127.0.0.1:8080/v1","model":"your-local-model"}
```

The file can also contain `api_key`. Restart the service. Check `verify` for `local-model`, then query a known file. The synthetic probe runs without a model, so only the latter request tests your model. When retrieval abstains the model is skipped. Remove the optional file and restart to return to direct quotations.

## Operate and recover

| Task | Command or boundary |
| --- | --- |
| Foreground on a minimal VM | `python3 -I deploy/host.py run` in one SSH session, `python3 -I deploy/host.py verify` in a second. Stop with Ctrl+C. For another port, put `--port 18790` before both subcommands. |
| Inspect a failure | `journalctl --user -u weflow-harness.service -n 40`. A busy port, a modified unit or an absent user session needs review. Leave the other service running. |
| Restart | `systemctl --user restart weflow-harness.service`, then run `verify`. |
| Back up | Stop the service and finish imports. Copy the private directory `~/.local/share/weflow-harness` to encrypted storage under your control. It includes SQLite files, the token and optional configuration. |
| Upgrade | Check local edits, take the backup, review the next revision and run `bash deploy/linux.sh` from that clean checkout. Each installation keeps its previous release. |
| Revert | `bash deploy/linux.sh rollback` switches to the previous verified release after a successful upgrade. Repeat to switch back. Token, index, inbox and model settings stay in place. Use `~/.local/share/weflow-harness/current/deploy/host.py` with the chosen release. Review database compatibility and back up first. Older code may lack the inbox. |
| Stop at login and now | `systemctl --user disable --now weflow-harness.service`. Keep the unit and state for recovery. |

## Where chat begins

[Run the receipt example](docs/DEPLOYMENT-STORY.md) to see a private deployment's decision after a disconnect. The public service above answers document questions. Live WeChat sessions, message routing, outbound approval and delivery confirmation require additional integration. The supplied desktop backends are a mock and a Windows driver. The [WeCom adapter](weflow/wechat/transport_adapter.py) normalizes events. It does not register a live callback for you.
