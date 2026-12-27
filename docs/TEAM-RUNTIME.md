# What happens if approval changes before dispatch?

A project lead approves a request to locate the last reviewed cut. The lead loses that permission before the router picks up the request. The original decision stays visible. The router must stop before creating a job.

The [Python runtime](../weflow/orchestration/team_workflow.py) keeps the inbox, worker records, reply queue and case history in one SQLite file per project. Each write takes a transaction before reading the current state. Independent processes can reopen that file. Use Python 3.10 or later.

## Try the handoff

Run the [example](../examples/team_workflow.py) from a checkout. It uses a temporary demo ledger with synthetic actors, clips and receipts.

```sh
python -I -B -S examples/team_workflow.py
```

Look at `internal.events`. The worker saved one job before the acknowledgement disappeared. The first lookup found no receipt. A later lookup matched the same dispatch and brief. The worker's result names v2 because the review for that version was accepted and v3 has no review. A simulated send receipt for the wrong room leaves the reply in the queue. The follow-up requests a review date and begins a separate approval.

## Bind the caller to a grant

The following code uses an in-memory grant table to demonstrate revocation. Run it with the package installed or from the repository root. A host must obtain the actor from a verified session and the sender from its channel adapter. Keep the grant lookup and database path under host control. Never take the actor or a grant revision from chat text or a request body.

```python
from pathlib import Path
from tempfile import TemporaryDirectory
from weflow.orchestration.team_workflow import TeamWorkflow

grants = {
    ("gateway", "receive", "internal"): "gateway-1",
    ("editor", "request", "internal"): "editor-1",
    ("lead", "approve", "internal"): "lead-1",
    ("router", "dispatch", "internal"): "router-1",
    ("lead", "get", "internal"): "read-1",
}


def lookup(actor, action, room):
    return grants.get((actor, action, room))


with TemporaryDirectory() as folder:
    path = Path(folder) / "project.sqlite3"

    def as_actor(name):
        return TeamWorkflow(path, actor_id=name, grant_revision=lookup)

    case = as_actor("gateway").apply(
        "receive", sender_id="editor", room="internal", message_id="cut-1",
        text="Find the last verified cut.",
    )
    key = case["case_id"]
    as_actor("lead").apply("approve", case_id=key)
    del grants["lead", "approve", "internal"]
    try:
        as_actor("router").apply("dispatch", case_id=key)
    except ValueError as error:
        print(error)
    saved = as_actor("lead").get(key)
    print(saved["state"], saved["task_id"])
```

The last line prints `approved None`. Remove only the `del` line and run again with a fresh ledger. The state becomes `running` with a local task ID. Replacing the lead's grant with a newer revision also blocks the original approval. Use a new revision whenever a grant changes. Retire a stale approval with `reject` and submit a fresh request under a new message ID.

## Connect a trusted host

Use a dedicated, access-controlled file for each project and channel account. Map its two room identities to `internal` and `external`. An external request cannot create work. A file opened in demo mode cannot be reopened in bound mode, or vice versa. The CLI operates only on demo files.

The host's `grant_revision(actor, action, room)` returns a nonempty revision string or `None` to deny. The lookup runs inside the transaction, so keep it short and avoid writing to the same ledger. Each action can return the complete case, including prior events and message text. Grant access accordingly.

| Call | Checked authority and result |
| --- | --- |
| `apply("receive", ...)` | The gateway needs `receive`. The original sender needs `request`. A repeated room and message ID returns the existing case. Changing the sender, body or parent conflicts. |
| `apply("approve", case_id=key)` | Saves the approver, both grant revisions and a digest of the request, brief and lineage. A role label cannot grant permission. |
| `apply("dispatch", case_id=key)` | Checks the router's permission, the original approver's current grant, the sender's current grant and the approved scope before writing the worker record. |
| `verify`, `wait` | A blocked acknowledgement leaves the dispatch ID available for lookup. Neither action submits work. `found=False` models an inconclusive lookup. |
| `complete`, `review`, `reject` | A worker provides a summary. A reviewer can queue it or reject it. The [dispatcher](../weflow/orchestration/agent_report_dispatcher.py) rejects a verbatim echo. |
| `receipt` | The [receipt check](../weflow/orchestration/receipts.py) compares request ID, room and exact body. Only a matching, non-preview `sent` observation records a send. |
| `follow_up` | The same sender in the same room adds a condition under a new message ID. The child inherits the brief and requires fresh approval. |
| `get(key)`, `list_cases()` | The host grants `get` and `list` separately. The list includes only permitted rooms. |

## Where a deployed service needs more evidence

This runtime trusts its host's identity and authorization lookups. A production adapter must verify sessions, bind the original event to the project, repository and permitted outputs, and check a fresh approval challenge. A local transaction cannot prevent a permission change in an independent service. Check again where that service commits the effect.

The worker table models admission locally. A remote executor needs durable submission tracking, authenticated readback and independent checks of the exact attempt, file names, sizes and digests. The fictional review catalog contains no video bytes. A gateway must authenticate its receipts. A send record cannot establish who read the reply.

The [runtime tests](../tests/test_team_workflow.py) exercise concurrent processes, missing acknowledgements, revoked and revised grants, altered briefs, cross-room receipts and follow-ups. They use disposable local records.
