"""Strict Elephant-Goldfish Method (EGM) runtime gate & manifest verifier."""
from __future__ import annotations

import datetime
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import tempfile
from typing import Any

SCHEMA_VERSION = 1
MAX_FILE_BYTES = 4 * 1024 * 1024
MAX_JSON_BYTES = 1024 * 1024
MAX_TOTAL_BYTES = 16 * 1024 * 1024
MAX_MANIFEST_FILES = 128

_ID_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,63}\Z")
_HASH_RE = re.compile(r"[0-9a-f]{64}\Z")
_COMP_RE = re.compile(r"[A-Za-z0-9_.-]+\Z")
_DEVICE_RE = re.compile(r"(?:CON|PRN|AUX|NUL|COM[1-9]|LPT[1-9])\Z", re.I)

DESIGN_REVIEW_ROLES = ("comprehension", "criticism", "readiness")
RESOLVED_DISPOSITIONS = frozenset({"resolved_verified", "rejected_with_evidence", "risk_accepted"})


class EGMGateError(Exception):
    """Structured fail-closed EGM validation failure."""

    def __init__(self, code: str, message: str) -> None:
        self.code = str(code)[:128]
        self.message = str(message)[:2000]
        super().__init__(f"{self.code}: {self.message}")


def _require(cond: Any, message: str, code: str = "invalid_evidence") -> None:
    if not cond:
        raise EGMGateError(code, message)


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def canonical_json(obj: Any) -> bytes:
    try:
        return json.dumps(
            obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False
        ).encode("utf-8")
    except (ValueError, TypeError, UnicodeError) as exc:
        raise EGMGateError("invalid_json", f"Cannot encode canonical JSON: {exc}") from None


def safe_relative_path(rel: str) -> str:
    _require(isinstance(rel, str) and 0 < len(rel) <= 1024 and rel.isascii(), "Path must be bounded ASCII", "unsafe_path")
    for part in rel.split("/"):
        _require(
            part not in ("", ".", "..")
            and _COMP_RE.fullmatch(part) is not None
            and not part.endswith(".")
            and not _DEVICE_RE.fullmatch(part.split(".")[0]),
            f"Unsafe relative path: {rel}",
            "unsafe_path",
        )
    return rel


def validate_root(root: Path | str) -> Path:
    supplied = Path(root)
    if not supplied.is_absolute():
        supplied = Path.cwd() / supplied
    cursor = Path(supplied.anchor)
    for part in supplied.parts[1:]:
        cursor = cursor / part
        try:
            st = cursor.lstat()
        except OSError:
            raise EGMGateError("unsafe_root", f"Unavailable root ancestor: {cursor}") from None
        _require(
            not stat.S_ISLNK(st.st_mode) and stat.S_ISDIR(st.st_mode),
            f"Root and ancestors must be real directories: {cursor}",
            "unsafe_root",
        )
    return supplied.resolve()


def _resolve_regular_file(root: Path, rel: str) -> Path:
    safe_relative_path(rel)
    root = validate_root(root)
    cursor = root
    parts = rel.split("/")
    for idx, part in enumerate(parts):
        cursor = cursor / part
        try:
            st = cursor.lstat()
        except FileNotFoundError:
            raise EGMGateError("missing_file", f"Missing file: {rel}") from None
        except OSError:
            raise EGMGateError("unsafe_path", f"Cannot inspect path: {rel}") from None
        _require(not stat.S_ISLNK(st.st_mode), f"Symlink disallowed: {rel}", "unsafe_path")
        if idx < len(parts) - 1:
            _require(stat.S_ISDIR(st.st_mode), f"Expected directory for parent in: {rel}", "unsafe_path")
        else:
            _require(stat.S_ISREG(st.st_mode), f"Expected regular file: {rel}", "unsafe_path")
    resolved = cursor.resolve()
    _require(resolved.is_relative_to(root), f"Path escaped root: {rel}", "unsafe_path")
    return cursor


def read_safe_bytes(root: Path, rel: str, max_bytes: int = MAX_FILE_BYTES) -> bytes:
    target = _resolve_regular_file(root, rel)
    try:
        data = target.read_bytes()
    except OSError as exc:
        raise EGMGateError("read_error", f"Cannot read {rel}: {exc}") from None
    _require(len(data) <= max_bytes, f"File exceeds max_bytes ({len(data)} > {max_bytes}): {rel}", "file_limit")
    return data


def _no_dup_pairs(items: list[tuple[str, Any]]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for k, v in items:
        _require(k not in out, f"Duplicate JSON key: {k}", "invalid_json")
        out[k] = v
    return out


def parse_json_bytes(data: bytes, label: str = "json") -> dict[str, Any]:
    _require(len(data) <= MAX_JSON_BYTES, f"{label}: JSON exceeds 1 MiB", "json_limit")
    try:
        obj = json.loads(
            data.decode("utf-8"),
            object_pairs_hook=_no_dup_pairs,
            parse_constant=lambda c: (_ for _ in ()).throw(EGMGateError("invalid_json", f"Nonfinite constant: {c}")),
        )
    except EGMGateError:
        raise
    except (ValueError, UnicodeError, RecursionError):
        raise EGMGateError("invalid_json", f"{label}: malformed UTF-8 JSON") from None
    _require(isinstance(obj, dict), f"{label}: JSON root must be an object", "invalid_json")
    return obj


def load_json_strict(root: Path, rel: str) -> dict[str, Any]:
    return parse_json_bytes(read_safe_bytes(root, rel, MAX_JSON_BYTES), rel)


def atomic_write_bytes(root: Path, rel: str, data: bytes) -> Path:
    root = validate_root(root)
    safe_relative_path(rel)
    _require(isinstance(data, (bytes, bytearray)) and len(data) <= MAX_FILE_BYTES, "Output exceeds byte limit", "unsafe_output")
    target = root / rel
    target.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = None
    try:
        fd, tmp_name = tempfile.mkstemp(prefix=".egm-", dir=str(target.parent))
        tmp_path = Path(tmp_name)
        with os.fdopen(fd, "wb") as stream:
            stream.write(data)
            stream.flush()
        os.replace(tmp_path, target)
        tmp_path = None
        return target
    finally:
        if tmp_path is not None and tmp_path.exists():
            try:
                tmp_path.unlink()
            except OSError:
                pass


def _closed_keys(obj: dict[str, Any], expected: str, label: str) -> None:
    _require(isinstance(obj, dict) and set(obj) == set(expected.split()), f"{label}: missing or unexpected keys")
    _require(obj.get("schema_version") == SCHEMA_VERSION, f"{label}: unsupported schema_version")


def _nonempty_str(val: Any, label: str, *, allow_empty: bool = False) -> str:
    _require(isinstance(val, str) and (allow_empty or bool(val.strip())), f"{label}: expected nonempty string")
    return val


def _ident(val: Any, label: str) -> str:
    _require(isinstance(val, str) and _ID_RE.fullmatch(val) is not None, f"{label}: invalid ID")
    return val


def _hash(val: Any, label: str, *, nullable: bool = False) -> str | None:
    if val is None and nullable:
        return None
    _require(isinstance(val, str) and _HASH_RE.fullmatch(val) is not None, f"{label}: invalid SHA-256")
    return val


def _unique_paths(vals: Any, label: str) -> list[str]:
    _require(isinstance(vals, list), f"{label}: expected list")
    cleaned = [safe_relative_path(v) for v in vals]
    _require(len(set(cleaned)) == len(cleaned), f"{label}: duplicate path")
    _require(len({v.casefold() for v in cleaned}) == len(cleaned), f"{label}: casefold path collision", "unsafe_path")
    return cleaned


def validate_task(task: dict[str, Any]) -> dict[str, Any]:
    _closed_keys(
        task,
        "schema_version task_id main_session_id mode protocol_id scope authority design_inputs implementation_files test_files config_files acceptance stop_conditions",
        "task.json",
    )
    _ident(task["task_id"], "task_id")
    _ident(task["main_session_id"], "main_session_id")
    _require(task["mode"] in ("implementation", "design_only"), "task.json: unsupported mode")
    _nonempty_str(task["protocol_id"], "protocol_id")
    _nonempty_str(task["scope"], "scope")
    auth = task["authority"]
    _require(isinstance(auth, dict) and set(auth) == {"level", "reference", "allowed_actions", "prohibited_actions"}, "task.json: invalid authority")
    _require(auth["level"] == "operator_attested", "task.json: authority.level must be operator_attested")
    _nonempty_str(auth["reference"], "authority.reference")
    _require(isinstance(auth["allowed_actions"], list) and len(auth["allowed_actions"]) > 0, "task.json: allowed_actions required")
    _require(isinstance(auth["prohibited_actions"], list), "task.json: prohibited_actions invalid")
    for field in ("design_inputs", "implementation_files", "test_files", "config_files"):
        _unique_paths(task[field], f"task.json:{field}")
    if task["mode"] == "implementation":
        _require(task["implementation_files"] and task["test_files"], "task.json: implementation mode requires implementation_files and test_files")
    _require(isinstance(task["acceptance"], list) and len(task["acceptance"]) > 0, "task.json: acceptance required")
    cids: set[str] = set()
    for crit in task["acceptance"]:
        _require(isinstance(crit, dict) and set(crit) == {"id", "pass_condition", "fail_condition", "test_ids"}, "task.json: invalid criterion")
        cid = _ident(crit["id"], "criterion id")
        _require(cid not in cids, f"Duplicate criterion ID: {cid}")
        cids.add(cid)
        _nonempty_str(crit["pass_condition"], f"{cid}.pass_condition")
        _nonempty_str(crit["fail_condition"], f"{cid}.fail_condition")
        _require(isinstance(crit["test_ids"], list) and (task["mode"] != "implementation" or len(crit["test_ids"]) > 0), f"{cid}.test_ids required")
    _require(isinstance(task["stop_conditions"], list) and len(task["stop_conditions"]) > 0, "task.json: stop_conditions required")
    return task


def validate_adoption(adoption: dict[str, Any], task: dict[str, Any]) -> dict[str, Any]:
    _closed_keys(adoption, "schema_version level status main_session_id catalog_sha256 sources limits", "adoption.json")
    _require(adoption["level"] == "operator_attested", "adoption.json: invalid level")
    _require(adoption["status"] == "complete", "adoption.json: status must be complete")
    _require(adoption["main_session_id"] == task["main_session_id"], "adoption.json: main_session_id mismatch")
    _hash(adoption["catalog_sha256"], "adoption.json: catalog_sha256")
    _nonempty_str(adoption["limits"], "adoption.json: limits")
    _require(isinstance(adoption["sources"], list) and len(adoption["sources"]) > 0, "adoption.json: sources required")
    for src in adoption["sources"]:
        _require(isinstance(src, dict) and set(src) == {"id", "sha256", "segments", "read_segments", "gaps"}, "adoption.json: invalid source")
        _ident(src["id"], "adoption source id")
        _hash(src["sha256"], "adoption source sha256")
        _require(set(src["segments"]) == set(src["read_segments"]) and len(src["segments"]) > 0, f"adoption.json: incomplete segments for {src['id']}")
        _require(isinstance(src["gaps"], list) and len(src["gaps"]) == 0, f"adoption.json: unresolved gaps for {src['id']}")
    return adoption


def _manifest_input_paths(task: dict[str, Any], kind: str) -> list[str]:
    names = ["task.json", "adoption.json", "concepts.md", "design.md", *task["design_inputs"]]
    if kind == "implementation":
        names.extend([*task["implementation_files"], *task["test_files"], *task["config_files"]])
    ordered = sorted(set(names))
    _require(len(ordered) <= MAX_MANIFEST_FILES, "Manifest exceeds 128 files", "manifest_limit")
    return ordered


def build_manifest(root: Path | str, kind: str) -> dict[str, Any]:
    root = validate_root(root)
    _require(kind in ("design", "implementation"), f"Invalid manifest kind: {kind}")
    task = validate_task(load_json_strict(root, "task.json"))
    adoption = validate_adoption(load_json_strict(root, "adoption.json"), task)
    design_digest = None
    if kind == "implementation":
        _require(task["mode"] == "implementation", "Implementation manifest requires implementation mode")
        design_digest = validate_current_manifest(root, "design")["digest"]
    entries, total = [], 0
    for rel in _manifest_input_paths(task, kind):
        data = read_safe_bytes(root, rel)
        if rel in ("concepts.md", "design.md"):
            try:
                _require(bool(data.decode("utf-8").strip()), f"{rel}: empty text")
            except UnicodeError:
                raise EGMGateError("invalid_text", f"{rel}: must be UTF-8") from None
        total += len(data)
        _require(total <= MAX_TOTAL_BYTES, "Manifest total bytes exceed 16 MiB", "manifest_limit")
        entries.append({"path": rel, "sha256": sha256_bytes(data), "bytes": len(data)})
    obj: dict[str, Any] = {
        "schema_version": SCHEMA_VERSION,
        "task_id": task["task_id"],
        "kind": kind,
        "design_digest": design_digest,
        "source_catalog_sha256": adoption["catalog_sha256"],
        "files": entries,
    }
    obj["digest"] = sha256_bytes(canonical_json(obj))
    return obj


def validate_current_manifest(root: Path | str, kind: str) -> dict[str, Any]:
    root = validate_root(root)
    rel = f"{kind}-manifest.json"
    actual = load_json_strict(root, rel)
    _closed_keys(actual, "schema_version task_id kind design_digest source_catalog_sha256 files digest", rel)
    expected = build_manifest(root, kind)
    _require(actual == expected, f"{rel}: stale or mismatched snapshot (re-freeze required)", "stale_manifest")
    return actual


def freeze_manifest(root: Path | str, kind: str, *, require_readiness_for_impl: bool = True) -> dict[str, Any]:
    root = validate_root(root)
    if kind == "implementation" and require_readiness_for_impl:
        readiness = validate_readiness(root)
        _require(readiness["passed"], f"Readiness gate must pass before implementation freeze: {readiness['checks']}", "readiness_failed")
    manifest = build_manifest(root, kind)
    atomic_write_bytes(root, f"{kind}-manifest.json", canonical_json(manifest))
    return manifest


def cold_review_input_paths(manifest: dict[str, Any]) -> list[str]:
    """Return exact cold-reviewer inputs derived from frozen manifest, excluding concepts.md."""
    return sorted(f["path"] for f in manifest["files"] if f["path"] != "concepts.md")


def validate_review(root: Path, role: str, task: dict[str, Any], manifest: dict[str, Any]) -> dict[str, Any]:
    rel = f"reviews/{role}.json"
    obj = load_json_strict(root, rel)
    _closed_keys(
        obj,
        "schema_version report_id task_id role target_digest session_id main_session_id context provenance provided_inputs read_inputs access_gaps interpretation limits verdict findings",
        rel,
    )
    for k in ("report_id", "task_id", "session_id", "main_session_id"):
        _ident(obj[k], f"{rel}:{k}")
    _require(obj["role"] == role, f"{rel}: role mismatch")
    _require(obj["context"] == "cold", f"{rel}: context must be cold")
    _require(obj["provenance"] == "operator_attested", f"{rel}: provenance must be operator_attested")
    _require(obj["verdict"] in ("no_blockers", "concerns", "blocked"), f"{rel}: invalid verdict")
    _require(obj["task_id"] == task["task_id"], f"{rel}: task_id mismatch")
    _require(obj["main_session_id"] == task["main_session_id"], f"{rel}: main_session_id mismatch")
    _require(obj["session_id"] != task["main_session_id"], f"{rel}: cold reviewer session must differ from main session")
    _require(obj["target_digest"] == manifest["digest"], f"{rel}: target_digest stale (manifest changed)")
    expected_inputs = set(cold_review_input_paths(manifest))
    _require("concepts.md" not in set(obj["provided_inputs"]), f"{rel}: concepts.md leaked into cold review packet")
    _require(set(_unique_paths(obj["provided_inputs"], f"{rel}:provided")) == expected_inputs, f"{rel}: provided_inputs mismatch")
    _require(set(_unique_paths(obj["read_inputs"], f"{rel}:read")) == expected_inputs, f"{rel}: read_inputs mismatch")
    _require(isinstance(obj["access_gaps"], list) and len(obj["access_gaps"]) == 0, f"{rel}: access_gaps remain")
    _nonempty_str(obj["interpretation"], f"{rel}:interpretation")
    _nonempty_str(obj["limits"], f"{rel}:limits")
    _require(isinstance(obj["findings"], list), f"{rel}: findings must be list")
    fids: set[str] = set()
    for f in obj["findings"]:
        _require(
            isinstance(f, dict) and set(f) == {"id", "severity", "blocking", "location", "evidence", "consequence", "required_action", "uncertainty"},
            f"{rel}: finding must use exact closed schema",
        )
        fid = _ident(f["id"], f"{rel}:finding.id")
        _require(fid not in fids, f"{rel}: duplicate finding ID {fid}")
        fids.add(fid)
        _require(f["severity"] in ("low", "medium", "high", "critical"), f"{rel}: invalid severity")
        _require(isinstance(f["blocking"], bool), f"{rel}: blocking must be bool")
        _require(f["severity"] not in ("high", "critical") or f["blocking"], f"{rel}: high/critical finding must block")
        for n in ("location", "evidence", "consequence", "required_action", "uncertainty"):
            _nonempty_str(f[n], f"{rel}:{fid}.{n}")
    _require(obj["verdict"] != "blocked" and not any(f["blocking"] for f in obj["findings"]), f"{rel}: blocking finding open", "blocking_review")
    return obj


def validate_ledger(root: Path, scope: str, task: dict[str, Any], manifest: dict[str, Any], reviews: list[dict[str, Any]]) -> dict[str, Any]:
    rel = f"{scope}-ledger.json"
    obj = load_json_strict(root, rel)
    _closed_keys(obj, "schema_version task_id scope target_digest decisions conflicts", rel)
    _require(obj["task_id"] == task["task_id"] and obj["scope"] == scope, f"{rel}: task/scope mismatch")
    _require(obj["target_digest"] == manifest["digest"], f"{rel}: stale target_digest")
    universe = {f"{r['report_id']}:{f['id']}" for r in reviews for f in r["findings"]}
    frozen = {f["path"] for f in manifest["files"]}
    _require(isinstance(obj["decisions"], list), f"{rel}: decisions must be list")
    seen_ids: set[str] = set()
    for dec in obj["decisions"]:
        _require(
            isinstance(dec, dict) and set(dec) == {"finding_id", "disposition", "rationale", "evidence_paths", "owner", "authority_reference"},
            f"{rel}: invalid decision schema",
        )
        ref = _nonempty_str(dec["finding_id"], f"{rel}:finding_id")
        _require(ref not in seen_ids, f"{rel}: duplicate decision for {ref}")
        seen_ids.add(ref)
        _require(dec["disposition"] in RESOLVED_DISPOSITIONS, f"{rel}: unresolved disposition {dec['disposition']}")
        ev = _unique_paths(dec["evidence_paths"], f"{rel}:evidence_paths")
        _require(ev and set(ev) <= frozen, f"{rel}: evidence_paths must reference frozen manifest paths")
        for n in ("rationale", "owner", "authority_reference"):
            _nonempty_str(dec[n], f"{rel}:{n}")
    _require(seen_ids == universe, f"{rel}: decisions do not cover exact scoped findings")
    _require(isinstance(obj["conflicts"], list), f"{rel}: conflicts must be list")
    for conf in obj["conflicts"]:
        _require(isinstance(conf, dict) and set(conf) == {"finding_ids", "status", "rationale", "evidence_paths"}, f"{rel}: invalid conflict schema")
        _require(len(conf["finding_ids"]) >= 2 and set(conf["finding_ids"]) <= universe, f"{rel}: invalid conflict finding_ids")
        _require(conf["status"] == "resolved", f"{rel}: open conflict remains")
        _nonempty_str(conf["rationale"], f"{rel}: conflict rationale")
        ev = _unique_paths(conf["evidence_paths"], f"{rel}: conflict evidence_paths")
        _require(ev and set(ev) <= frozen, f"{rel}: conflict evidence_paths must reference frozen paths")
    return obj


def validate_test_evidence(root: Path, task: dict[str, Any], impl_manifest: dict[str, Any]) -> tuple[dict[str, Any], dict[str, Any]]:
    receipt = load_json_strict(root, "runs/local/receipt.json")
    result_raw = read_safe_bytes(root, "runs/local/result.json", MAX_JSON_BYTES)
    result = parse_json_bytes(result_raw, "runs/local/result.json")
    _require(receipt.get("schema_version") == SCHEMA_VERSION and result.get("schema_version") == SCHEMA_VERSION, "Unsupported test evidence schema")
    _require(receipt.get("task_id") == task["task_id"], "runs/local/receipt.json: task_id mismatch")
    _require(
        receipt.get("implementation_digest") == impl_manifest["digest"]
        and receipt.get("before_digest") == impl_manifest["digest"]
        and receipt.get("after_digest") == impl_manifest["digest"],
        "runs/local/receipt.json: stale implementation digest (re-run tests after changes)",
        "stale_tests",
    )
    _require(sha256_bytes(result_raw) == receipt.get("result_sha256"), "runs/local/receipt.json: result_sha256 mismatch")
    _require(
        receipt.get("classification") == "passed"
        and receipt.get("exit_code") == 0
        and not receipt.get("timed_out")
        and not receipt.get("output_limited"),
        "runs/local/receipt.json: test run did not pass cleanly",
        "tests_failed",
    )
    _require(
        isinstance(result.get("tests_run"), int)
        and result["tests_run"] > 0
        and not result.get("discovery_errors")
        and all(t.get("status") == "passed" for t in result.get("tests", [])),
        "runs/local/result.json: not all tests passed",
        "tests_failed",
    )
    passed_ids = {t["id"] for t in result.get("tests", []) if t.get("status") == "passed"}
    mapped = {tid for crit in task["acceptance"] for tid in crit["test_ids"]}
    _require(mapped <= passed_ids, f"Unpassed acceptance test IDs: {sorted(mapped - passed_ids)}", "tests_failed")
    return receipt, result


def validate_readiness(root: Path | str) -> dict[str, Any]:
    root = validate_root(root)
    report: dict[str, Any] = {"schema_version": SCHEMA_VERSION, "gate": "readiness", "task_id": None, "passed": False, "checks": []}
    try:
        task = validate_task(load_json_strict(root, "task.json"))
        report["task_id"] = task["task_id"]
        design = validate_current_manifest(root, "design")
        reviews = [validate_review(root, role, task, design) for role in DESIGN_REVIEW_ROLES]
        _require(len({r["report_id"] for r in reviews}) == len(reviews), "Duplicate design review report_id")
        _require(len({r["session_id"] for r in reviews}) == len(reviews), "Design reviews must use distinct cold sessions")
        validate_ledger(root, "design", task, design, reviews)
        report["design_digest"] = design["digest"]
        report["review_report_ids"] = [r["report_id"] for r in reviews]
        report["checks"].append({"code": "readiness", "passed": True, "detail": "Frozen design, cold reviews, and design ledger validated"})
        report["passed"] = True
    except EGMGateError as exc:
        report["checks"].append({"code": exc.code, "passed": False, "detail": exc.message})
    return report


def validate_completion(root: Path | str) -> dict[str, Any]:
    root = validate_root(root)
    readiness = validate_readiness(root)
    report: dict[str, Any] = {
        "schema_version": SCHEMA_VERSION,
        "gate": "completion",
        "task_id": readiness.get("task_id"),
        "passed": False,
        "checks": list(readiness["checks"]),
    }
    if not readiness["passed"]:
        return report
    try:
        task = validate_task(load_json_strict(root, "task.json"))
        _require(task["mode"] == "implementation", "Design-only task cannot pass completion gate")
        design = validate_current_manifest(root, "design")
        design_reviews = [load_json_strict(root, f"reviews/{r}.json") for r in DESIGN_REVIEW_ROLES]
        impl = validate_current_manifest(root, "implementation")
        test_receipt, _ = validate_test_evidence(root, task, impl)
        code_rev = validate_review(root, "code", task, impl)
        all_revs = [*design_reviews, code_rev]
        _require(len({r["report_id"] for r in all_revs}) == len(all_revs), "Code review report_id collides with design review")
        _require(len({r["session_id"] for r in all_revs}) == len(all_revs), "Code review session_id collides with design review")
        validate_ledger(root, "code", task, impl, [code_rev])
        report.update({
            "passed": True,
            "design_digest": design["digest"],
            "implementation_digest": impl["digest"],
            "test_result_sha256": test_receipt["result_sha256"],
            "code_review_id": code_rev["report_id"],
            "checks": [
                *readiness["checks"],
                {"code": "observed_tests", "passed": True, "detail": "Current test receipt and mapped criteria passed"},
                {"code": "code_review", "passed": True, "detail": "Current cold code review and code ledger validated"},
            ],
        })
    except EGMGateError as exc:
        report["checks"].append({"code": exc.code, "passed": False, "detail": exc.message})
    return report
