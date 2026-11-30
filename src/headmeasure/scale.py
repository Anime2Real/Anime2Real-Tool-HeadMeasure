"""Scale a scale-free mesh to a known reference length in millimetres."""

from __future__ import annotations

import math
from pathlib import Path
from typing import Any

import numpy as np
import trimesh

from .io import HeadMeasureError, load_mesh, unit_scale

OUTPUT_MESH_EXTENSIONS: tuple[str, ...] = (".obj", ".ply", ".stl")
SCALE_FACTOR_KEY = "headmeasure_scale_factor"


class ScaleError(HeadMeasureError):
    """Raised when a reference measurement or mesh cannot be scaled."""


def _as_point(value: Any, name: str) -> np.ndarray:
    if isinstance(value, (str, bytes)):
        raise ScaleError(f"{name} must be a 3D point of finite numbers")
    try:
        coordinates = list(value)
    except TypeError as exc:
        raise ScaleError(
            f"{name} must be a 3D point of finite numbers"
        ) from exc
    if len(coordinates) != 3:
        raise ScaleError(f"{name} must have exactly three coordinates")
    if any(isinstance(item, (str, bytes, bool)) for item in coordinates):
        raise ScaleError(f"{name} must contain only numbers")
    try:
        point = np.asarray(coordinates, dtype=np.float64)
    except (TypeError, ValueError) as exc:
        raise ScaleError(
            f"{name} must be a 3D point of finite numbers"
        ) from exc
    if point.shape != (3,):
        raise ScaleError(f"{name} must have exactly three coordinates")
    if not bool(np.all(np.isfinite(point))):
        raise ScaleError(f"{name} must contain only finite numbers")
    return point


def _positive_known_mm(known_mm: Any) -> float:
    if isinstance(known_mm, (bool, str, bytes)):
        raise ScaleError("known_mm must be a positive number")
    try:
        value = float(known_mm)
    except (TypeError, ValueError) as exc:
        raise ScaleError("known_mm must be a positive number") from exc
    if not math.isfinite(value) or value <= 0.0:
        raise ScaleError("known_mm must be a positive finite number")
    return value


def scale_mesh_to_reference(
    mesh: trimesh.Trimesh,
    p1: Any,
    p2: Any,
    known_mm: float,
) -> trimesh.Trimesh:
    """Return a copy of *mesh* scaled so ``||p2 - p1|| == known_mm``.

    The returned mesh records the multiplicative factor in
    ``metadata["headmeasure_scale_factor"]``.  The input mesh is not modified.
    """
    if not isinstance(mesh, trimesh.Trimesh):
        raise ScaleError("mesh must be a trimesh.Trimesh")
    if len(mesh.vertices) == 0:
        raise ScaleError("mesh must contain vertices")

    point1 = _as_point(p1, "p1")
    point2 = _as_point(p2, "p2")
    known = _positive_known_mm(known_mm)

    distance = float(np.linalg.norm(point2 - point1))
    if distance <= 0.0:
        raise ScaleError("p1 and p2 must be distinct points")
    factor = known / distance
    if not math.isfinite(factor) or factor <= 0.0:
        raise ScaleError("could not derive a finite positive scale factor")

    scaled = mesh.copy()
    scaled.apply_scale(factor)
    scaled.metadata = dict(scaled.metadata or {})
    scaled.metadata[SCALE_FACTOR_KEY] = factor
    return scaled


def scale_mesh_file(
    input_path: str | Path,
    output_path: str | Path,
    p1: Any,
    p2: Any,
    known_mm: float,
    unit: str = "mm",
) -> trimesh.Trimesh:
    """Load a mesh, scale it to a reference length, and export it.

    *unit* describes the input mesh and is converted to millimetres by
    :func:`headmeasure.io.load_mesh`; the reference points are converted with
    the same factor.  The output format is chosen by the suffix of
    *output_path* (OBJ, PLY, or STL).
    """
    source = Path(input_path)
    target = Path(output_path)
    if target.suffix.lower() not in OUTPUT_MESH_EXTENSIONS:
        supported = ", ".join(OUTPUT_MESH_EXTENSIONS)
        raise ScaleError(
            f"unsupported output mesh format {target.suffix!r}; "
            f"expected one of {supported}"
        )

    factor_to_mm = unit_scale(unit)
    point1 = _as_point(p1, "p1") * factor_to_mm
    point2 = _as_point(p2, "p2") * factor_to_mm

    mesh = load_mesh(source, unit=unit)
    scaled = scale_mesh_to_reference(mesh, point1, point2, known_mm)

    target.parent.mkdir(parents=True, exist_ok=True)
    file_type = target.suffix.lower().lstrip(".")
    try:
        scaled.export(str(target), file_type=file_type)
    except Exception as exc:  # noqa: BLE001 - boundary around trimesh exporters
        raise ScaleError(f"failed to export scaled mesh {target}: {exc}") from exc
    if not target.is_file():
        raise ScaleError(f"mesh export produced no file: {target}")
    return scaled
