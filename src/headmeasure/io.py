"""Mesh loading, unit conversion, and bounding-box helpers."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import numpy as np
import trimesh

UNIT_TO_MM: dict[str, float] = {
    "mm": 1.0,
    "cm": 10.0,
    "m": 1000.0,
    "in": 25.4,
}


class HeadMeasureError(ValueError):
    """Base class for headmeasure input and measurement errors."""


class MeshError(HeadMeasureError):
    """Raised when a mesh cannot be loaded or is unsuitable for measuring."""


class LandmarkError(HeadMeasureError):
    """Raised when landmarks are missing or malformed."""


class MeasurementError(HeadMeasureError):
    """Raised when a measurement cannot be computed from the input."""


def normalize_unit(unit: str) -> str:
    """Validate a unit name and return it in canonical lower-case form."""
    if not isinstance(unit, str):
        raise HeadMeasureError(
            f"unit must be a string, got {type(unit).__name__}"
        )
    normalized = unit.strip().lower()
    if normalized not in UNIT_TO_MM:
        supported = ", ".join(UNIT_TO_MM)
        raise HeadMeasureError(
            f"unsupported unit {unit!r}; expected one of {supported}"
        )
    return normalized


def unit_scale(unit: str) -> float:
    """Return the multiplicative factor that converts *unit* to millimetres."""
    return UNIT_TO_MM[normalize_unit(unit)]


def load_mesh(path: str | Path, unit: str = "mm") -> trimesh.Trimesh:
    """Load a triangle mesh and convert its vertices to millimetres.

    OBJ, PLY, and STL are the formats supported by v0.1; any format that
    ``trimesh`` can read as a mesh is accepted as well.  The returned mesh is
    a copy with merged vertices so that ``is_watertight`` reflects the
    topology of the file rather than duplicated per-face vertices.
    """
    scale = unit_scale(unit)
    mesh_path = Path(path)
    if not mesh_path.exists():
        raise MeshError(f"mesh file not found: {mesh_path}")

    try:
        loaded = trimesh.load(str(mesh_path), force="mesh", process=True)
    except Exception as exc:  # noqa: BLE001 - boundary around trimesh loaders
        raise MeshError(f"failed to load mesh {mesh_path}: {exc}") from exc

    if isinstance(loaded, trimesh.Scene):
        if len(loaded.geometry) == 0:
            raise MeshError(f"mesh file contains no geometry: {mesh_path}")
        try:
            loaded = trimesh.util.concatenate(
                tuple(loaded.geometry.values())
            )
        except Exception as exc:  # noqa: BLE001 - boundary around trimesh scenes
            raise MeshError(
                f"failed to combine scene geometry in {mesh_path}: {exc}"
            ) from exc

    if not isinstance(loaded, trimesh.Trimesh):
        raise MeshError(f"mesh file did not contain a triangle mesh: {mesh_path}")

    mesh = loaded.copy()
    if len(mesh.vertices) == 0 or len(mesh.faces) == 0:
        raise MeshError(
            f"mesh is empty (vertices={len(mesh.vertices)}, "
            f"faces={len(mesh.faces)}): {mesh_path}"
        )
    if not bool(np.all(np.isfinite(mesh.vertices))):
        raise MeshError(f"mesh contains non-finite vertex coordinates: {mesh_path}")

    mesh.merge_vertices()
    if scale != 1.0:
        mesh.apply_scale(scale)
    mesh.metadata["headmeasure_unit"] = "mm"
    return mesh


def bbox_diagonal(mesh: trimesh.Trimesh) -> float:
    """Return the length of the mesh bounding-box diagonal in millimetres."""
    if not isinstance(mesh, trimesh.Trimesh):
        raise MeshError("mesh must be a trimesh.Trimesh")
    extents = np.asarray(mesh.extents, dtype=np.float64)
    if extents.shape != (3,) or not np.all(np.isfinite(extents)):
        raise MeshError("mesh has invalid bounds")
    diagonal = float(np.linalg.norm(extents))
    if diagonal <= 0.0:
        raise MeshError("mesh bounding box has zero size")
    return diagonal


def mesh_summary(mesh: trimesh.Trimesh) -> dict[str, Any]:
    """Collect the mesh facts used by the ``inspect`` CLI command."""
    if not isinstance(mesh, trimesh.Trimesh):
        raise MeshError("mesh must be a trimesh.Trimesh")
    if len(mesh.vertices) == 0 or len(mesh.faces) == 0:
        raise MeshError("mesh must contain vertices and faces")

    bounds = np.asarray(mesh.bounds, dtype=np.float64)
    extents = np.asarray(mesh.extents, dtype=np.float64)
    watertight = bool(mesh.is_watertight)
    volume = float(mesh.volume) if mesh.is_volume else None
    return {
        "vertices": int(len(mesh.vertices)),
        "faces": int(len(mesh.faces)),
        "bounds_min_mm": [float(value) for value in bounds[0]],
        "bounds_max_mm": [float(value) for value in bounds[1]],
        "size_mm": [float(value) for value in extents],
        "bbox_diagonal_mm": bbox_diagonal(mesh),
        "watertight": watertight,
        "winding_consistent": bool(mesh.is_winding_consistent),
        "area_mm2": float(mesh.area),
        "volume_mm3": volume,
    }
