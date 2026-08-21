"""Contributor fingerprints for gated NavMesh heal rebakes.

Each feature that places bake-affecting content (CMS event rows, incidents,
future CMS 3D assets) syncs a stable key set under a contributor id. The bake
orchestrator compares snapshots and decides whether a heal rebake is needed
(e.g. after CMS event change). Immediate rebakes still use ``request_rebake()``.
"""
from __future__ import annotations

from typing import Dict, FrozenSet, Iterable


class HealRebakeRegistry:
    """Per-contributor key sets for heal-rebake gating."""

    def __init__(self) -> None:
        self._contributors: Dict[str, FrozenSet[str]] = {}

    def contributor_keys(self, contributor_id: str) -> FrozenSet[str]:
        cid = str(contributor_id or "").strip()
        if not cid:
            return frozenset()
        return self._contributors.get(cid, frozenset())

    def all_keys(self) -> FrozenSet[str]:
        merged: set[str] = set()
        for keys in self._contributors.values():
            merged.update(keys)
        return frozenset(merged)

    def sync_contributor(self, contributor_id: str, keys: Iterable[str]) -> bool:
        """Update one contributor; return True when a heal rebake should run.

        Generic contributors use set-diff gating (change + at least one side
        non-empty). CMS event rebake uses :meth:`sync_cms_event_rebake` instead.
        """
        cid = str(contributor_id or "").strip()
        if not cid:
            return False
        new_set = frozenset(
            str(key).strip() for key in keys if str(key or "").strip()
        )
        prev = self._contributors.get(cid, frozenset())
        if prev == new_set:
            return False
        self._contributors[cid] = new_set
        if not prev and not new_set:
            return False
        return True

    def sync_cms_event_rebake(self, contributor_id: str, row_ids: Iterable[str]) -> bool:
        """CMS event swap: heal rebake when *either* side had event-rebake opt-in rows."""
        cid = str(contributor_id or "").strip()
        if not cid:
            return False
        new_set = frozenset(
            str(row_id).strip() for row_id in row_ids if str(row_id or "").strip()
        )
        prev = self._contributors.get(cid, frozenset())
        rebake_needed = bool(prev) or bool(new_set)
        self._contributors[cid] = new_set
        return rebake_needed
