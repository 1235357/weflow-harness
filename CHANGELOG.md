# Self-hosted releases

## self-host-v1.2.0

An operator can [replay one batch after a restart](docs/RECONNECT.md) through
the team API. One to thirty addressed messages share a room. A later reply
can remove its exact target from the brief. Remaining requests reach one
approval step. Use the same batch ID and input to recover an interrupted write.

The sender index now recognizes split messages, mentions and partial sends.
An explicit short reply quoting the assistant stays eligible. The Linux
snapshot library checks the chat header, search overlay and expanded editor.
The new `/reconnect` page shows synthetic observations and has no send action.

The installer keeps both team databases. Back them up together before upgrading.
Existing signatures still work with the previous comparison fields. Extra
fragments are indexed on new writes. Older releases cannot accept `catch_up`.
Keep the original batch payload available through an upgrade or rollback.

## self-host-v1.1.1

The Linux team ledger now holds suspected outbound echoes after a matching
send receipt. An optional adapter can read overlapping pages of history,
recheck a quote after a window change and decode UTF-8 event streams.
The embedded initializer creates a private token even when a caller bypasses
the CLI's umask. The Ubuntu tests exposed this in v1.1.0.

## self-host-v1.1.0

The team workflow now ships with the Linux service. [Run the console](docs/RUNTIME-MAP.md)
to see what happens when a handoff acknowledgement disappears. Try the operator
CLI to persist a request. The separate [file inspector](docs/INSPECT-DELIVERY.md)
checks the bytes of a supplied delivery against a manifest and a task status record.

The earlier document endpoints and all prior example links remain available.
This release adds team-events.db and team-cases.db under the existing state
directory. Back up the state before upgrading. A rollback to v1.0.0 leaves
those files on disk but cannot read team cases. Private accounts, chat desktop
control and remote execution services are outside this installation.

## self-host-v1.0.0

This release labels the **Linux installation**. The bundled Python library and the lab use the 6.3.0 API baseline. A release tag identifies the exact checkout. The private Grass installation has its own code and deployment schedule.

### What you can run

[Install](DEPLOY.md) on one ordinary Ubuntu account. Connect to the desk over SSH, query an imported memo and [recover a saved answer](docs/LOCAL-INBOX.md) with its ID. Two concurrent submissions of the same ID and question share a claim. A second question with that ID returns a conflict. The inbox makes no external deliveries. The [chat example](docs/DEPLOYMENT-STORY.md) uses a simulated sender.

### Before upgrading from an earlier checkout

1. Finish imports, stop your user service and back up the private state. Keep a copy of the old checkout. The installer checks for a managed unit and uses `flock` and `timeout`. A custom service file needs manual review.
2. Use `git fetch --tags` and a clean checkout of the desired tag. Run `bash deploy/linux.sh`, then `python3 -I deploy/host.py verify`. A prior release becomes available after a successful upgrade.
3. Run `bash deploy/linux.sh rollback` to switch the code back. Data stays in place. Check the active release's CLI. Versions before the inbox support search but cannot retrieve saved replies until you switch back.

### Explicit integration settings

The default deployment needs no remote integration. Existing clients that previously relied on implicit lab addresses must now configure their endpoints. The worker client accepts `base_url`. Edge commands accept `--forge-url`, and telemetry uses `--worker-url` or its previous alias `--node15-url`. Supply the repository or project when the command requires it. Register federation heartbeats only with a full, approved registration URL. The vision client accepts explicit endpoints or `WEFLOW_VISION_ENDPOINTS_JSON`. It skips submission without configuration. Configure a trusted certificate chain for HTTPS.

Invalid job counters leave the corresponding review open. Online status alone no longer produces a made-up memory or version value.
