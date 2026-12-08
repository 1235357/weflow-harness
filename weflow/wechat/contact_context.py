"""WeFlow-Harness v5.3.0 — 1:1 WeChat DM Dual-Scope Context Isolation & Proactive Event Bus."""
from __future__ import annotations

import json
from pathlib import Path
import secrets
import sqlite3
import threading
import time
from typing import Any, Callable

VALID_TRUST_TIERS = ("internal", "client_verified", "public_lead")
SEVERITY_RANK = {"info": 1, "warn": 2, "error": 3, "critical": 4}


def _normalize_list(items: list[str] | tuple[str, ...] | None) -> list[str]:
    if not items:
        return []
    out: list[str] = []
    for x in items:
        s = str(x).strip()
        if s and s not in out:
            out.append(s)
    return out


def _pattern_matches(pattern: str, event_type: str) -> bool:
    pat = (pattern or "").strip()
    ev = (event_type or "").strip()
    if not pat or pat == "*" or pat == ev:
        return True
    if pat.endswith("*"):
        return ev.startswith(pat[:-1])
    return False


class ContactDirectory:
    """Thread-safe contact directory isolating 1:1 DM contexts from global scopes."""

    def __init__(self, db_path: str | Path = ".weflow/contacts.db") -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        self._conn = sqlite3.connect(str(self.db_path), check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._conn.execute("PRAGMA journal_mode=WAL")
        self._init_schema()

    def _init_schema(self) -> None:
        with self._lock:
            self._conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS contacts (
                    contact_id TEXT PRIMARY KEY,
                    display_name TEXT NOT NULL,
                    wechat_alias TEXT NOT NULL DEFAULT '',
                    role TEXT NOT NULL DEFAULT 'client',
                    trust_tier TEXT NOT NULL DEFAULT 'client_verified',
                    bound_projects_json TEXT NOT NULL DEFAULT '[]',
                    crm_ref TEXT NOT NULL DEFAULT '',
                    notes TEXT NOT NULL DEFAULT '',
                    status TEXT NOT NULL DEFAULT 'active',
                    created_at REAL NOT NULL,
                    updated_at REAL NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_contacts_alias ON contacts (wechat_alias);
                """
            )
            self._conn.commit()

    def close(self) -> None:
        with self._lock:
            self._conn.close()

    def _row_to_dict(self, row: sqlite3.Row | None) -> dict[str, Any] | None:
        if row is None:
            return None
        return {
            "contact_id": row["contact_id"],
            "display_name": row["display_name"],
            "wechat_alias": row["wechat_alias"],
            "role": row["role"],
            "trust_tier": row["trust_tier"],
            "bound_projects": json.loads(row["bound_projects_json"] or "[]"),
            "crm_ref": row["crm_ref"],
            "notes": row["notes"],
            "status": row["status"],
            "created_at": float(row["created_at"]),
            "updated_at": float(row["updated_at"]),
        }

    def upsert_contact(
        self,
        contact_id: str,
        display_name: str,
        *,
        wechat_alias: str = "",
        role: str = "client",
        trust_tier: str = "client_verified",
        bound_projects: list[str] | None = None,
        crm_ref: str = "",
        notes: str = "",
        status: str = "active",
    ) -> dict[str, Any]:
        cid = (contact_id or "").strip()
        if not cid:
            raise ValueError("contact_id is required")
        tier = trust_tier if trust_tier in VALID_TRUST_TIERS else "client_verified"
        projects = _normalize_list(bound_projects)
        now = time.time()
        with self._lock:
            old = self._conn.execute(
                "SELECT created_at FROM contacts WHERE contact_id=?", (cid,)
            ).fetchone()
            created_at = float(old["created_at"]) if old else now
            self._conn.execute(
                """
                INSERT OR REPLACE INTO contacts (
                    contact_id, display_name, wechat_alias, role, trust_tier,
                    bound_projects_json, crm_ref, notes, status, created_at, updated_at
                ) VALUES (?,?,?,?,?,?,?,?,?,?,?)
                """,
                (
                    cid,
                    display_name or cid,
                    (wechat_alias or "").strip(),
                    (role or "client").strip(),
                    tier,
                    json.dumps(projects, ensure_ascii=False),
                    (crm_ref or "").strip(),
                    notes or "",
                    (status or "active").strip(),
                    created_at,
                    now,
                ),
            )
            self._conn.commit()
            row = self._conn.execute(
                "SELECT * FROM contacts WHERE contact_id=?", (cid,)
            ).fetchone()
        return self._row_to_dict(row) or {}

    def get_contact(self, contact_id: str) -> dict[str, Any] | None:
        cid = (contact_id or "").strip()
        if cid.startswith("dm:"):
            cid = cid[3:]
        with self._lock:
            row = self._conn.execute(
                "SELECT * FROM contacts WHERE contact_id=?", (cid,)
            ).fetchone()
        return self._row_to_dict(row)

    def find_by_alias(self, alias: str) -> dict[str, Any] | None:
        a = (alias or "").strip()
        if not a:
            return None
        with self._lock:
            row = self._conn.execute(
                "SELECT * FROM contacts WHERE wechat_alias=? OR display_name=? LIMIT 1",
                (a, a),
            ).fetchone()
        return self._row_to_dict(row)

    def list_contacts(self, *, status: str | None = None, role: str | None = None) -> list[dict[str, Any]]:
        clauses: list[str] = []
        args: list[Any] = []
        if status:
            clauses.append("status=?")
            args.append(status)
        if role:
            clauses.append("role=?")
            args.append(role)
        where = ("WHERE " + " AND ".join(clauses)) if clauses else ""
        with self._lock:
            rows = self._conn.execute(
                f"SELECT * FROM contacts {where} ORDER BY updated_at DESC", tuple(args)
            ).fetchall()
        return [self._row_to_dict(r) for r in rows if r is not None]

    def resolve_context_scopes(
        self,
        conversation_id: str,
        *,
        sender_id: str = "",
        is_dm: bool = False,
    ) -> dict[str, Any]:
        conv = (conversation_id or "").strip()
        dm_mode = is_dm or conv.startswith("dm:")
        contact: dict[str, Any] | None = None
        if dm_mode:
            target_id = conv[3:] if conv.startswith("dm:") else (sender_id.strip() or conv)
            contact = self.get_contact(target_id)
            private_ns = [f"dm:{target_id}"]
        else:
            private_ns = [f"conv:{conv}"] if conv else []
            if conv and sender_id.strip():
                contact = self.get_contact(sender_id.strip()) or self.find_by_alias(sender_id.strip())
                if contact:
                    private_ns.append(f"member:{conv}:{contact['contact_id']}")

        trust = (contact or {}).get("trust_tier", "public_lead")
        bound_projects = list((contact or {}).get("bound_projects", []))
        project_ns = [f"project:{p}" for p in bound_projects]
        global_ns = ["global:internal", "global:public"] if trust == "internal" else ["global:public"]
        return {
            "conversation_id": conv,
            "is_dm": dm_mode,
            "contact_id": (contact or {}).get("contact_id", ""),
            "trust_tier": trust,
            "private_namespaces": private_ns,
            "project_namespaces": project_ns,
            "global_namespaces": global_ns,
            "all_namespaces": [*private_ns, *project_ns, *global_ns],
            "isolated_dm_only": dm_mode,
        }

    def on_friend_accepted(
        self,
        contact_id: str,
        display_name: str,
        *,
        wechat_alias: str = "",
        role: str = "lead",
        trust_tier: str = "client_verified",
        bound_projects: list[str] | None = None,
    ) -> dict[str, Any]:
        contact = self.upsert_contact(
            contact_id,
            display_name,
            wechat_alias=wechat_alias or display_name,
            role=role,
            trust_tier=trust_tier,
            bound_projects=bound_projects,
            status="active",
        )
        dm_conv_id = f"dm:{contact['contact_id']}"
        scopes = self.resolve_context_scopes(dm_conv_id, is_dm=True)
        return {
            "ok": True,
            "contact": contact,
            "dm_conversation_id": dm_conv_id,
            "scopes": scopes,
            "welcome_prompt": (
                f"你好 {contact['display_name']}！我是 WeFlow / Grass 智能助手，"
                "已为你建立独立隔离的 1 对 1 对话上下文，欢迎直接发送需求。"
            ),
        }


class ProactiveEventBus:
    """Thread-safe event-driven proactive trigger bus with debounce and approval gating."""

    def __init__(self, db_path: str | Path = ".weflow/events.db", *, clock: Callable[[], float] | None = None) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._clock = clock or time.time
        self._lock = threading.Lock()
        self._conn = sqlite3.connect(str(self.db_path), check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._conn.execute("PRAGMA journal_mode=WAL")
        self._init_schema()

    def _init_schema(self) -> None:
        with self._lock:
            self._conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS event_rules (
                    rule_id TEXT PRIMARY KEY,
                    event_type TEXT NOT NULL,
                    target_conversation_id TEXT NOT NULL,
                    min_severity TEXT NOT NULL DEFAULT 'info',
                    debounce_s INTEGER NOT NULL DEFAULT 300,
                    require_approval INTEGER NOT NULL DEFAULT 0,
                    template TEXT NOT NULL DEFAULT '',
                    enabled INTEGER NOT NULL DEFAULT 1,
                    updated_at REAL NOT NULL
                );
                CREATE TABLE IF NOT EXISTS event_history (
                    event_id TEXT PRIMARY KEY,
                    rule_id TEXT NOT NULL,
                    event_type TEXT NOT NULL,
                    event_key TEXT NOT NULL,
                    target_conversation_id TEXT NOT NULL,
                    severity TEXT NOT NULL,
                    source TEXT NOT NULL,
                    title TEXT NOT NULL,
                    rendered_text TEXT NOT NULL,
                    delivery_status TEXT NOT NULL,
                    queue_task_id TEXT NOT NULL DEFAULT '',
                    ts REAL NOT NULL
                );
                """
            )
            self._conn.commit()

    def close(self) -> None:
        with self._lock:
            self._conn.close()

    def _rule_to_dict(self, r: sqlite3.Row) -> dict[str, Any]:
        return {
            "rule_id": r["rule_id"],
            "event_type": r["event_type"],
            "target_conversation_id": r["target_conversation_id"],
            "min_severity": r["min_severity"],
            "debounce_s": int(r["debounce_s"]),
            "require_approval": bool(r["require_approval"]),
            "template": r["template"],
            "enabled": bool(r["enabled"]),
            "updated_at": float(r["updated_at"]),
        }

    def upsert_rule(
        self,
        rule_id: str,
        event_type: str,
        target_conversation_id: str,
        *,
        min_severity: str = "info",
        debounce_s: int = 300,
        require_approval: bool = False,
        template: str = "",
        enabled: bool = True,
    ) -> dict[str, Any]:
        rid = (rule_id or "").strip()
        if not rid:
            raise ValueError("rule_id is required")
        sev = min_severity if min_severity in SEVERITY_RANK else "info"
        now = float(self._clock())
        with self._lock:
            self._conn.execute(
                """
                INSERT OR REPLACE INTO event_rules (
                    rule_id, event_type, target_conversation_id, min_severity,
                    debounce_s, require_approval, template, enabled, updated_at
                ) VALUES (?,?,?,?,?,?,?,?,?)
                """,
                (
                    rid,
                    (event_type or "*").strip(),
                    (target_conversation_id or "").strip(),
                    sev,
                    max(0, int(debounce_s)),
                    1 if require_approval else 0,
                    template or "",
                    1 if enabled else 0,
                    now,
                ),
            )
            self._conn.commit()
            row = self._conn.execute("SELECT * FROM event_rules WHERE rule_id=?", (rid,)).fetchone()
        return self._rule_to_dict(row)

    def list_rules(self, *, enabled_only: bool = False) -> list[dict[str, Any]]:
        sql = "SELECT * FROM event_rules" + (" WHERE enabled=1" if enabled_only else "") + " ORDER BY rule_id ASC"
        with self._lock:
            rows = self._conn.execute(sql).fetchall()
        return [self._rule_to_dict(r) for r in rows]

    def emit_event(
        self,
        event_type: str,
        title: str,
        body: str = "",
        *,
        severity: str = "info",
        source: str = "forge",
        event_key: str = "",
        enqueue_fn: Callable[[str, str, dict[str, Any]], str] | None = None,
    ) -> dict[str, Any]:
        ev_type = (event_type or "").strip()
        if not ev_type or not (title or "").strip():
            raise ValueError("event_type and title are required")
        sev = severity if severity in SEVERITY_RANK else "info"
        sev_rank = SEVERITY_RANK[sev]
        now = float(self._clock())
        dedupe_key = (event_key or title).strip()[:160]

        rules = self.list_rules(enabled_only=True)
        matched = [
            r for r in rules
            if _pattern_matches(r["event_type"], ev_type)
            and sev_rank >= SEVERITY_RANK.get(r["min_severity"], 1)
        ]

        dispatches: list[dict[str, Any]] = []
        for rule in matched:
            rid = rule["rule_id"]
            debounce = int(rule["debounce_s"])
            with self._lock:
                if debounce > 0:
                    recent = self._conn.execute(
                        """
                        SELECT ts FROM event_history
                        WHERE rule_id=? AND event_key=? AND delivery_status IN ('dispatched', 'pending_approval', 'dry_run')
                        ORDER BY ts DESC LIMIT 1
                        """,
                        (rid, dedupe_key),
                    ).fetchone()
                    if recent and (now - float(recent["ts"])) < debounce:
                        dispatches.append({"rule_id": rid, "status": "debounced"})
                        continue

            rendered = (
                rule["template"].format(event_type=ev_type, title=title, body=body, severity=sev, source=source)
                if rule["template"]
                else f"[{sev.upper()}] {title}" + (f" — {body}" if body else "")
            )
            ev_id = f"ev_{secrets.token_hex(6)}"
            q_id = ""
            if rule["require_approval"]:
                d_status = "pending_approval"
            elif enqueue_fn is not None:
                q_id = str(
                    enqueue_fn(
                        rule["target_conversation_id"],
                        rendered,
                        {"event_id": ev_id, "event_type": ev_type, "source": source, "severity": sev},
                    )
                    or ""
                )
                d_status = "dispatched"
            else:
                d_status = "dry_run"

            with self._lock:
                self._conn.execute(
                    "INSERT INTO event_history VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
                    (ev_id, rid, ev_type, dedupe_key, rule["target_conversation_id"], sev, source, title, rendered, d_status, q_id, now),
                )
                self._conn.commit()
            dispatches.append({
                "rule_id": rid,
                "event_id": ev_id,
                "target_conversation_id": rule["target_conversation_id"],
                "status": d_status,
                "queue_task_id": q_id,
            })

        return {"ok": True, "event_type": ev_type, "matched_rules": len(matched), "dispatches": dispatches}

    def list_history(self, limit: int = 50) -> list[dict[str, Any]]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT * FROM event_history ORDER BY ts DESC LIMIT ?",
                (max(1, min(200, int(limit))),),
            ).fetchall()
        return [dict(r) for r in rows]


class SenderIdentityResolver:
    """Honest sender identity & 1:1 DM resolution protecting group chats from UIA quirks.

    Guarantees:
    - Registered group chats (`registered_groups`) are NEVER misclassified as 1:1 DMs
      even if desktop UIA reports `is_group=False`.
    - Known 1:1 DMs (`dm:` prefix, `is_dm=True`, or ContactDirectory hit outside groups)
      are marked `trigger_exempt=True` and inherit contact/display identity.
    - Group chats without explicit UIA sender metadata return `confidence="unknown"` instead
      of guessing a speaker from the group name.
    """

    @staticmethod
    def resolve(
        event: dict[str, Any],
        *,
        registered_groups: set[str] | tuple[str, ...] | list[str] | None = None,
        contact_dir: ContactDirectory | None = None,
    ) -> dict[str, Any]:
        chat = str(event.get("chat_name") or event.get("chat_id") or "").strip()
        sid = str(event.get("sender_id") or "").strip()
        sname = str(event.get("sender_name") or "").strip()
        sdisp = str(event.get("sender_display") or "").strip()

        group_set = {str(g).strip() for g in (registered_groups or ()) if str(g).strip()}
        is_registered_group = chat in group_set

        matched_contact: dict[str, Any] | None = None
        if contact_dir is not None and not is_registered_group:
            lookup_key = sid or chat
            matched_contact = (
                contact_dir.get_contact(lookup_key)
                or contact_dir.find_by_alias(chat)
                or (contact_dir.find_by_alias(sname) if sname else None)
            )

        explicit_dm = bool(
            chat.startswith("dm:")
            or (not is_registered_group and bool(event.get("is_dm")))
            or (not is_registered_group and event.get("is_group") is False and matched_contact is not None)
        )
        is_dm = explicit_dm and not is_registered_group

        if is_dm:
            name = (matched_contact or {}).get("display_name") or sname or sdisp or (chat[3:] if chat.startswith("dm:") else chat)
            cid = (matched_contact or {}).get("contact_id") or sid or (f"wx_dm:{name}" if name else "")
            return {
                "is_dm": True,
                "sender_id": cid,
                "sender_name": name or "unknown",
                "confidence": "verified" if matched_contact else "display_name",
                "trigger_exempt": True,
                "contact": matched_contact,
            }

        resolved_name = sname or sdisp
        return {
            "is_dm": False,
            "sender_id": sid,
            "sender_name": resolved_name,
            "confidence": "verified" if sid else ("display_name" if resolved_name else "unknown"),
            "trigger_exempt": False,
            "contact": matched_contact,
        }
