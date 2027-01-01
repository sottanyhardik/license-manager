"""Boolean condition-tree walker shared by the pivot and planning rule engines.

Only the tree mechanics live here (limits, shape checks, AND/OR/NOT). Each engine keeps its own
operator spelling, leaf vocabulary and error messages and plugs them in through callbacks, so
stored rules behave exactly as before.
"""
from __future__ import annotations

from typing import Any, Callable, Optional

MAX_NODES = 128
MAX_DEPTH = 12


def validate_tree(
    node: Any,
    *,
    group: Callable[[dict, int], Optional[list]],
    leaf: Callable[[dict], None],
    error: Callable[[str], Exception],
    too_large: str,
    not_object: str,
) -> None:
    """Enforce MAX_NODES/MAX_DEPTH and dict shape; ``group(node, depth)`` returns the (validated)
    children of a group node or None for a leaf; ``leaf`` validates a leaf. Raises ``error(msg)``."""
    count = 0

    def walk(n, depth):
        nonlocal count
        count += 1
        if count > MAX_NODES or depth > MAX_DEPTH:
            raise error(too_large)
        if not isinstance(n, dict):
            raise error(not_object)
        kids = group(n, depth)
        if kids is None:
            leaf(n)
            return
        for kid in kids:
            walk(kid, depth + 1)

    walk(node, 0)


def evaluate_tree(
    node: dict,
    *,
    group: Callable[[dict], Optional[tuple[str, list]]],
    leaf: Callable[[dict], bool],
) -> bool:
    """``group(node)`` returns ('and'|'or'|'not', children) or None for a leaf. Empty AND/OR/NOT
    match nothing (never the vacuous truth of all([]))."""
    spec = group(node)
    if spec is None:
        return leaf(node)
    op, kids = spec
    if not kids:
        return False
    if op == "and":
        return all(evaluate_tree(k, group=group, leaf=leaf) for k in kids)
    if op == "or":
        return any(evaluate_tree(k, group=group, leaf=leaf) for k in kids)
    return not evaluate_tree(kids[0], group=group, leaf=leaf)
