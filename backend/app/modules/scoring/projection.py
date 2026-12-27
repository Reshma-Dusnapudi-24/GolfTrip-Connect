"""Turns append-only score events into a scorecard, whatever order they arrived in.

An event replaces only events it names in `parents`, and only its own author's unless it is
an authorized resolution. Whatever is left unreplaced is a "head". Heads that disagree are a
conflict: neither value wins until someone settles it (SCR-002).
"""

from collections import defaultdict
from collections.abc import Iterable
from typing import Protocol


class Event(Protocol):
    id: object
    player_id: object
    hole: int
    result: str
    strokes: int | None
    parents: list
    actor_id: object
    kind: str


def value_of(event: Event) -> tuple[str, int | None]:
    return event.result, event.strokes


def heads(events: Iterable[Event]) -> list[Event]:
    """Unreplaced events for one player and hole, in a stable order."""
    by_id = {str(e.id): e for e in events}
    replaced = {pid for e in by_id.values() for pid in map(str, e.parents)
                if pid in by_id and pid != str(e.id)
                and (e.kind == "resolution" or by_id[pid].actor_id == e.actor_id)}
    return [by_id[k] for k in sorted(by_id) if k not in replaced]


def project(events: Iterable[Event]) -> dict[tuple[str, int], dict]:
    cells = defaultdict(list)
    for e in events:
        cells[(str(e.player_id), e.hole)].append(e)
    out = {}
    for cell, items in cells.items():
        top = heads(items)
        agreed = len({value_of(e) for e in top}) == 1
        out[cell] = {"conflict": not agreed, "heads": top, "result": top[0].result if agreed else None,
                     "strokes": top[0].strokes if agreed else None}
    return out


def known_scores(projection: dict, picked_up: str) -> dict[tuple[str, int], int | str]:
    """Conflicts and cleared holes count as not known yet, so results never use a disputed score."""
    return {cell: picked_up if c["result"] == "picked_up" else c["strokes"]
            for cell, c in projection.items() if not c["conflict"] and c["result"] != "cleared"}
