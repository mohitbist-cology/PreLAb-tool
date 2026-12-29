from __future__ import annotations

from typing import Any

BUILTIN_ASSAYS: list[dict[str, Any]] = [
    {
        "code": "OFT",
        "name": "Open Field Test (OFT)",
        "description": "Locomotor activity, exploration, and anxiety-like behavior in an open arena.",
        "default_duration_sec": 300,
        "parameters": [
            {"key": "center_zone", "label": "Center Zone", "type": "state", "shortcut": "1", "mutex_group": "zone", "color": "#0f766e"},
            {"key": "peripheral_zone", "label": "Peripheral Zone", "type": "state", "shortcut": "2", "mutex_group": "zone", "color": "#1e3a5f"},
            {"key": "line_crossings", "label": "Line Crossings", "type": "count", "shortcut": "3", "mutex_group": None, "color": "#0284c7"},
            {"key": "rearing", "label": "Rearing", "type": "count", "shortcut": "4", "mutex_group": None, "color": "#d97706"},
            {"key": "grooming", "label": "Grooming", "type": "state", "shortcut": "5", "mutex_group": None, "color": "#7c3aed"},
        ],
    },
    {
        "code": "EPM",
        "name": "Elevated Plus Maze (EPM)",
        "description": "Anxiety-like behavior assay measuring open- vs closed-arm exploration.",
        "default_duration_sec": 300,
        "parameters": [
            {"key": "open_arm", "label": "Open Arm Duration", "type": "state", "shortcut": "1", "mutex_group": "arm", "color": "#0f766e"},
            {"key": "closed_arm", "label": "Closed Arm Duration", "type": "state", "shortcut": "2", "mutex_group": "arm", "color": "#1e3a5f"},
            {"key": "center_zone", "label": "Center Zone", "type": "state", "shortcut": "3", "mutex_group": "arm", "color": "#64748b"},
            {"key": "open_arm_entry", "label": "Open Arm Entry", "type": "count", "shortcut": "4", "mutex_group": None, "color": "#10b981"},
            {"key": "closed_arm_entry", "label": "Closed Arm Entry", "type": "count", "shortcut": "5", "mutex_group": None, "color": "#475569"},
        ],
    },
    {
        "code": "FST",
        "name": "Forced Swim Test (FST)",
        "description": "Behavioral despair and antidepressant screening (mutually exclusive states).",
        "default_duration_sec": 360,
        "parameters": [
            {"key": "immobility", "label": "Immobility", "type": "state", "shortcut": "1", "mutex_group": "swim_state", "color": "#dc2626"},
            {"key": "swimming", "label": "Swimming", "type": "state", "shortcut": "2", "mutex_group": "swim_state", "color": "#0284c7"},
            {"key": "climbing", "label": "Climbing", "type": "state", "shortcut": "3", "mutex_group": "swim_state", "color": "#0f766e"},
        ],
    },
    {
        "code": "TST",
        "name": "Tail Suspension Test (TST)",
        "description": "Immobility versus active struggle duration in mice.",
        "default_duration_sec": 360,
        "parameters": [
            {"key": "immobility", "label": "Immobility", "type": "state", "shortcut": "1", "mutex_group": "tst_state", "color": "#dc2626"},
            {"key": "struggling", "label": "Struggling / Mobility", "type": "state", "shortcut": "2", "mutex_group": "tst_state", "color": "#0f766e"},
        ],
    },
    {
        "code": "LDB",
        "name": "Light–Dark Box Test",
        "description": "Aversion to brightly lit arena compartment versus dark shelter.",
        "default_duration_sec": 300,
        "parameters": [
            {"key": "light_box", "label": "Light Compartment", "type": "state", "shortcut": "1", "mutex_group": "compartment", "color": "#f59e0b"},
            {"key": "dark_box", "label": "Dark Compartment", "type": "state", "shortcut": "2", "mutex_group": "compartment", "color": "#1e293b"},
            {"key": "transitions", "label": "Transitions", "type": "count", "shortcut": "3", "mutex_group": None, "color": "#0f766e"},
        ],
    },
    {
        "code": "YMZ",
        "name": "Y-Maze Test",
        "description": "Spatial working memory via spontaneous alternation.",
        "default_duration_sec": 480,
        "parameters": [
            {"key": "arm_a_entry", "label": "Arm A Entry", "type": "count", "shortcut": "1", "mutex_group": None, "color": "#0f766e"},
            {"key": "arm_b_entry", "label": "Arm B Entry", "type": "count", "shortcut": "2", "mutex_group": None, "color": "#0284c7"},
            {"key": "arm_c_entry", "label": "Arm C Entry", "type": "count", "shortcut": "3", "mutex_group": None, "color": "#7c3aed"},
            {"key": "rearing", "label": "Rearing", "type": "count", "shortcut": "4", "mutex_group": None, "color": "#d97706"},
        ],
    },
    {
        "code": "NOR",
        "name": "Novel Object Recognition Test",
        "description": "Recognition memory comparing familiar vs novel object exploration.",
        "default_duration_sec": 300,
        "parameters": [
            {"key": "familiar_obj", "label": "Familiar Object Exploration", "type": "state", "shortcut": "1", "mutex_group": "object", "color": "#64748b"},
            {"key": "novel_obj", "label": "Novel Object Exploration", "type": "state", "shortcut": "2", "mutex_group": "object", "color": "#0f766e"},
            {"key": "familiar_visits", "label": "Familiar Object Visits", "type": "count", "shortcut": "3", "mutex_group": None, "color": "#475569"},
            {"key": "novel_visits", "label": "Novel Object Visits", "type": "count", "shortcut": "4", "mutex_group": None, "color": "#10b981"},
        ],
    },
    {
        "code": "RTR",
        "name": "Rotarod Test",
        "description": "Motor coordination and balance latency to fall.",
        "default_duration_sec": 300,
        "parameters": [
            {"key": "on_rod", "label": "Time on Rod", "type": "state", "shortcut": "1", "mutex_group": None, "color": "#0f766e"},
            {"key": "fall_event", "label": "Fall Event", "type": "count", "shortcut": "2", "mutex_group": None, "color": "#dc2626"},
            {"key": "passive_rotation", "label": "Passive Rotation", "type": "count", "shortcut": "3", "mutex_group": None, "color": "#d97706"},
        ],
    },
]


def summarize_session_events(events: list[dict[str, Any]], total_duration_sec: float) -> dict[str, Any]:
    """Compute per-parameter duration, percentage of observation, and frequency from non-deleted events."""
    by_key: dict[str, dict[str, Any]] = {}
    for ev in events:
        if ev.get("is_deleted"):
            continue
        key = ev["event_key"]
        if key not in by_key:
            by_key[key] = {
                "event_key": key,
                "event_label": ev["event_label"],
                "event_type": ev["event_type"],
                "frequency": 0,
                "total_duration_sec": 0.0,
                "percent_of_session": 0.0,
                "first_latency_sec": None,
            }
        entry = by_key[key]
        entry["frequency"] += 1
        start = float(ev["start_time_sec"])
        dur = float(ev.get("duration_sec", 0.0))
        entry["total_duration_sec"] += dur
        if entry["first_latency_sec"] is None or start < entry["first_latency_sec"]:
            entry["first_latency_sec"] = start

    for entry in by_key.values():
        entry["total_duration_sec"] = round(entry["total_duration_sec"], 3)
        if total_duration_sec > 0 and entry["event_type"] == "state":
            entry["percent_of_session"] = round((entry["total_duration_sec"] / total_duration_sec) * 100.0, 2)
        if entry["first_latency_sec"] is not None:
            entry["first_latency_sec"] = round(entry["first_latency_sec"], 3)

    return {
        "total_duration_sec": round(total_duration_sec, 3),
        "active_event_count": sum(1 for ev in events if not ev.get("is_deleted")),
        "deleted_event_count": sum(1 for ev in events if ev.get("is_deleted")),
        "metrics": list(by_key.values()),
    }
