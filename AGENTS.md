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

The initial service provides local document search. Keep credentials on the host.
Do not connect a real account, change firewall rules, upload files, enroll a model,
publish messages or grant access to another user as part of the default install.
Use the synthetic [receipt replay](examples/receipt_replay.py) to explain the
Grass deployment example. No production checkout or credentials are required.
