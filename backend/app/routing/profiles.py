"""Mobility-profile routing policies.

Hard barriers per profile are explicit. Unknown conditions are penalised and
reported, never treated as evidence that infrastructure is safe.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from app.models.enums import MobilityType


@dataclass(frozen=True)
class ProfilePolicy:
    key: MobilityType
    label: str
    walking_speed_mps: float
    hard_stairs: bool
    requires_ramp: bool
    min_width_m: float
    max_slope_pct: float | None
    unknown_condition_penalty: float
    unverified_penalty: float
    poor_condition_penalty: float
    fair_condition_penalty: float
    max_evidence_age_days: int
    issue_penalties: dict[str, float] = field(default_factory=dict)
    hard_block_subcategories: frozenset[str] = frozenset(
        {"blocked_crossing", "road_obstruction"}
    )


PROFILE_POLICIES: dict[str, ProfilePolicy] = {
    MobilityType.GENERAL.value: ProfilePolicy(
        key=MobilityType.GENERAL,
        label="General pedestrian",
        walking_speed_mps=1.35,
        hard_stairs=False,
        requires_ramp=False,
        min_width_m=0.6,
        max_slope_pct=None,
        unknown_condition_penalty=1.08,
        unverified_penalty=1.10,
        poor_condition_penalty=1.35,
        fair_condition_penalty=1.12,
        max_evidence_age_days=730,
        issue_penalties={
            "pothole": 1.10,
            "damaged_road": 1.08,
            "broken_footpath": 1.10,
            "missing_ramp": 1.08,
            "damaged_tactile_paving": 1.12,
            "waterlogging": 1.25,
            "blocked_drain": 1.05,
            "garbage_accumulation": 1.05,
        },
    ),
    MobilityType.WHEELCHAIR.value: ProfilePolicy(
        key=MobilityType.WHEELCHAIR,
        label="Wheelchair user",
        walking_speed_mps=0.9,
        hard_stairs=True,
        requires_ramp=True,
        min_width_m=1.2,
        max_slope_pct=8.0,
        unknown_condition_penalty=1.30,
        unverified_penalty=1.18,
        poor_condition_penalty=2.2,
        fair_condition_penalty=1.35,
        max_evidence_age_days=365,
        issue_penalties={
            "pothole": 1.45,
            "damaged_road": 1.35,
            "broken_footpath": 1.60,
            "missing_ramp": 1.80,
            "damaged_tactile_paving": 1.20,
            "waterlogging": 1.50,
            "blocked_drain": 1.10,
            "garbage_accumulation": 1.20,
        },
        hard_block_subcategories=frozenset(
            {"blocked_crossing", "road_obstruction", "missing_ramp", "broken_footpath", "missing_footpath"}
        ),
    ),
    MobilityType.ELDERLY.value: ProfilePolicy(
        key=MobilityType.ELDERLY,
        label="Elderly pedestrian",
        walking_speed_mps=0.85,
        hard_stairs=False,
        requires_ramp=False,
        min_width_m=0.9,
        max_slope_pct=None,
        unknown_condition_penalty=1.22,
        unverified_penalty=1.14,
        poor_condition_penalty=1.75,
        fair_condition_penalty=1.22,
        max_evidence_age_days=540,
        issue_penalties={
            "pothole": 1.35,
            "damaged_road": 1.25,
            "broken_footpath": 1.45,
            "missing_ramp": 1.30,
            "missing_footpath": 1.30,
            "damaged_tactile_paving": 1.20,
            "waterlogging": 1.40,
            "blocked_drain": 1.10,
            "garbage_accumulation": 1.15,
        },
        hard_block_subcategories=frozenset({"blocked_crossing", "road_obstruction"}),
    ),
    MobilityType.STROLLER.value: ProfilePolicy(
        key=MobilityType.STROLLER,
        label="Parent using stroller",
        walking_speed_mps=1.0,
        hard_stairs=True,
        requires_ramp=True,
        min_width_m=1.1,
        max_slope_pct=10.0,
        unknown_condition_penalty=1.28,
        unverified_penalty=1.16,
        poor_condition_penalty=2.0,
        fair_condition_penalty=1.30,
        max_evidence_age_days=365,
        issue_penalties={
            "pothole": 1.35,
            "damaged_road": 1.30,
            "broken_footpath": 1.50,
            "missing_ramp": 1.65,
            "damaged_tactile_paving": 1.20,
            "waterlogging": 1.45,
            "blocked_drain": 1.10,
            "garbage_accumulation": 1.20,
        },
        hard_block_subcategories=frozenset(
            {"blocked_crossing", "road_obstruction", "missing_ramp", "broken_footpath", "missing_footpath"}
        ),
    ),
}


def policy_for(profile: MobilityType | str) -> ProfilePolicy:
    key = profile.value if isinstance(profile, MobilityType) else str(profile)
    policy = PROFILE_POLICIES.get(key)
    if policy is None:
        raise ValueError(f"Unknown mobility profile: {key}")
    return policy


def apply_preferences(policy: ProfilePolicy, preferences: dict | None) -> ProfilePolicy:
    """Merge supported, validated preference overrides."""
    preferences = preferences or {}
    speed = preferences.get("walking_speed_mps")
    min_width = preferences.get("min_width_m")
    max_age = preferences.get("max_evidence_age_days")
    return ProfilePolicy(
        key=policy.key,
        label=policy.label,
        walking_speed_mps=float(speed) if speed is not None else policy.walking_speed_mps,
        hard_stairs=policy.hard_stairs or bool(preferences.get("avoid_stairs", False)),
        requires_ramp=policy.requires_ramp,
        min_width_m=float(min_width) if min_width is not None else policy.min_width_m,
        max_slope_pct=policy.max_slope_pct,
        unknown_condition_penalty=policy.unknown_condition_penalty,
        unverified_penalty=policy.unverified_penalty,
        poor_condition_penalty=policy.poor_condition_penalty,
        fair_condition_penalty=policy.fair_condition_penalty,
        max_evidence_age_days=int(max_age) if max_age is not None else policy.max_evidence_age_days,
        issue_penalties=policy.issue_penalties,
        hard_block_subcategories=policy.hard_block_subcategories,
    )
