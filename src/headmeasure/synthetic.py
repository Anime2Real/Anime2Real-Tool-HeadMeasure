"""Synthetic ellipsoid head and landmarks for demos and tests."""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np
import trimesh

from .io import MeasurementError
from .landmarks import Landmarks


@dataclass(frozen=True)
class SyntheticHead:
    """A synthetic head mesh, its landmarks, and analytic reference values."""

    mesh: trimesh.Trimesh
    landmarks: Landmarks
    truth: dict[str, float]
    radii_mm: tuple[float, float, float]


def _ramanujan_circumference(semi_major: float, semi_minor: float) -> float:
    a = float(semi_major)
    b = float(semi_minor)
    return math.pi * (
        3.0 * (a + b) - math.sqrt((3.0 * a + b) * (a + 3.0 * b))
    )


def _band_width(
    vertices: np.ndarray,
    vertex_y: float,
    menton_y: float,
    tragus_y: float,
) -> float:
    head_height = vertex_y - menton_y
    y_min = tragus_y + 0.10 * head_height
    y_max = vertex_y - 0.05 * head_height
    y_values = vertices[:, 1]
    band = (y_values >= y_min) & (y_values <= y_max)
    if not bool(np.any(band)):
        return float("nan")
    x_values = vertices[band, 0]
    return float(np.max(x_values) - np.min(x_values))


def make_synthetic_head(
    radii_mm: tuple[float, float, float] = (75.0, 95.0, 95.0),
    *,
    subdivisions: int = 3,
    include_euryon: bool = True,
    ipd_mm: float = 64.0,
) -> SyntheticHead:
    """Build an ellipsoid head with landmarks in millimetres.

    The head is centred at the origin with ``+X`` to the subject's left,
    ``+Y`` up, and ``+Z`` forward, matching ``docs/measurement-spec.md``.
    The circumference reference uses Ramanujan's ellipse approximation on
    the glabella-opisthocranion plane.
    """
    radii = np.asarray(radii_mm, dtype=np.float64)
    if radii.shape != (3,) or not np.all(np.isfinite(radii)):
        raise MeasurementError("radii_mm must contain three finite values")
    if np.any(radii <= 0.0):
        raise MeasurementError("radii_mm values must be positive")
    if isinstance(subdivisions, bool) or not isinstance(subdivisions, int):
        raise MeasurementError("subdivisions must be an integer >= 1")
    if subdivisions < 1:
        raise MeasurementError("subdivisions must be an integer >= 1")
    if not np.isfinite(ipd_mm) or ipd_mm <= 0.0:
        raise MeasurementError("ipd_mm must be positive")
    if ipd_mm >= 2.0 * radii[0]:
        raise MeasurementError(
            "ipd_mm must be smaller than the synthetic head width"
        )

    mesh = trimesh.creation.icosphere(
        subdivisions=subdivisions, radius=1.0
    )
    mesh.apply_scale(radii)

    radius_x, radius_y, radius_z = (float(value) for value in radii)
    half_ipd = 0.5 * float(ipd_mm)
    eye_y = 0.2 * radius_y
    eye_z = 0.84 * radius_z
    tragus_x = 0.93 * radius_x
    tragus_y = -0.10 * radius_y

    points: dict[str, np.ndarray | list[float]] = {
        "vertex": [0.0, radius_y, 0.0],
        "menton": [0.0, -radius_y, 0.0],
        "glabella": [0.0, 0.0, radius_z],
        "opisthocranion": [0.0, 0.0, -radius_z],
        "left_pupil": [half_ipd, eye_y, eye_z],
        "right_pupil": [-half_ipd, eye_y, eye_z],
        "left_tragus": [tragus_x, tragus_y, 0.0],
        "right_tragus": [-tragus_x, tragus_y, 0.0],
    }
    if include_euryon:
        points["left_euryon"] = [radius_x, 0.0, 0.0]
        points["right_euryon"] = [-radius_x, 0.0, 0.0]

    landmarks = Landmarks(points)

    width = (
        2.0 * radius_x
        if include_euryon
        else _band_width(
            np.asarray(mesh.vertices, dtype=np.float64),
            radius_y,
            -radius_y,
            tragus_y,
        )
    )
    truth = {
        "head_circumference": _ramanujan_circumference(
            radius_z, radius_x
        ),
        "head_width": width,
        "head_height": 2.0 * radius_y,
        "eye_height": float(
            np.linalg.norm(
                np.array([0.0, eye_y + radius_y, eye_z])
            )
        ),
        "ipd": float(ipd_mm),
        "head_depth": 2.0 * radius_z,
    }

    return SyntheticHead(
        mesh=mesh,
        landmarks=landmarks,
        truth=truth,
        radii_mm=(radius_x, radius_y, radius_z),
    )
