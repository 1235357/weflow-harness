# Deploying WeFlow Harness for the server owner

When the owner asks you to deploy this repository, follow [DEPLOY.md](DEPLOY.md).
Work as an ordinary user on the target Linux server. Confirm the checkout, OS, free
loopback port and user service manager first. Leave an existing operator's settings
and running services intact. Inspect differences before updating a checkout.

Run `bash deploy/linux.sh` from a clean, reviewed checkout. Verify the exact revision,
the active service PID, the 401 response without a token, the allowed result and
both withheld results. Report the value of Linger separately. If unavailable,
tell the owner which dependency is missing. A foreground run ends with the process.
Do not silently substitute it for persistent installation.

Run `python3 -I deploy/host.py team-check` after verify. Confirm a duplicate sample message
returns one case ID using [the operator guide](docs/RUNTIME-MAP.md#operate).
The /team console always shows a synthetic trace. The role simulator is for a
single trusted operator. Keep channel and worker adapters disconnected.
The service also provides local document search, a browser desk and a local inbox.
Give the owner the SSH forwarding command in [the inbox guide](docs/LOCAL-INBOX.md).
Review [the upgrade notes](CHANGELOG.md) before changing a running installation.
Use the bundled synthetic checks by default. Never import documents just to verify installation. Keep credentials on the host.
Do not connect a real account, change firewall rules, upload files, enroll a model,
publish messages or grant access to another user as part of the default install.
Use the synthetic [receipt replay](examples/receipt_replay.py) to explain the
Grass deployment example. No production checkout or credentials are required.
Run `python3 -I -B -S examples/reconnect.py` from the checkout. Verify one case
after replay in the first three scenarios and zero in the external room. Show
the owner `/reconnect` through the tunnel. To recover a real interrupted batch,
use the original envelope as described in [batch recovery](docs/RECONNECT.md).
