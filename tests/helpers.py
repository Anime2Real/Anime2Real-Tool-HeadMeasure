"""Synthetic geometry, file writers and report-contract assertions for tests.

Every mesh and landmark set in this module is generated from analytic geometry.
No human scan data is used.
"""

from __future__ import annotations

import json
import math
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Mapping, Sequence

import numpy as np
import trimesh

SIX_MEASUREMENTS = (
    "head_circumference",
    "head_width",
    "head_height",
    "eye_height",
    "ipd",
    "head_depth",
)

REQUIRED_LANDMARKS = (
    "vertex",
    "menton",
    "glabella",
    "opisthocranion",
    "left_pupil",
    "right_pupil",
    "left_tragus",
    "right_tragus",
)

EXPECTED_METHODS = {
    "head_circumference": "plane_section_glabella_opisthocranion",
    "head_width": "euryon_landmarks",
    "head_height": "vertex_menton_distance",
    "eye_height": "pupil_midpoint_menton_distance",
    "ipd": "pupil_distance",
    "head_depth": "glabella_opisthocranion_distance",
}


def make_ellipsoid_mesh(
    a: float,
    b: float,
    c: float,
    n_lat: int = 48,
    n_lon: int = 96,
) -> trimesh.Trimesh:
    """Build a closed, outward-wound UV ellipsoid with semi-axes (a, b, c).

    Latitude rings are offset by half a step so no vertex lies exactly in the
    y=0 plane used by the circumference tests.  This keeps the plane section
    well-defined without relying on degenerate-vertex handling.
    """
    vertices: list[tuple[float, float, float]] = [(0.0, b, 0.0)]
    for i in range(n_lat):
        theta = (i + 0.5) * math.pi / n_lat
        sin_theta, cos_theta = math.sin(theta), math.cos(theta)
        for j in range(n_lon):
            phi = 2.0 * math.pi * j / n_lon
            vertices.append(
                (
                    a * sin_theta * math.cos(phi),
                    b * cos_theta,
                    c * sin_theta * math.sin(phi),
                )
            )
    south = len(vertices)
    vertices.append((0.0, -b, 0.0))

    faces: list[tuple[int, int, int]] = []
    for j in range(n_lon):
        j_next = (j + 1) % n_lon
        faces.append((0, 1 + j_next, 1 + j))

    for i in range(n_lat - 1):
        ring = 1 + i * n_lon
        next_ring = ring + n_lon
        for j in range(n_lon):
            j_next = (j + 1) % n_lon
            faces.append((ring + j, ring + j_next, next_ring + j_next))
            faces.append((ring + j, next_ring + j_next, next_ring + j))

    last_ring = 1 + (n_lat - 1) * n_lon
    for j in range(n_lon):
        j_next = (j + 1) % n_lon
        faces.append((south, last_ring + j, last_ring + j_next))

    return trimesh.Trimesh(
        vertices=np.asarray(vertices, dtype=float),
        faces=np.asarray(faces, dtype=np.int64),
        process=False,
    )


def write_obj(path: Path, mesh: trimesh.Trimesh, scale: float = 1.0) -> Path:
    """Write a minimal ASCII OBJ (v/f only) scaled by ``scale``."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    lines = ["# Synthetic ellipsoid for headmeasure tests"]
    for x, y, z in mesh.vertices:
        lines.append(f"v {x * scale:.10f} {y * scale:.10f} {z * scale:.10f}")
    for i, j, k in mesh.faces:
        lines.append(f"f {i + 1} {j + 1} {k + 1}")
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path


def landmark_payload(
    landmarks: Mapping[str, Sequence[float]],
    unit: str = "mm",
    scale: float = 1.0,
) -> dict[str, Any]:
    """Build a schema-shaped landmarks document, optionally unit-scaled."""
    return {
        "schema_version": "1.0",
        "unit": unit,
        "landmarks": {
            key: [float(component) * scale for component in point]
            for key, point in landmarks.items()
        },
    }


def write_landmarks(
    path: Path,
    payload: Mapping[str, Any],
) -> Path:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    return path


def ellipsoid_landmarks(
    a: float, b: float, c: float
) -> dict[str, tuple[float, float, float]]:
    """Landmarks placed on (or slightly inside) the analytic ellipsoid."""
    pupil_x = 0.49 * a
    pupil_y = 0.105 * b
    pupil_z = 0.84 * c
    tragus_x = 0.86 * a
    tragus_y = -0.105 * b
    tragus_z = 0.45 * c
    return {
        "vertex": (0.0, b, 0.0),
        "menton": (0.0, -b, 0.0),
        "glabella": (0.0, 0.0, c),
        "opisthocranion": (0.0, 0.0, -c),
        "left_pupil": (pupil_x, pupil_y, pupil_z),
        "right_pupil": (-pupil_x, pupil_y, pupil_z),
        "left_tragus": (tragus_x, tragus_y, tragus_z),
        "right_tragus": (-tragus_x, tragus_y, tragus_z),
        "left_euryon": (a, 0.0, 0.0),
        "right_euryon": (-a, 0.0, 0.0),
    }


def sphere_landmarks(radius: float) -> dict[str, tuple[float, float, float]]:
    """Landmarks on a synthetic sphere of the given radius."""
    return {
        "vertex": (0.0, radius, 0.0),
        "menton": (0.0, -radius, 0.0),
        "glabella": (0.0, 0.0, radius),
        "opisthocranion": (0.0, 0.0, -radius),
        "left_pupil": (0.32 * radius, 0.0, 0.88 * radius),
        "right_pupil": (-0.32 * radius, 0.0, 0.88 * radius),
        "left_tragus": (0.70 * radius, -0.10 * radius, 0.70 * radius),
        "right_tragus": (-0.70 * radius, -0.10 * radius, 0.70 * radius),
        "left_euryon": (radius, 0.0, 0.0),
        "right_euryon": (-radius, 0.0, 0.0),
    }


def distance(p: Sequence[float], q: Sequence[float]) -> float:
    return math.dist(tuple(p), tuple(q))


def midpoint(p: Sequence[float], q: Sequence[float]) -> tuple[float, ...]:
    return tuple((pi + qi) / 2.0 for pi, qi in zip(p, q))


def landmark_truth(landmarks: Mapping[str, Sequence[float]]) -> dict[str, float]:
    """Expected distances defined directly by docs/measurement-spec.md §3."""
    return {
        "head_width": distance(landmarks["left_euryon"], landmarks["right_euryon"]),
        "head_height": distance(landmarks["vertex"], landmarks["menton"]),
        "head_depth": distance(landmarks["glabella"], landmarks["opisthocranion"]),
        "ipd": distance(landmarks["left_pupil"], landmarks["right_pupil"]),
        "eye_height": distance(
            midpoint(landmarks["left_pupil"], landmarks["right_pupil"]),
            landmarks["menton"],
        ),
    }


def ramanujan_ellipse_perimeter(a: float, b: float) -> float:
    """Ramanujan's second approximation for an ellipse with semi-axes a, b."""
    h = ((a - b) / (a + b)) ** 2
    return math.pi * (a + b) * (1.0 + 3.0 * h / (10.0 + math.sqrt(4.0 - 3.0 * h)))


def measurement_field(result: Any, key: str, field: str) -> Any:
    """Read a Measurement field from either a dataclass-like or mapping result."""
    measurements = getattr(result, "measurements", None)
    if measurements is None:
        measurements = result["measurements"]
    measurement = measurements[key]
    if isinstance(measurement, Mapping):
        return measurement[field]
    return getattr(measurement, field)


def measurement_value(result: Any, key: str) -> float:
    return float(measurement_field(result, key, "value_mm"))


def _is_number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def assert_report_contract(
    document: Mapping[str, Any],
    source: Mapping[str, str] | None = None,
    expected_methods: Mapping[str, str] | None = None,
) -> None:
    """Validate the report fields fixed by schema/report.schema.json."""
    assert isinstance(document, Mapping)
    required = {
        "schema_version",
        "generated_at",
        "unit",
        "coordinate_system",
        "source",
        "measurements",
        "warnings",
    }
    assert set(document) == required

    assert document["schema_version"] == "1.0"
    assert document["unit"] == "mm"

    assert isinstance(document["generated_at"], str)
    generated_at = datetime.fromisoformat(
        document["generated_at"].replace("Z", "+00:00")
    )
    assert generated_at.tzinfo is not None
    assert generated_at.utcoffset() == timedelta(0)

    assert dict(document["coordinate_system"]) == {
        "x": "subject_left",
        "y": "up",
        "z": "forward",
    }

    source_doc = document["source"]
    assert isinstance(source_doc, Mapping)
    assert set(source_doc) == {"mesh", "landmarks"}
    assert all(isinstance(value, str) for value in source_doc.values())
    if source is not None:
        assert dict(source_doc) == dict(source)

    measurements = document["measurements"]
    assert isinstance(measurements, Mapping)
    assert set(measurements) == set(SIX_MEASUREMENTS)

    for key, measurement in measurements.items():
        assert isinstance(measurement, Mapping)
        assert set(measurement) == {"value_mm", "method", "confidence"}
        value = measurement["value_mm"]
        assert _is_number(value)
        assert value > 0.0
        assert math.isclose(value, round(value, 1), abs_tol=1e-6), (
            f"{key} value_mm={value!r} is not rounded to 0.1 mm"
        )
        assert isinstance(measurement["method"], str)
        assert measurement["method"]
        if expected_methods is not None:
            assert measurement["method"] == expected_methods[key]
        confidence = measurement["confidence"]
        assert _is_number(confidence)
        assert 0.0 <= confidence <= 1.0
        assert math.isclose(confidence, round(confidence, 2), abs_tol=1e-9), (
            f"{key} confidence={confidence!r} is not rounded to 2 decimals"
        )

    warnings = document["warnings"]
    assert isinstance(warnings, list)
    assert all(isinstance(item, str) for item in warnings)
