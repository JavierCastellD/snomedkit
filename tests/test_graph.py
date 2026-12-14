"""Tests for the graph searches, comparing them with simple (slow) reference versions."""

import random
from collections import deque

import pytest

from snomedkit import Snomed
from snomedkit._graph import longest_distance, shortest_distance, shortest_path


def simple_shortest_path(start, end, neighbours):
    """One-sided breadth-first search, as in the original ``path_between_concepts``."""
    visited = {start}
    to_visit = deque([[start]])
    while to_visit:
        path = to_visit.popleft()
        if path[-1] == end:
            return path
        for node in neighbours(path[-1]):
            if node not in visited:
                visited.add(node)
                to_visit.append([*path, node])
    return None


def all_distances(start, end, parents):
    """Length of every route from ``start`` up to ``end``."""
    if start == end:
        return [0]
    return [d + 1 for parent in parents[start] for d in all_distances(parent, end, parents)]


def random_hierarchy(seed: int) -> tuple[dict[int, list[int]], dict[int, list[int]]]:
    """Parents and children of 25 nodes with up to 3 parents each; a few have none."""
    rng = random.Random(seed)
    parents: dict[int, list[int]] = {0: []}
    for node in range(1, 25):
        count = min(node, rng.choice([0, 1, 1, 1, 2, 2, 3]))
        parents[node] = rng.sample(range(node), count)
    children: dict[int, list[int]] = {node: [] for node in parents}
    for node, its_parents in parents.items():
        for parent in its_parents:
            children[parent].append(node)
    return parents, children


@pytest.mark.parametrize("seed", range(40))
def test_random_hierarchies_match_the_reference(seed: int) -> None:
    parents, children = random_hierarchy(seed)

    def neighbours(node: int) -> list[int]:
        return children[node] + parents[node]

    for a in parents:
        routes = all_distances(a, 0, parents)
        assert shortest_distance(a, 0, parents.__getitem__) == min(routes, default=None)
        assert longest_distance(a, 0, parents.__getitem__) == max(routes, default=None)
        for b in parents:
            # The same path, not just one of the same length.
            assert shortest_path(a, b, neighbours) == simple_shortest_path(a, b, neighbours)


def test_mini_release_paths_match_the_reference(snomed: Snomed) -> None:
    def neighbours(sct_id: int) -> list[int]:
        concept = snomed.concepts[sct_id]
        return [n for n in concept.children + concept.parents if n in snomed.concepts]

    for a in snomed.concepts:
        for b in snomed.concepts:
            assert snomed.path_between_concepts(a, b) == simple_shortest_path(a, b, neighbours)


def test_cycles_do_not_hang() -> None:
    # 1 -> 2 -> 3 -> 1 is a cycle; 3 also leads to 4.
    edges = {1: [2], 2: [3], 3: [1, 4], 4: []}
    assert shortest_distance(1, 4, edges.__getitem__) == 3
    assert longest_distance(1, 4, edges.__getitem__) is None
    assert shortest_distance(4, 1, edges.__getitem__) is None
