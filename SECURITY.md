# Running a private instance

The Linux service is for a single trusted account. Keep the listener on loopback and reach the [private desk](docs/LOCAL-INBOX.md) through a local SSH forward. No public ingress is needed. The root page is a static shell. Answer, status, probe and inbox routes require the owner's bearer token. The page keeps it in memory until you lock or close it. Never paste it into an issue, browser address, chat or deployment transcript.

## What lives on the server

- The owner directory `~/.local/share/weflow-harness` holds the token, releases, search database, inbox and optional model settings. Other processes using that account can read them. Protect backups just as carefully.
- Imported text is available to every client of this one account. The service uses a fixed project and client role. Import only material approved for that audience. The retrieval database retains chunks and query excerpts. Removing an input file leaves its indexed copy intact.
- The inbox persists local answers. After 24 hours a lookup returns an expired status. The next inbox transaction clears expired reply bodies and keeps identifiers, creation times and fingerprints for duplicate detection. Earlier copies may remain on disk or in backups. A policy or source change does not revoke a saved answer.
- Model use is optional. Enabling one sends questions and selected text to that local model. Review its own retention and network settings first. No live chat account or publishing permission is part of this setup.

## Reporting a problem

Use a private security advisory on the repository if available. Otherwise open a minimal issue requesting a private contact channel. Include a version and a summary of the affected feature. Keep sensitive details, endpoints, actual messages, account data, logs and exploit details out of public issues. Use fictional sample documents for reproductions.
