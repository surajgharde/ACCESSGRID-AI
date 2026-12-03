"""Illustrative Pune neighbourhood anchors, not surveyed locations or official wards.

Names refer to real neighbourhoods; coordinates, boundaries and every incident
are approximate demo fixtures. Never interpret these as municipal reports.
"""
from app.models.enums import IssueCategory, IssueStatus, Severity

PUNE_AREAS = [
    ("DECCAN", "Deccan Gymkhana", 18.5167, 73.8414),
    ("FC-ROAD", "Fergusson College Road", 18.5247, 73.8410),
    ("SHIVAJINAGAR", "Shivajinagar", 18.5314, 73.8446),
    ("KOTHRUD", "Kothrud", 18.5074, 73.8077),
    ("KARVE-NAGAR", "Karve Nagar", 18.5018, 73.8142),
    ("WARJE", "Warje", 18.4866, 73.7977),
    ("AUNDH", "Aundh", 18.5590, 73.8077),
    ("BANER", "Baner", 18.5590, 73.7868),
    ("KOREGAON-PARK", "Koregaon Park", 18.5362, 73.8940),
    ("VIMAN-NAGAR", "Viman Nagar", 18.5679, 73.9143),
    ("HADAPSAR", "Hadapsar", 18.5089, 73.9260),
    ("SWARGATE", "Swargate", 18.5018, 73.8636),
    ("CAMP", "Camp", 18.5150, 73.8800),
    ("KASBA-PETH", "Kasba Peth", 18.5195, 73.8567),
]


def demo_wards() -> list[tuple]:
    wards = []
    for code, name, lat, lon in PUNE_AREAS:
        west, east, south, north = lon - .004, lon + .004, lat - .004, lat + .004
        boundary = f"SRID=4326;POLYGON(({west} {south},{east} {south},{east} {north},{west} {north},{west} {south}))"
        wards.append((f"{name} — DEMO area", f"PUNE-DEMO-{code}", boundary, (lon, lat)))
    return wards


def demo_issues() -> list[dict]:
    scenarios = [
        (IssueCategory.ROAD, "pothole", "Pothole near a pedestrian crossing", "ROADS", Severity.HIGH),
        (IssueCategory.PEDESTRIAN, "broken_footpath", "Damaged footpath surface", "PEDESTRIAN", Severity.MEDIUM),
        (IssueCategory.PEDESTRIAN, "missing_ramp", "Missing kerb ramp", "PEDESTRIAN", Severity.HIGH),
        (IssueCategory.SANITATION, "garbage_accumulation", "Waste obstructing a walking path", "SANITATION", Severity.MEDIUM),
        (IssueCategory.WATER_AND_DRAINAGE, "waterlogging", "Waterlogging near a crossing", "DRAINAGE", Severity.HIGH),
        (IssueCategory.PUBLIC_INFRASTRUCTURE, "broken_streetlight", "Streetlight inspection needed", "PUBLIC_INFRA", Severity.LOW),
        (IssueCategory.PEDESTRIAN, "blocked_crossing", "Obstructed crossing approach", "PEDESTRIAN", Severity.CRITICAL),
    ]
    result = []
    for index, (code, name, lat, lon) in enumerate(PUNE_AREAS):
        for offset in range(2):
            category, subcategory, title, department, severity = scenarios[(index * 2 + offset) % len(scenarios)]
            result.append({
                "reference": f"AGI-PUNE-DEMO-{index * 2 + offset + 1:04d}",
                "title": f"DEMO — {name}: {title}",
                "description": f"Fictional scenario in the {name} area of Pune: {title.lower()}. Approximate demo pin only; no real incident, survey, complaint or official municipal activity is claimed.",
                "category": category, "subcategory": subcategory, "severity": severity,
                "status": IssueStatus.PUBLISHED, "lat": lat + offset * .0012,
                "lon": lon + offset * .0010, "department": department,
                "ward": f"PUNE-DEMO-{code}", "confirmations": 0, "edge": None,
                "address": f"{name}, Pune, Maharashtra — approximate DEMO location",
            })
    return result
