"""3-Domain RBAC Physical Memory Firewall (Public_Client / Private_Company / Internal_Dev)."""
from __future__ import annotations

from dataclasses import dataclass

from ..models import AgentProfile, MemoryDomain


class DomainIsolationError(PermissionError):
    """Raised when an AgentProfile attempts to read or write an unauthorized memory domain."""


@dataclass(frozen=True)
class MemoryRecord:
    record_id: str
    domain: MemoryDomain
    namespace: str
    content: str
    provenance: str = "verified"


_READ_MATRIX: dict[MemoryDomain, frozenset[MemoryDomain]] = {
    MemoryDomain.PUBLIC_CLIENT: frozenset({MemoryDomain.PUBLIC_CLIENT}),
    MemoryDomain.PRIVATE_COMPANY: frozenset({MemoryDomain.PUBLIC_CLIENT, MemoryDomain.PRIVATE_COMPANY}),
    MemoryDomain.INTERNAL_DEV: frozenset({MemoryDomain.PUBLIC_CLIENT, MemoryDomain.PRIVATE_COMPANY, MemoryDomain.INTERNAL_DEV}),
}


class RBACMemoryFirewall:
    """Hard deterministic data-layer memory & tool boundary."""

    def __init__(self) -> None:
        self._records: list[MemoryRecord] = []

    def write(self, profile: AgentProfile, record: MemoryRecord) -> None:
        if record.domain != profile.domain and profile.domain != MemoryDomain.INTERNAL_DEV:
            raise DomainIsolationError(
                f"Profile {profile.profile_id} ({profile.domain.value}) cannot write to {record.domain.value}"
            )
        self._records.append(record)

    def query(self, profile: AgentProfile, *, namespace: str | None = None) -> list[MemoryRecord]:
        allowed_domains = _READ_MATRIX[profile.domain]
        out: list[MemoryRecord] = []
        for r in self._records:
            if r.domain not in allowed_domains:
                continue
            if namespace is not None and r.namespace != namespace:
                continue
            out.append(r)
        return out

    @staticmethod
    def assert_tool_allowed(profile: AgentProfile, tool_name: str) -> None:
        if "*" in profile.allowed_tools:
            return
        if tool_name not in profile.allowed_tools:
            raise DomainIsolationError(
                f"Tool {tool_name!r} denied for profile {profile.profile_id} ({profile.domain.value})"
            )
