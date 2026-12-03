"""Counterfactual repair simulation and budget-constrained optimisation."""

from __future__ import annotations

import itertools
import logging
import math
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Callable

import networkx as nx
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.errors import ValidationError
from app.models.enums import (
    CostSource,
    IssueStatus,
    MobilityType,
    Severity,
)
from app.models.repair import (
    RepairCandidate,
    RepairPlan,
    RepairPlanItem,
    SimulationResult,
)
from app.models.reporting import Issue
from app.routing.engine import (
    RoutingGraph,
    build_profile_graph,
    haversine_m,
    load_essential_nodes,
    load_routing_graph,
)
from app.routing.profiles import policy_for

logger = logging.getLogger(__name__)

REPAIR_RADIUS_METERS = 1000.0
MAX_ORIGINS = 40
SEVERITY_RANK = {
    Severity.UNKNOWN.value: 0,
    Severity.LOW.value: 1,
    Severity.MEDIUM.value: 2,
    Severity.HIGH.value: 3,
    Severity.CRITICAL.value: 4,
}


@dataclass
class CandidateInfo:
    candidate: RepairCandidate
    issue: Issue

    @property
    def id(self) -> uuid.UUID:
        return self.candidate.id

    @property
    def cost(self) -> float | None:
        return float(self.candidate.estimated_cost) if self.candidate.estimated_cost is not None else None


class RepairSimulator:
    def __init__(
        self,
        loaded: RoutingGraph,
        destinations: list,
        candidate_issues: dict[uuid.UUID, Issue],
        *,
        profiles: list[MobilityType],
        mobility_priorities: dict[str, float] | None = None,
        destination_priorities: dict[str, float] | None = None,
    ) -> None:
        self.loaded = loaded
        self.destinations = destinations
        self.candidate_issues = candidate_issues
        self.profiles = profiles
        self.mobility_priorities = mobility_priorities or {}
        self.destination_priorities = destination_priorities or {}
        self._cache: dict[frozenset[uuid.UUID], dict] = {}
        coords: list[tuple[float, float]] = []
        for issue in candidate_issues.values():
            row = loaded.nodes.get(str(issue.id))
            # use issue coordinate from graph nodes near location via DB-free approximation
            coords.append((0, 0))
        self._coords = self._resolve_candidate_coords()

    def _resolve_candidate_coords(self) -> list[tuple[float, float]]:
        # Candidate issue locations are not stored on the graph; they are
        # resolved lazily by the service and passed through `origin_hint`.
        return []

    def apply(self, candidate_ids: frozenset[uuid.UUID]) -> nx.MultiDiGraph:
        graph = self.loaded.graph.copy()
        for u, v, key, data in graph.edges(keys=True, data=True):
            data["issues"] = list(data.get("issues", []))
        repaired_issue_ids = {
            str(self.candidate_issues[cid].id)
            for cid in candidate_ids
            if cid in self.candidate_issues
        }
        for u, v, key, data in graph.edges(keys=True, data=True):
            if not data["issues"]:
                continue
            remaining = [issue for issue in data["issues"] if issue["id"] not in repaired_issue_ids]
            repaired = [issue for issue in data["issues"] if issue["id"] in repaired_issue_ids]
            if not repaired:
                continue
            data["issues"] = remaining
            subcategories = {issue.get("subcategory") for issue in repaired}
            if "missing_ramp" in subcategories:
                data["has_ramp"] = True
            data["condition"] = "GOOD"
            data["verification_status"] = "VERIFIED"
            data["last_verified_at"] = datetime.now(timezone.utc).isoformat()
            if "blocked_crossing" in subcategories and data.get("crossing_type"):
                data["has_ramp"] = True
        return graph

    def evaluate(self, candidate_ids: set[uuid.UUID] | frozenset[uuid.UUID]) -> dict:
        key = frozenset(candidate_ids)
        if key in self._cache:
            return self._cache[key]
        repaired_graph = self.apply(key)
        after = RoutingGraph(
            city_id=self.loaded.city_id, graph=repaired_graph, nodes=self.loaded.nodes
        )
        # Origins are sampled deterministically around repaired issues. The
        # service sets candidate coords through `origin_points`.
        origins = self.origin_nodes()
        metrics = evaluate_benefit(
            self.loaded,
            after,
            origins,
            self.destinations,
            profiles=self.profiles,
            mobility_priorities=self.mobility_priorities,
            destination_priorities=self.destination_priorities,
        )
        self._cache[key] = metrics
        return metrics

    origin_points: list[tuple[float, float]] = []

    def origin_nodes(self) -> list[str]:
        if not self.origin_points:
            candidates = sorted(
                ((node_id, 0.0) for node_id in self.loaded.nodes),
                key=lambda item: item[0],
            )
            return [node_id for node_id, _ in candidates[:MAX_ORIGINS]]
        selected: set[str] = set()
        for lat, lon in self.origin_points:
            distances = sorted(
                (
                    (node_id, haversine_m(lat, lon, node.lat, node.lon))
                    for node_id, node in self.loaded.nodes.items()
                ),
                key=lambda item: (item[1], item[0]),
            )
            selected.update(
                node_id for node_id, distance in distances[:MAX_ORIGINS]
                if distance <= REPAIR_RADIUS_METERS
            )
        if not selected:
            nearest = sorted(
                (
                    (node_id, haversine_m(self.origin_points[0][0], self.origin_points[0][1], node.lat, node.lon))
                    for node_id, node in self.loaded.nodes.items()
                ),
                key=lambda item: item[1],
            )
            selected.update(node_id for node_id, _ in nearest[:5])
        return sorted(selected)[:MAX_ORIGINS]


def evaluate_benefit(
    before: RoutingGraph,
    after: RoutingGraph,
    origins: list[str],
    destinations: list,
    *,
    profiles: list[MobilityType],
    mobility_priorities: dict[str, float] | None = None,
    destination_priorities: dict[str, float] | None = None,
) -> dict:
    mobility_priorities = mobility_priorities or {}
    destination_priorities = destination_priorities or {}
    profiles_metrics: dict[str, dict] = {}
    weighted_benefit = 0.0
    for mobility in profiles:
        policy = policy_for(mobility)
        profile_weight = float(mobility_priorities.get(mobility.value, 1.0))
        before_graph = build_profile_graph(before, policy)
        after_graph = build_profile_graph(after, policy)
        restored_pairs = 0
        detour_reduction = 0.0
        newly_reachable: list[str] = []
        unreachable_after: list[str] = []
        reachable_before_count = 0
        reachable_after_count = 0
        destination_details: list[dict] = []
        for destination, node_id in destinations:
            if node_id not in before_graph and node_id not in after_graph:
                continue
            dest_weight = float(
                destination_priorities.get(destination.destination_type.value, 1.0)
            )
            before_distances = (
                nx.single_source_dijkstra_path_length(before_graph, node_id, weight="route_weight")
                if node_id in before_graph
                else {}
            )
            after_distances = (
                nx.single_source_dijkstra_path_length(after_graph, node_id, weight="route_weight")
                if node_id in after_graph
                else {}
            )
            dest_restored = 0
            for origin in origins:
                b = before_distances.get(origin)
                a = after_distances.get(origin)
                if b is None and a is not None:
                    dest_restored += 1
                    weighted_benefit += profile_weight * dest_weight
                elif b is not None and a is not None and b - a > 1.0:
                    detour_reduction += b - a
                    weighted_benefit += (
                        profile_weight
                        * dest_weight
                        * min(1.0, (b - a) / 500.0)
                        * 0.25
                    )
            if dest_restored:
                newly_reachable.append(destination.name)
            restored_pairs += dest_restored
            any_before = any(origin in before_distances for origin in origins)
            any_after = any(origin in after_distances for origin in origins)
            reachable_before_count += int(any_before)
            reachable_after_count += int(any_after)
            if not any_after:
                unreachable_after.append(destination.name)
            destination_details.append(
                {
                    "destination_id": str(destination.id),
                    "name": destination.name,
                    "type": destination.destination_type.value,
                    "restored_origin_pairs": dest_restored,
                    "reachable_before": any_before,
                    "reachable_after": any_after,
                }
            )
        components_before = (
            nx.number_connected_components(nx.Graph(before_graph))
            if before_graph.number_of_nodes()
            else 0
        )
        components_after = (
            nx.number_connected_components(nx.Graph(after_graph))
            if after_graph.number_of_nodes()
            else 0
        )
        profiles_metrics[mobility.value] = {
            "label": policy.label,
            "restored_origin_pairs": restored_pairs,
            "newly_reachable_destinations": newly_reachable,
            "still_unreachable_destinations": unreachable_after,
            "reachable_destinations_before": reachable_before_count,
            "reachable_destinations_after": reachable_after_count,
            "accessibility_coverage_before": round(
                reachable_before_count / len(destinations), 3
            )
            if destinations
            else 0.0,
            "accessibility_coverage_after": round(
                reachable_after_count / len(destinations), 3
            )
            if destinations
            else 0.0,
            "detour_reduction_m": round(detour_reduction, 1),
            "graph_components_before": components_before,
            "graph_components_after": components_after,
            "destination_details": destination_details,
        }
    return {
        "benefit_score": round(weighted_benefit, 3),
        "profiles": profiles_metrics,
        "origins_sampled": len(origins),
        "destinations_considered": len(destinations),
        "assumptions": [
            "Repairs are simulated on an isolated copy of the graph; operational data is never modified.",
            "Only issues linked to confirmed pedestrian edges alter the simulated graph.",
            "Origin-destination pairs are deterministic graph samples, not population counts.",
            "Benefits cannot exceed the modelled connectivity; no real-world safety is certified.",
        ],
    }


async def load_candidate_infos(
    db: AsyncSession, candidate_ids: list[uuid.UUID]
) -> list[CandidateInfo]:
    rows = (
        await db.execute(
            select(RepairCandidate, Issue)
            .join(Issue, Issue.id == RepairCandidate.issue_id)
            .where(RepairCandidate.id.in_(candidate_ids))
        )
    ).all()
    if len(rows) != len(set(candidate_ids)):
        raise ValidationError("One or more repair candidates were not found", code="CANDIDATE_NOT_FOUND")
    return [CandidateInfo(candidate=candidate, issue=issue) for candidate, issue in rows]


def build_simulator(
    loaded: RoutingGraph,
    destinations: list,
    candidate_infos: list[CandidateInfo],
    *,
    profiles: list[MobilityType],
    mobility_priorities: dict[str, float] | None = None,
    destination_priorities: dict[str, float] | None = None,
) -> RepairSimulator:
    issue_map = {info.id: info.issue for info in candidate_infos}
    simulator = RepairSimulator(
        loaded,
        destinations,
        issue_map,
        profiles=profiles,
        mobility_priorities=mobility_priorities,
        destination_priorities=destination_priorities,
    )
    # Resolve hint coordinates from the database link is done by caller via
    # `set_origin_points`; fall back to all graph nodes when absent.
    return simulator


def set_origin_points(
    simulator: RepairSimulator, issue_coords: list[tuple[float, float]]
) -> None:
    simulator.origin_points = issue_coords


async def run_simulation(
    db: AsyncSession,
    *,
    city_id: uuid.UUID,
    name: str,
    candidate_infos: list[CandidateInfo],
    profiles: list[MobilityType],
    mobility_priorities: dict[str, float] | None = None,
    destination_priorities: dict[str, float] | None = None,
    created_by: uuid.UUID,
    is_demo: bool = False,
) -> tuple[SimulationResult, dict]:
    loaded = await load_routing_graph(db, city_id)
    destinations = await load_essential_nodes(db, city_id)
    destinations = [(d, node) for d, node in destinations if node in loaded.graph]
    if not loaded.nodes:
        raise ValidationError("No pedestrian graph data available for simulation", code="NO_GRAPH_DATA")
    simulator = build_simulator(
        loaded,
        destinations,
        candidate_infos,
        profiles=profiles,
        mobility_priorities=mobility_priorities,
        destination_priorities=destination_priorities,
    )
    coords: list[tuple[float, float]] = []
    from app.services.geo import lat_expr, lon_expr

    for info in candidate_infos:
        row = (
            await db.execute(
                select(lat_expr(Issue.location), lon_expr(Issue.location)).where(Issue.id == info.issue.id)
            )
        ).first()
        if row and row[0] is not None:
            coords.append((float(row[0]), float(row[1])))
    set_origin_points(simulator, coords)

    started = datetime.now(timezone.utc)
    individual = {}
    for info in candidate_infos:
        individual[str(info.id)] = simulator.evaluate({info.id})
    combined = simulator.evaluate({info.id for info in candidate_infos})
    individual_sum = sum(item["benefit_score"] for item in individual.values())
    combined_score = combined["benefit_score"]
    dependencies: list[dict] = []
    if combined_score > individual_sum + 0.001:
        dependencies.append(
            {
                "type": "synergy",
                "message": "Combined repairs restore connectivity that neither repair achieves alone.",
                "individual_benefit_sum": round(individual_sum, 3),
                "combined_benefit": combined_score,
            }
        )
    elif combined_score + 0.001 < individual_sum:
        dependencies.append(
            {
                "type": "overlap",
                "message": "Repairs overlap; benefits are evaluated once as a union, preventing double-counting.",
                "individual_benefit_sum": round(individual_sum, 3),
                "combined_benefit": combined_score,
            }
        )
    metrics = {
        **combined,
        "individual_candidates": individual,
        "individual_benefit_sum": round(individual_sum, 3),
        "dependencies": dependencies,
        "simulation_notice": "SIMULATED: operational graph and issue records were not modified.",
    }
    finished = datetime.now(timezone.utc)
    result = SimulationResult(
        city_id=city_id,
        name=name,
        candidate_ids=[str(info.id) for info in candidate_infos],
        status="COMPLETED",
        profiles=[profile.value for profile in profiles],
        input={
            "candidate_ids": [str(info.id) for info in candidate_infos],
            "profiles": [profile.value for profile in profiles],
            "mobility_priorities": mobility_priorities or {},
            "destination_priorities": destination_priorities or {},
        },
        metrics=metrics,
        solver_status="DETERMINISTIC_GRAPH_SIMULATION",
        duration_ms=int((finished - started).total_seconds() * 1000),
        created_by=created_by,
        is_demo=is_demo,
    )
    db.add(result)
    await db.commit()
    await db.refresh(result)
    return result, metrics


@dataclass
class BudgetPlanResult:
    selected: list[CandidateInfo]
    metrics: dict
    total_cost: float
    remaining_budget: float
    solver_status: str
    optimality: str
    baselines: dict
    assumptions: dict
    excluded: list[dict] = field(default_factory=list)


def _strategy_metrics(
    simulator: RepairSimulator, selected: list[CandidateInfo]
) -> dict:
    return simulator.evaluate({info.id for info in selected})


async def optimise_repairs(
    db: AsyncSession,
    *,
    city_id: uuid.UUID,
    candidate_infos: list[CandidateInfo],
    budget: float,
    profiles: list[MobilityType],
    mobility_priorities: dict[str, float] | None = None,
    destination_priorities: dict[str, float] | None = None,
) -> BudgetPlanResult:
    settings = get_settings()
    costed: list[CandidateInfo] = []
    excluded: list[dict] = []
    for info in candidate_infos:
        if info.cost is None:
            excluded.append(
                {
                    "candidate_id": str(info.id),
                    "reason": "No user-provided estimated cost; excluded from budget optimisation.",
                }
            )
        else:
            costed.append(info)
    if not costed:
        raise ValidationError(
            "No repair candidates have user-provided estimated costs",
            code="NO_COSTED_CANDIDATES",
        )
    loaded = await load_routing_graph(db, city_id)
    destinations = await load_essential_nodes(db, city_id)
    destinations = [(d, node) for d, node in destinations if node in loaded.graph]
    if not loaded.nodes:
        raise ValidationError("No pedestrian graph data available for optimisation", code="NO_GRAPH_DATA")
    profiles = profiles or [MobilityType.GENERAL, MobilityType.WHEELCHAIR]
    simulator = build_simulator(
        loaded,
        destinations,
        candidate_infos,
        profiles=profiles,
        mobility_priorities=mobility_priorities,
        destination_priorities=destination_priorities,
    )
    from app.services.geo import lat_expr, lon_expr

    coords: list[tuple[float, float]] = []
    for info in candidate_infos:
        row = (
            await db.execute(
                select(lat_expr(Issue.location), lon_expr(Issue.location)).where(Issue.id == info.issue.id)
            )
        ).first()
        if row and row[0] is not None:
            coords.append((float(row[0]), float(row[1])))
    set_origin_points(simulator, coords)

    by_id = {info.id: info for info in costed}

    def subset_metrics(selected: list[CandidateInfo]) -> dict:
        return simulator.evaluate({info.id for info in selected})

    # Baseline 1: severity-first.
    severity_sorted = sorted(
        costed,
        key=lambda info: (
            -SEVERITY_RANK.get(info.issue.severity.value, 0),
            info.issue.first_reported_at,
            str(info.id),
        ),
    )
    severity_selected: list[CandidateInfo] = []
    remaining = budget
    for info in severity_sorted:
        if (info.cost or 0.0) <= remaining + 1e-9:
            severity_selected.append(info)
            remaining -= info.cost or 0.0
    severity_metrics = subset_metrics(severity_selected)

    # Baseline 2: simple cost-benefit using individual benefits.
    individual = {info.id: simulator.evaluate({info.id}) for info in costed}
    ratio_sorted = sorted(
        costed,
        key=lambda info: (
            -(
                individual[info.id]["benefit_score"] / max(1e-9, info.cost or 0.0)
                if (info.cost or 0.0) > 0
                else float("inf")
            ),
            str(info.id),
        ),
    )
    ratio_selected: list[CandidateInfo] = []
    remaining = budget
    for info in ratio_sorted:
        if (info.cost or 0.0) <= remaining + 1e-9:
            ratio_selected.append(info)
            remaining -= info.cost or 0.0
    ratio_metrics = subset_metrics(ratio_selected)

    # Dependency-aware selection.
    limit = settings.repair_plan_exact_candidate_limit
    optimality: str
    if len(costed) <= limit:
        best_selected: list[CandidateInfo] = []
        best_metrics = subset_metrics([])
        best_cost = 0.0
        n = len(costed)
        for r in range(n + 1):
            for combo in itertools.combinations(range(n), r):
                selected = [costed[idx] for idx in combo]
                cost = sum(info.cost or 0.0 for info in selected)
                if cost > budget + 1e-9:
                    continue
                metrics = subset_metrics(selected)
                if (
                    metrics["benefit_score"] > best_metrics["benefit_score"] + 1e-9
                    or (
                        math.isclose(metrics["benefit_score"], best_metrics["benefit_score"])
                        and cost < best_cost
                    )
                ):
                    best_selected = selected
                    best_metrics = metrics
                    best_cost = cost
        solver_status = "OPTIMAL_EXACT_SMALL_SET"
        optimality = f"OPTIMAL: exhaustive subset evaluation over {len(costed)} costed candidates."
    else:
        selected: list[CandidateInfo] = []
        current_metrics = subset_metrics([])
        remaining = budget
        available = list(costed)
        while True:
            best_choice = None
            best_gain = 0.0
            best_metrics = None
            current_benefit = current_metrics["benefit_score"]
            for candidate in available:
                cost = candidate.cost or 0.0
                if cost > remaining + 1e-9:
                    continue
                candidate_metrics = subset_metrics(selected + [candidate])
                gain = candidate_metrics["benefit_score"] - current_benefit
                if gain > best_gain + 1e-9:
                    best_gain = gain
                    best_choice = candidate
                    best_metrics = candidate_metrics
            if best_choice is None or best_metrics is None:
                break
            selected.append(best_choice)
            available.remove(best_choice)
            remaining -= best_choice.cost or 0.0
            current_metrics = best_metrics
        best_selected = selected
        best_metrics = current_metrics
        best_cost = sum(info.cost or 0.0 for info in selected)
        solver_status = "APPROXIMATE_GREEDY_MARGINAL"
        optimality = (
            "APPROXIMATE: greedy marginal-benefit selection for a larger candidate set; "
            "not proven globally optimal."
        )
    total_cost = round(best_cost, 2)
    baselines = {
        "severity_first": {
            "selected_candidate_ids": [str(info.id) for info in severity_selected],
            "total_estimated_cost": round(sum(i.cost or 0.0 for i in severity_selected), 2),
            "metrics": severity_metrics,
        },
        "simple_cost_benefit": {
            "selected_candidate_ids": [str(info.id) for info in ratio_selected],
            "total_estimated_cost": round(sum(i.cost or 0.0 for i in ratio_selected), 2),
            "metrics": ratio_metrics,
        },
    }
    assumptions = {
        "objective": "Maximise profile-weighted restored origin-destination connections within budget.",
        "benefit_metric": "Simulated union of repairs; overlapping benefits are counted once.",
        "cost_source": "All costs are user-provided estimates; none are fabricated.",
        "mobility_priorities": mobility_priorities or {p.value: 1.0 for p in profiles},
        "destination_type_priorities": destination_priorities or {},
        "simulation": "Isolated graph copy; operational graph is unchanged.",
        "service_level_targets": "Internal configurable targets are not legal deadlines.",
    }
    return BudgetPlanResult(
        selected=best_selected,
        metrics=best_metrics,
        total_cost=total_cost,
        remaining_budget=round(budget - total_cost, 2),
        solver_status=solver_status,
        optimality=optimality,
        baselines=baselines,
        assumptions=assumptions,
        excluded=excluded,
    )


async def persist_plan(
    db: AsyncSession,
    *,
    city_id: uuid.UUID,
    name: str,
    budget: float,
    result: BudgetPlanResult,
    created_by: uuid.UUID,
    profiles: list[MobilityType],
    is_demo: bool = False,
) -> RepairPlan:
    plan = RepairPlan(
        city_id=city_id,
        name=name,
        budget=budget,
        status="DRAFT",
        objective=result.assumptions["objective"],
        total_estimated_cost=result.total_cost,
        remaining_budget=result.remaining_budget,
        solver_status=result.solver_status,
        metrics={
            "selected_metrics": result.metrics,
            "baselines": result.baselines,
            "excluded": result.excluded,
            "profiles": [p.value for p in profiles],
            "optimality": result.optimality,
        },
        assumptions=result.assumptions,
        created_by=created_by,
        is_demo=is_demo,
    )
    db.add(plan)
    await db.flush()
    for info in result.selected:
        db.add(
            RepairPlanItem(
                plan_id=plan.id,
                candidate_id=info.id,
                included=True,
                cost=info.cost or 0.0,
                rationale=(
                    f"Selected by {result.solver_status}; "
                    f"simulated marginal connectivity gain within budget."
                ),
                marginal_benefit={
                    "issue_id": str(info.issue.id),
                    "issue_reference": info.issue.public_reference,
                },
            )
        )
    await db.commit()
    await db.refresh(plan)
    return plan
