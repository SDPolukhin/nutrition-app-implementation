"""Pure tree helpers for the Categorization component.

These functions operate on lists of (id, parent_id, name) tuples and are
isolated from the DB layer so they can be unit-tested directly.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from uuid import UUID


@dataclass
class CategoryNode:
    id: UUID
    name: str
    parent_id: UUID | None
    children: list["CategoryNode"] = field(default_factory=list)


def build_forest(rows: list[tuple[UUID, UUID | None, str]]) -> list[CategoryNode]:
    """Build a forest of CategoryNodes from flat (id, parent_id, name) rows.

    Rows referencing a parent absent from the input become roots. Results
    are sorted alphabetically by name at every level for deterministic
    output.
    """
    by_id: dict[UUID, CategoryNode] = {
        row[0]: CategoryNode(id=row[0], name=row[2], parent_id=row[1]) for row in rows
    }
    roots: list[CategoryNode] = []
    for node in by_id.values():
        if node.parent_id is not None and node.parent_id in by_id:
            by_id[node.parent_id].children.append(node)
        else:
            roots.append(node)

    def _sort(nodes: list[CategoryNode]) -> None:
        nodes.sort(key=lambda n: n.name.lower())
        for n in nodes:
            _sort(n.children)

    _sort(roots)
    return roots


def detect_cycle(
    rows: list[tuple[UUID, UUID | None, str]],
    *,
    moving_id: UUID,
    new_parent_id: UUID | None,
) -> bool:
    """Return True if reparenting ``moving_id`` under ``new_parent_id`` would
    create a cycle. A cycle exists iff ``new_parent_id`` is ``moving_id``
    itself or any descendant of it.
    """
    if new_parent_id is None:
        return False
    if new_parent_id == moving_id:
        return True

    children_by_parent: dict[UUID, list[UUID]] = {}
    for node_id, parent_id, _name in rows:
        if parent_id is not None:
            children_by_parent.setdefault(parent_id, []).append(node_id)

    stack = list(children_by_parent.get(moving_id, []))
    while stack:
        curr = stack.pop()
        if curr == new_parent_id:
            return True
        stack.extend(children_by_parent.get(curr, []))
    return False


def descendants_of(
    rows: list[tuple[UUID, UUID | None, str]], root_id: UUID
) -> set[UUID]:
    """Return the set of ``root_id`` plus every node transitively beneath it.

    Used to make "list foods in category" cover the whole subtree — a
    steak assigned to Beef should still appear under Meat. Defensive
    against cycles (won't recurse forever if the input is malformed).
    """
    children_by_parent: dict[UUID, list[UUID]] = {}
    for node_id, parent_id, _name in rows:
        if parent_id is not None:
            children_by_parent.setdefault(parent_id, []).append(node_id)

    result: set[UUID] = {root_id}
    stack: list[UUID] = list(children_by_parent.get(root_id, []))
    while stack:
        curr = stack.pop()
        if curr in result:
            continue
        result.add(curr)
        stack.extend(children_by_parent.get(curr, []))
    return result


def ancestors_of(
    rows: list[tuple[UUID, UUID | None, str]], leaf_id: UUID
) -> tuple[UUID, ...]:
    """Return the chain of category ids from ``leaf_id`` up to the root,
    inclusive. Used by recipe validation to bucket each ingredient's
    weight under both its direct category and every parent — so a
    "Meat" constraint is satisfied by a Beef-assigned ingredient.
    """
    by_id = {row[0]: row for row in rows}
    chain: list[UUID] = []
    curr: UUID | None = leaf_id
    seen: set[UUID] = set()
    while curr is not None:
        if curr in seen:
            break  # defensive: cycle in input
        seen.add(curr)
        row = by_id.get(curr)
        if row is None:
            break
        chain.append(curr)
        curr = row[1]
    return tuple(chain)


def path_to_root(
    rows: list[tuple[UUID, UUID | None, str]], leaf_id: UUID
) -> list[str]:
    """Return the list of names from the root down to ``leaf_id`` inclusive."""
    by_id = {row[0]: row for row in rows}
    chain: list[str] = []
    curr: UUID | None = leaf_id
    seen: set[UUID] = set()
    while curr is not None:
        if curr in seen:
            break  # defensive: cycle in input
        seen.add(curr)
        row = by_id.get(curr)
        if row is None:
            break
        chain.append(row[2])
        curr = row[1]
    chain.reverse()
    return chain
