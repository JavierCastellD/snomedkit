"""Graph searches behind the hierarchy methods of ``Snomed``.

``neighbours`` is a function that returns the IDs directly connected to a given ID.
"""

from __future__ import annotations

from collections import deque
from collections.abc import Callable, Collection, Iterable

Neighbours = Callable[[int], Iterable[int]]


def reachable(start: int, neighbours: Neighbours, stop: Collection[int] = ()) -> set[int]:
    """Return every node reachable from ``start``, itself included.

    Nodes in ``stop`` are neither included nor expanded.
    """
    found = {start}
    to_visit = deque([start])
    while to_visit:
        for node in neighbours(to_visit.popleft()):
            if node not in found and node not in stop:
                found.add(node)
                to_visit.append(node)
    return found


def shortest_path(start: int, end: int, neighbours: Neighbours) -> list[int] | None:
    """Return the shortest path between two nodes of an undirected graph, or ``None``.

    Searches from both ends at once, level by level, which visits far fewer nodes than
    searching from one end only. If several paths are equally short, the result is the one a
    plain breadth-first search from ``start`` finds: at every step, the first neighbour (in the
    order given by ``neighbours``) that lies on a shortest path.

    ``neighbours`` must be symmetric: if B is a neighbour of A, A is a neighbour of B.
    """
    if start == end:
        return [start]

    # Distance from each end to the nodes found so far, and the newest level on each side.
    from_start, from_end = {start: 0}, {end: 0}
    start_levels, end_level = [[start]], [end]
    end_depth = 0
    met = False
    while not met:
        forward = len(start_levels[-1]) <= len(end_level)  # expand the smaller side
        level = start_levels[-1] if forward else end_level
        found, other = (from_start, from_end) if forward else (from_end, from_start)
        depth = len(start_levels) if forward else end_depth + 1

        next_level = []
        for node in level:
            for neighbour in neighbours(node):
                if neighbour not in found:
                    found[neighbour] = depth
                    next_level.append(neighbour)
                    met = met or neighbour in other
        if not next_level:
            return None  # one side is exhausted: the nodes are not connected
        if forward:
            start_levels.append(next_level)
        else:
            end_level, end_depth = next_level, depth

    # The shortest paths cross from one search to the other at distance ``middle`` from start.
    middle = len(start_levels) - 1
    length = middle + end_depth

    # on_path[k]: nodes at distance k from start that lie on a shortest path, for k <= middle.
    on_path: list[set[int]] = [set() for _ in range(middle + 1)]
    on_path[middle] = {n for n in start_levels[middle] if from_end.get(n) == end_depth}
    for k in range(middle - 1, -1, -1):
        on_path[k] = {
            neighbour
            for node in on_path[k + 1]
            for neighbour in neighbours(node)
            if from_start.get(neighbour) == k
        }

    path = [start]
    for k in range(1, length + 1):
        for neighbour in neighbours(path[-1]):
            if neighbour in on_path[k] if k <= middle else from_end.get(neighbour) == length - k:
                path.append(neighbour)
                break
    return path


def shortest_distance(start: int, end: int, neighbours: Neighbours) -> int | None:
    """Return the number of steps of the shortest route from ``start`` to ``end``, or ``None``."""
    seen = {start}
    level = [start]
    distance = 0
    while level:
        if end in level:
            return distance
        next_level = []
        for node in level:
            for neighbour in neighbours(node):
                if neighbour not in seen:
                    seen.add(neighbour)
                    next_level.append(neighbour)
        level = next_level
        distance += 1
    return None


def longest_distance(start: int, end: int, neighbours: Neighbours) -> int | None:
    """Return the number of steps of the longest route from ``start`` to ``end``.

    Returns ``None`` if there is no route, or if a cycle makes the longest route undefined.
    """
    nodes = reachable(start, neighbours)
    if end not in nodes:
        return None

    # Visit each node only after every node that leads to it (topological order), so its
    # longest distance is final when it is used.
    pending = dict.fromkeys(nodes, 0)
    for node in nodes:
        for neighbour in neighbours(node):
            pending[neighbour] += 1

    distance = dict.fromkeys(nodes, 0)
    ready = [start] if pending[start] == 0 else []
    while ready:
        node = ready.pop()
        if node == end:
            return distance[node]
        for neighbour in neighbours(node):
            distance[neighbour] = max(distance[neighbour], distance[node] + 1)
            pending[neighbour] -= 1
            if pending[neighbour] == 0:
                ready.append(neighbour)
    return None  # a cycle keeps ``end`` from ever being ready
