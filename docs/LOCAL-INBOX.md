# From a question to a saved reply

[Start on Linux](../DEPLOY.md) · [中文](SELF-HOST.zh-CN.md) · [Compare chat receipts](DEPLOYMENT-STORY.md)

You asked about pickup on Monday. When you came back on Tuesday, the notice had changed. Do you want to recover Monday’s reply or ask for today's schedule? The first needs the original ID. The second needs a new one.

<picture>
  <source media="(max-width: 760px)" srcset="figures/reply-path-mobile.svg">
  <img src="figures/reply-path.svg" alt="A first request stores a local answer. A repeated request reads it. A different question with the same ID returns a conflict.">
</picture>

[Draw.io](figures/reply-path.drawio) · [Excalidraw](figures/reply-path.excalidraw) · [Portrait](figures/reply-path-mobile.svg) · [Generator](../scripts/draw_reply_path.py)

## Open your private desk

Keep the service on the server. From your laptop, forward a local port over SSH. Replace the example account and host with your own.

```sh
ssh -N -L 127.0.0.1:18790:127.0.0.1:8790 user@your-server
```

Open `http://127.0.0.1:18790/` in your browser. From a second, private SSH session, use the contents of `~/.local/share/weflow-harness/token` to unlock the page. Keep the token out of prompts, URLs, screenshots and shared terminals. The static page has no access to your data until you unlock it. **Check access** uses disposable sample memos. **Ask once** searches the files you imported. Keep the ID somewhere private before closing the tab. **Look up** reads the saved result. **Lock** clears the page and its in-memory token.

## Run two different lookups

Use a fresh test account or a disposable installation. This example adds a document to the account's index. A fresh ID is required for each new question.

```sh
file=$(mktemp --suffix=.txt)
id="pickup-$(date +%s)"
printf 'Parcel pickup starts Thursday.\n' > "$file"
python3 -I deploy/host.py ingest "$file"
python3 -I deploy/host.py submit "$id" pickup
printf 'Parcel pickup starts Friday.\n' > "$file"
python3 -I deploy/host.py ingest "$file"
python3 -I deploy/host.py lookup "$id"
python3 -I deploy/host.py submit "$id-new" pickup
```

The original ID still returns Thursday. The new one finds Friday. Sending `submit` again with the same ID and question reads the original result. Reusing the ID for a different question produces a conflict. For sensitive questions, omit the text argument and supply one line on standard input to keep it out of shell history. Avoid personal information in IDs.

## Connect a local client

Send the service bearer token in the Authorization header. Use only the loopback address. The caller has one fixed role in one project. Submit UTF-8 JSON to `POST /v1/inbox` with exactly these fields.

```json
{"request_id":"desk-1","question":"pickup"}
```

Call `GET /v1/inbox/desk-1` to check the answer. Bind the ID to one original question even when your client restarts. Use 1–80 ASCII letters, digits, periods, hyphens or underscores, beginning with a letter or digit. Preserve the question exactly across retries. Check the returned ID before displaying a record.

| HTTP | Local state | What to do |
| --- | --- | --- |
| 200 | ready | Read the answer and citations. A separate channel would still need a send receipt. |
| 200 | withheld | Check the available sources. The assistant skipped generation. |
| 202 | pending | Look up this ID later. If a process crashed after claiming it, review before creating new work. |
| 404 | unknown | Check the service, account and ID. Missing evidence tells you nothing about external delivery. |
| 409 | conflict | The ID belongs to different text. Keep the old record intact. |
| 410 | expired | Start a new question only if you want a new result. |
| 502 | unconfirmed | Check the local model and service. Repeating the ID never calls the model again. |

SQLite commits the ID and question fingerprint before the first search. Clients can recover a finished answer after a restart. An interruption between claiming and saving the answer can leave a pending record. There is no background retry. The service stores answers for up to 24 hours of lookup availability, measured from claim time. The next inbox operation after expiry clears the answer in SQLite. The ID, fingerprint and timestamps remain for duplicate detection. This is logical expiry, with no secure erasure of backups or old disk pages. The search database separately logs query excerpts. See [data handling](../SECURITY.md).

The [local test](../tests/test_durable_inbox.py) starts the server twice, changes the source and compares results. The [chat example](../examples/receipt_replay.py) starts from another question entirely. If a reply left the machine, which piece of evidence could establish that?
