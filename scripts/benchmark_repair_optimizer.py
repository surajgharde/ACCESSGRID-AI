#!/usr/bin/env python
"""Synthetic benchmark: dependency-aware repair planning vs severity-first.

This is a deterministic benchmark of the selection strategies, using a
synthetic benefit model where two cheap repairs are only useful together and a
single expensive high-severity repair has no modelled connectivity benefit.
It does not claim real repair costs or real populations.
"""

from __future__ import annotations

import itertools
import json
from dataclasses import dataclass


@dataclass(frozen=True)
class Candidate:
    id: str
    severity_rank: int
    cost: int
    repairs: frozenset[str]


CANDIDATES = [
    Candidate("repair-crossing-a", severity_rank=3, cost=60, repairs=frozenset({"barrier-a"})),
    Candidate("repair-crossing-b", severity_rank=3, cost=50, repairs=frozenset({"barrier-b"})),
    Candidate("expensive-road-rebuild", severity_rank=4, cost=150, repairs=frozenset({"unrelated"})),
]
BUDGET = 150


def benefit(selected: set[str]) -> int:
    repairs: set[str] = set()
    for candidate in CANDIDATES:
        if candidate.id in selected:
            repairs.update(candidate.repairs)
    # Both dependent barriers must be repaired to restore hospital access.
    restored_connections = 2 if {"barrier-a", "barrier-b"} <= repairs else 0
    return restored_connections


def severity_first() -> list[str]:
    selected: list[str] = []
    remaining = BUDGET
    for candidate in sorted(CANDIDATES, key=lambda item: -item.severity_rank):
        if candidate.cost <= remaining:
            selected.append(candidate.id)
            remaining -= candidate.cost
    return selected


def dependency_aware() -> list[str]:
    best: list[str] = []
    best_benefit = 0
    best_cost = 0
    for size in range(len(CANDIDATES) + 1):
        for combination in itertools.combinations(CANDIDATES, size):
            cost = sum(candidate.cost for candidate in combination)
            if cost > BUDGET:
                continue
            score = benefit({candidate.id for candidate in combination})
            if score > best_benefit or (score == best_benefit and cost < best_cost):
                best = [candidate.id for candidate in combination]
                best_benefit = score
                best_cost = cost
    return best


def summarize(label: str, selected: list[str]) -> dict:
    cost = sum(candidate.cost for candidate in CANDIDATES if candidate.id in selected)
    return {
        "strategy": label,
        "selected": selected,
        "total_cost": cost,
        "remaining_budget": BUDGET - cost,
        "benefit": benefit(set(selected)),
    }


def main() -> None:
    output = {
        "benchmark": "dependency-aware repair optimisation vs severity-first",
        "data": "synthetic, deterministic; no real repair costs or populations",
        "budget": BUDGET,
        "candidates": [
            {"id": c.id, "severity_rank": c.severity_rank, "cost": c.cost, "repairs": sorted(c.repairs)}
            for c in CANDIDATES
        ],
        "results": [
            summarize("severity-first", severity_first()),
            summarize("dependency-aware exact small set", dependency_aware()),
        ],
    }
    print(json.dumps(output, indent=2))
    severity = output["results"][0]
    dependent = output["results"][1]
    assert dependent["benefit"] > severity["benefit"], "Benchmark no longer demonstrates a dependency gain"
    assert dependent["total_cost"] <= BUDGET


if __name__ == "__main__":
    main()
