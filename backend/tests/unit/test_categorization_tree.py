from __future__ import annotations

from uuid import uuid4

from app.components.categorization.tree import (
    ancestors_of,
    build_forest,
    descendants_of,
    detect_cycle,
    path_to_root,
)


def test_build_forest_single_root() -> None:
    a, b, c = uuid4(), uuid4(), uuid4()
    rows = [
        (a, None, "Protein"),
        (b, a, "Chicken"),
        (c, a, "Beef"),
    ]
    forest = build_forest(rows)
    assert len(forest) == 1
    root = forest[0]
    assert root.name == "Protein"
    # Sorted alphabetically
    assert [c.name for c in root.children] == ["Beef", "Chicken"]


def test_build_forest_multiple_roots() -> None:
    a, b = uuid4(), uuid4()
    rows = [(a, None, "Fruits"), (b, None, "Vegetables")]
    forest = build_forest(rows)
    assert [n.name for n in forest] == ["Fruits", "Vegetables"]


def test_build_forest_treats_missing_parent_as_root() -> None:
    orphan_child = uuid4()
    rows = [(orphan_child, uuid4(), "Orphan")]
    forest = build_forest(rows)
    assert len(forest) == 1
    assert forest[0].name == "Orphan"


def test_detect_cycle_self_parent() -> None:
    a = uuid4()
    assert detect_cycle([(a, None, "A")], moving_id=a, new_parent_id=a) is True


def test_detect_cycle_descendant_parent() -> None:
    a, b, c = uuid4(), uuid4(), uuid4()
    # A -> B -> C; moving A under C would cycle.
    rows = [(a, None, "A"), (b, a, "B"), (c, b, "C")]
    assert detect_cycle(rows, moving_id=a, new_parent_id=c) is True
    assert detect_cycle(rows, moving_id=a, new_parent_id=b) is True


def test_detect_cycle_sibling_move_ok() -> None:
    a, b, c, d = uuid4(), uuid4(), uuid4(), uuid4()
    # A -> B, C -> D. Moving B under D is fine.
    rows = [(a, None, "A"), (b, a, "B"), (c, None, "C"), (d, c, "D")]
    assert detect_cycle(rows, moving_id=b, new_parent_id=d) is False


def test_detect_cycle_null_parent() -> None:
    a = uuid4()
    assert detect_cycle([(a, None, "A")], moving_id=a, new_parent_id=None) is False


def test_path_to_root() -> None:
    a, b, c = uuid4(), uuid4(), uuid4()
    rows = [(a, None, "Protein"), (b, a, "Poultry"), (c, b, "Chicken")]
    assert path_to_root(rows, c) == ["Protein", "Poultry", "Chicken"]
    assert path_to_root(rows, a) == ["Protein"]


def test_path_to_root_tolerates_cycle() -> None:
    # Should terminate rather than infinite-loop.
    a, b = uuid4(), uuid4()
    rows = [(a, b, "A"), (b, a, "B")]  # cycle A <-> B
    result = path_to_root(rows, a)
    assert "A" in result
    assert len(result) <= 2


def test_descendants_of_includes_root_and_transitive() -> None:
    meat, beef, chicken, steak = uuid4(), uuid4(), uuid4(), uuid4()
    rows = [
        (meat, None, "Meat"),
        (beef, meat, "Beef"),
        (chicken, meat, "Chicken"),
        (steak, beef, "Steak"),
    ]
    assert descendants_of(rows, meat) == {meat, beef, chicken, steak}
    assert descendants_of(rows, beef) == {beef, steak}
    assert descendants_of(rows, steak) == {steak}


def test_descendants_of_handles_cycle() -> None:
    a, b = uuid4(), uuid4()
    rows = [(a, b, "A"), (b, a, "B")]  # cycle
    # Should terminate and include both nodes without infinite-looping.
    result = descendants_of(rows, a)
    assert a in result
    assert b in result


def test_ancestors_of_returns_leaf_to_root() -> None:
    meat, beef, steak = uuid4(), uuid4(), uuid4()
    rows = [
        (meat, None, "Meat"),
        (beef, meat, "Beef"),
        (steak, beef, "Steak"),
    ]
    assert ancestors_of(rows, steak) == (steak, beef, meat)
    assert ancestors_of(rows, meat) == (meat,)


def test_ancestors_of_unknown_leaf_returns_empty() -> None:
    rows = [(uuid4(), None, "X")]
    assert ancestors_of(rows, uuid4()) == ()
