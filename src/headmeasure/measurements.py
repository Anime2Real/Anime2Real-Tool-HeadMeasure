"""The six v0.1 head measurements, confidence scoring, and warnings."""

from __future__ import annotations

import math
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

import numpy as np
import trimesh

from .io import MeasurementError, bbox_diagonal
from .landmarks import (
    OPTIONAL_LANDMARKS,
    REQUIRED_LANDMARKS,
    Landmarks,
    parse_landmarks,
)

MEASUREMENT_NAMES: tuple[str, ...] = (
    "head_circumference",
    "head_width",
    "head_height",
    "eye_height",
    "ipd",
    "head_depth",
)

METHODS: dict[str, str] = {
    "head_circumference": "plane_section_glabella_opisthocranion",
    "head_width": "euryon_landmarks",
    "head_height": "vertex_menton_distance",
    "eye_height": "pupil_midpoint_menton_distance",
    "ipd": "pupil_distance",
    "head_depth": "glabella_opisthocranion_distance",
}
WIDTH_BAND_METHOD = "tragus_band_vertex_span"

WATERTIGHT_CONFIDENCE = 0.9
NON_WATERTIGHT_CONFIDENCE = 0.75
WIDTH_EURYON_CONFIDENCE = 0.95
WIDTH_BAND_CONFIDENCE = 0.85
FAR_LANDMARK_FACTOR = 0.8
OPEN_LOOP_FACTOR = 0.6
MIN_LANDMARK_DISTANCE_MM = 10.0
LANDMARK_DISTANCE_BBOX_FRACTION = 0.02

_PUPIL_NAMES = frozenset({"left_pupil", "right_pupil"})


@dataclass(frozen=True)
class Measurement:
    """One measured value with its fixed method string and confidence."""

    value_mm: float
    method: str
    confidence: float

    def to_dict(self) -> dict[str, float | str]:
        return {
            "value_mm": self.value_mm,
            "method": self.method,
            "confidence": self.confidence,
        }

    def __getitem__(self, key: str) -> float | str:
        if key not in {"value_mm", "method", "confidence"}:
            raise KeyError(key)
        return getattr(self, key)

    def get(self, key: str, default: Any = None) -> Any:
        try:
            return self[key]
        except KeyError:
            return default

    def keys(self) -> tuple[str, ...]:
        return ("value_mm", "method", "confidence")

    def items(self) -> tuple[tuple[str, float | str], ...]:
        return tuple((key, self[key]) for key in self.keys())


@dataclass(frozen=True)
class MeasurementResult:
    """All six measurements plus warnings for one mesh/landmark pair."""

    measurements: dict[str, Measurement]
    warnings: list[str]
    watertight: bool = True
    bbox_diagonal_mm: float = 0.0

    def to_dict(self) -> dict[str, dict[str, float | str]]:
        return {
            name: measurement.to_dict()
            for name, measurement in self.measurements.items()
        }

    def __getitem__(self, name: str) -> Measurement:
        return self.measurements[name]


def _require_mesh(mesh: Any) -> trimesh.Trimesh:
    if not isinstance(mesh, trimesh.Trimesh):
        raise MeasurementError("mesh must be a trimesh.Trimesh")
    if len(mesh.vertices) == 0 or len(mesh.faces) == 0:
        raise MeasurementError("mesh must contain vertices and faces")
    if not bool(np.all(np.isfinite(mesh.vertices))):
        raise MeasurementError("mesh contains non-finite vertex coordinates")
    return mesh


def _coerce_landmarks(landmarks: Any) -> Landmarks:
    if isinstance(landmarks, Landmarks):
        return landmarks
    if isinstance(landmarks, Mapping):
        if "landmarks" in landmarks and isinstance(
            landmarks["landmarks"], Mapping
        ):
            return parse_landmarks(landmarks)
        return Landmarks(landmarks)
    raise MeasurementError(
        "landmarks must be a Landmarks object or a mapping of names to points"
    )


def _landmark_order(landmarks: Landmarks) -> list[str]:
    return [
        name
        for name in (*REQUIRED_LANDMARKS, *OPTIONAL_LANDMARKS)
        if name in landmarks
    ]


def _unit_vector(vector: np.ndarray, label: str) -> np.ndarray:
    vector = np.asarray(vector, dtype=np.float64)
    length = float(np.linalg.norm(vector))
    if not np.isfinite(length) or length == 0.0:
        raise MeasurementError(f"cannot normalize {label}")
    return vector / length


def _surface_distances(
    mesh: trimesh.Trimesh, landmarks: Landmarks
) -> dict[str, float]:
    triangles = np.asarray(mesh.triangles, dtype=np.float64)
    if triangles.shape[0] == 0:
        raise MeasurementError("mesh has no triangles")

    distances: dict[str, float] = {}
    for name in _landmark_order(landmarks):
        if name in _PUPIL_NAMES:
            continue
        point = np.asarray(landmarks[name], dtype=np.float64)
        closest = trimesh.triangles.closest_point(
            triangles,
            np.broadcast_to(point, (len(triangles), 3)),
        )
        distances[name] = float(
            np.linalg.norm(closest - point, axis=1).min()
        )
    return distances


def landmark_surface_distances(
    mesh: Any, landmarks: Any
) -> dict[str, float]:
    """Nearest surface distance for every non-pupil landmark, in mm."""
    checked_mesh = _require_mesh(mesh)
    checked_landmarks = _coerce_landmarks(landmarks)
    return _surface_distances(checked_mesh, checked_landmarks)


def _weld_points(
    points: np.ndarray, tolerance: float
) -> tuple[np.ndarray, np.ndarray]:
    if len(points) == 0:
        return np.empty(0, dtype=np.int64), np.empty((0, 3), dtype=np.float64)

    cell_size = max(float(tolerance), 1e-12)
    ids = np.empty(len(points), dtype=np.int64)
    representatives: list[np.ndarray] = []
    cells: dict[tuple[int, int, int], list[int]] = {}

    for index, point in enumerate(np.asarray(points, dtype=np.float64)):
        base = tuple(int(value) for value in np.floor(point / cell_size))
        match = -1
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                for dz in (-1, 0, 1):
                    key = (base[0] + dx, base[1] + dy, base[2] + dz)
                    for candidate in cells.get(key, ()):
                        delta = point - representatives[candidate]
                        if float(np.linalg.norm(delta)) <= cell_size:
                            match = candidate
                            break
                    if match >= 0:
                        break
                if match >= 0:
                    break
            if match >= 0:
                break

        if match < 0:
            match = len(representatives)
            representatives.append(point.copy())
            cells.setdefault(base, []).append(match)
        ids[index] = match

    return ids, np.asarray(representatives, dtype=np.float64)


def _plane_basis(normal: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    if abs(float(normal[0])) < 0.9:
        reference = np.array([1.0, 0.0, 0.0])
    else:
        reference = np.array([0.0, 0.0, 1.0])
    axis_u = _unit_vector(np.cross(normal, reference), "plane basis")
    axis_v = np.cross(normal, axis_u)
    return axis_u, axis_v


def _largest_loop_perimeter(
    segments: np.ndarray, tolerance: float, normal: np.ndarray
) -> tuple[float, bool]:
    endpoints = np.asarray(segments, dtype=np.float64).reshape(-1, 3)
    ids, representatives = _weld_points(endpoints, tolerance)
    pairs = ids.reshape(-1, 2)

    edges: set[tuple[int, int]] = set()
    for first, second in pairs:
        a = int(first)
        b = int(second)
        if a == b:
            continue
        edges.add((a, b) if a < b else (b, a))
    if not edges:
        return 0.0, False

    adjacency: dict[int, set[int]] = {}
    for a, b in edges:
        adjacency.setdefault(a, set()).add(b)
        adjacency.setdefault(b, set()).add(a)

    total_length = float(
        sum(
            np.linalg.norm(representatives[a] - representatives[b])
            for a, b in edges
        )
    )

    loops: list[np.ndarray] = []
    visited: set[int] = set()
    for start in sorted(adjacency):
        if start in visited:
            continue

        stack = [start]
        component: list[int] = []
        edge_count = 0
        while stack:
            vertex = stack.pop()
            if vertex in visited:
                continue
            visited.add(vertex)
            component.append(vertex)
            for neighbor in adjacency[vertex]:
                edge_count += 1
                if neighbor not in visited:
                    stack.append(neighbor)
        edge_count //= 2

        if len(component) < 3 or edge_count != len(component):
            continue
        if any(len(adjacency[vertex]) != 2 for vertex in component):
            continue

        first = min(component)
        path = [first]
        previous: int | None = None
        current = first
        while len(path) <= len(component):
            options = [
                neighbor
                for neighbor in adjacency[current]
                if neighbor != previous
            ]
            if not options:
                break
            following = min(options)
            path.append(following)
            previous, current = current, following
            if current == first:
                break

        if len(path) == len(component) + 1 and path[-1] == path[0]:
            loops.append(np.asarray(path, dtype=np.int64))

    if not loops:
        return total_length, False

    axis_u, axis_v = _plane_basis(normal)
    best_perimeter = 0.0
    best_area = -1.0
    for path in loops:
        loop_points = representatives[path[:-1]]
        coordinates_u = loop_points @ axis_u
        coordinates_v = loop_points @ axis_v
        area = 0.5 * abs(
            float(np.dot(coordinates_u, np.roll(coordinates_v, -1)))
            - float(np.dot(coordinates_v, np.roll(coordinates_u, -1)))
        )
        if area > best_area:
            best_area = area
            closed_points = representatives[path]
            best_perimeter = float(
                np.linalg.norm(
                    np.diff(closed_points, axis=0), axis=1
                ).sum()
            )
    return best_perimeter, True


def _head_circumference(
    mesh: trimesh.Trimesh,
    landmarks: Landmarks,
    diagonal: float,
) -> tuple[float, bool]:
    glabella = landmarks["glabella"]
    opisthocranion = landmarks["opisthocranion"]
    axis = _unit_vector(
        opisthocranion - glabella,
        "glabella-opisthocranion axis",
    )

    cross = np.cross(axis, np.array([1.0, 0.0, 0.0]))
    cross_length = float(np.linalg.norm(cross))
    if cross_length < 0.1:
        normal = np.array([0.0, 1.0, 0.0])
    else:
        normal = cross / cross_length

    origin = (glabella + opisthocranion) / 2.0
    segments = np.asarray(
        trimesh.intersections.mesh_plane(mesh, normal, origin),
        dtype=np.float64,
    )
    if segments.size == 0:
        return 0.0, False
    if segments.ndim != 3 or segments.shape[1:] != (2, 3):
        raise MeasurementError(
            "unexpected mesh-plane intersection shape: "
            f"{segments.shape}"
        )

    lengths = np.linalg.norm(
        segments[:, 1, :] - segments[:, 0, :], axis=1
    )
    segments = segments[lengths > 0.0]
    if len(segments) == 0:
        return 0.0, False

    tolerance = max(1e-3 * diagonal, 0.01)
    return _largest_loop_perimeter(segments, tolerance, normal)


def _head_width(
    mesh: trimesh.Trimesh, landmarks: Landmarks
) -> tuple[float, str, float]:
    if "left_euryon" in landmarks and "right_euryon" in landmarks:
        width = float(
            np.linalg.norm(
                landmarks["left_euryon"] - landmarks["right_euryon"]
            )
        )
        return width, METHODS["head_width"], WIDTH_EURYON_CONFIDENCE

    vertex = landmarks["vertex"]
    menton = landmarks["menton"]
    head_height = float(vertex[1] - menton[1])
    if head_height <= 0.0:
        raise MeasurementError(
            "head_width requires the vertex to be above the menton on the Y axis"
        )

    y_min = max(
        float(landmarks["left_tragus"][1]),
        float(landmarks["right_tragus"][1]),
    ) + 0.10 * head_height
    y_max = float(vertex[1]) - 0.05 * head_height

    vertices = np.asarray(mesh.vertices, dtype=np.float64)
    band = (vertices[:, 1] >= y_min) & (vertices[:, 1] <= y_max)
    if not bool(np.any(band)):
        raise MeasurementError(
            "head width search band is empty; provide left_euryon and "
            "right_euryon landmarks"
        )

    x_values = vertices[band, 0]
    width = float(np.max(x_values) - np.min(x_values))
    return width, WIDTH_BAND_METHOD, WIDTH_BAND_CONFIDENCE


def _round_half_away(value: float, digits: int) -> float:
    factor = 10.0 ** digits
    scaled = float(value) * factor
    rounded = (
        math.floor(scaled + 0.5)
        if scaled >= 0.0
        else math.ceil(scaled - 0.5)
    )
    return rounded / factor


def _round_mm(value: float) -> float:
    rounded = _round_half_away(value, 1)
    return 0.0 if rounded == 0 else rounded


def _round_confidence(value: float) -> float:
    return _round_half_away(min(1.0, max(0.0, float(value))), 2)


def measure_head(mesh: Any, landmarks: Any) -> MeasurementResult:
    """Measure all six v0.1 dimensions for a mm mesh and mm landmarks."""
    checked_mesh = _require_mesh(mesh)
    checked_landmarks = _coerce_landmarks(landmarks)
    diagonal = bbox_diagonal(checked_mesh)

    watertight = bool(checked_mesh.is_watertight)
    base_confidence = (
        WATERTIGHT_CONFIDENCE
        if watertight
        else NON_WATERTIGHT_CONFIDENCE
    )

    circumference, circumference_closed = _head_circumference(
        checked_mesh, checked_landmarks, diagonal
    )
    width, width_method, width_confidence = _head_width(
        checked_mesh, checked_landmarks
    )

    vertex = checked_landmarks["vertex"]
    menton = checked_landmarks["menton"]
    left_pupil = checked_landmarks["left_pupil"]
    right_pupil = checked_landmarks["right_pupil"]
    pupil_midpoint = (left_pupil + right_pupil) / 2.0

    values = {
        "head_circumference": circumference,
        "head_width": width,
        "head_height": float(np.linalg.norm(vertex - menton)),
        "eye_height": float(np.linalg.norm(pupil_midpoint - menton)),
        "ipd": float(np.linalg.norm(left_pupil - right_pupil)),
        "head_depth": float(
            np.linalg.norm(
                checked_landmarks["glabella"]
                - checked_landmarks["opisthocranion"]
            )
        ),
    }

    confidences = {
        "head_circumference": base_confidence
        * (1.0 if circumference_closed else OPEN_LOOP_FACTOR),
        "head_width": width_confidence,
        "head_height": base_confidence,
        "eye_height": base_confidence,
        "ipd": base_confidence,
        "head_depth": base_confidence,
    }

    methods = dict(METHODS)
    methods["head_width"] = width_method

    warnings: list[str] = []
    threshold = max(
        MIN_LANDMARK_DISTANCE_MM,
        LANDMARK_DISTANCE_BBOX_FRACTION * diagonal,
    )
    distances = _surface_distances(checked_mesh, checked_landmarks)
    far_landmarks = {
        name: distance
        for name, distance in distances.items()
        if distance > threshold
    }

    for name in _landmark_order(checked_landmarks):
        if name in far_landmarks:
            warnings.append(
                f"Landmark {name!r} is {far_landmarks[name]:.1f} mm "
                f"from the mesh surface (threshold {threshold:.1f} mm)."
            )
    if not circumference_closed:
        warnings.append(
            "head_circumference: plane section has no closed loop; "
            "used total segment length and reduced confidence"
        )

    if width_method == METHODS["head_width"]:
        width_dependencies = ("left_euryon", "right_euryon")
    else:
        width_dependencies = (
            "vertex",
            "menton",
            "left_tragus",
            "right_tragus",
        )
    dependencies = {
        "head_circumference": ("glabella", "opisthocranion"),
        "head_width": width_dependencies,
        "head_height": ("vertex", "menton"),
        "eye_height": ("menton",),
        "ipd": (),
        "head_depth": ("glabella", "opisthocranion"),
    }
    for measurement_name, dependency_names in dependencies.items():
        for name in dependency_names:
            if name in far_landmarks:
                confidences[measurement_name] *= FAR_LANDMARK_FACTOR

    measurements: dict[str, Measurement] = {}
    for name in MEASUREMENT_NAMES:
        value = float(values[name])
        if not np.isfinite(value):
            raise MeasurementError(f"{name} produced a non-finite value")
        measurements[name] = Measurement(
            value_mm=_round_mm(value),
            method=methods[name],
            confidence=_round_confidence(confidences[name]),
        )

    return MeasurementResult(
        measurements=measurements,
        warnings=warnings,
        watertight=watertight,
        bbox_diagonal_mm=diagonal,
    )
