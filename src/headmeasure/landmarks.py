"""Landmark JSON parsing, validation, and writing."""

from __future__ import annotations

import json
from collections.abc import Iterator, Mapping
from dataclasses import dataclass
from numbers import Real
from pathlib import Path
from typing import Any

import numpy as np

from .io import (
    UNIT_TO_MM,
    HeadMeasureError,
    LandmarkError,
    normalize_unit,
)

SCHEMA_VERSION = "1.0"

REQUIRED_LANDMARKS: tuple[str, ...] = (
    "vertex",
    "menton",
    "glabella",
    "opisthocranion",
    "left_pupil",
    "right_pupil",
    "left_tragus",
    "right_tragus",
)
OPTIONAL_LANDMARKS: tuple[str, ...] = ("left_euryon", "right_euryon")
KNOWN_LANDMARKS: tuple[str, ...] = REQUIRED_LANDMARKS + OPTIONAL_LANDMARKS

_TOP_LEVEL_KEYS = frozenset({"schema_version", "unit", "landmarks"})


def _normalize_landmark_unit(unit: str) -> str:
    try:
        return normalize_unit(unit)
    except HeadMeasureError as exc:
        raise LandmarkError(str(exc)) from exc


def _coerce_point(value: Any, name: str) -> np.ndarray:
    if isinstance(value, (str, bytes)):
        raise LandmarkError(
            f"landmark {name!r} must be a 3-element numeric array"
        )
    try:
        components = list(value)
    except TypeError as exc:
        raise LandmarkError(
            f"landmark {name!r} must be a 3-element numeric array"
        ) from exc
    if len(components) != 3 or any(
        isinstance(component, bool) or not isinstance(component, Real)
        for component in components
    ):
        raise LandmarkError(
            f"landmark {name!r} must have exactly 3 numeric coordinates"
        )
    point = np.asarray(components, dtype=np.float64)
    if not np.all(np.isfinite(point)):
        raise LandmarkError(f"landmark {name!r} contains non-finite coordinates")
    return point


@dataclass(frozen=True, eq=False)
class Landmarks:
    """Anatomical landmarks stored in millimetres.

    ``points`` maps each landmark name to a length-3 NumPy array in mm.
    ``source_unit`` records the unit declared by the original JSON file; the
    stored coordinates have already been converted to mm.
    """

    points: Mapping[str, Any]
    source_unit: str = "mm"

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, Landmarks):
            return NotImplemented
        if set(self.points) != set(other.points):
            return False
        return all(
            np.array_equal(self.points[name], other.points[name])
            for name in self.points
        )

    def __post_init__(self) -> None:
        if not isinstance(self.points, Mapping):
            raise LandmarkError(
                "landmarks must be a mapping of names to 3D points"
            )

        unknown = sorted(set(self.points) - set(KNOWN_LANDMARKS))
        if unknown:
            raise LandmarkError(
                f"unknown landmark(s): {', '.join(unknown)}"
            )
        missing = [
            name for name in REQUIRED_LANDMARKS if name not in self.points
        ]
        if missing:
            raise LandmarkError(
                f"missing required landmark(s): {', '.join(missing)}"
            )

        validated = {
            name: _coerce_point(self.points[name], name)
            for name in KNOWN_LANDMARKS
            if name in self.points
        }
        object.__setattr__(self, "points", validated)
        object.__setattr__(
            self, "source_unit", _normalize_landmark_unit(self.source_unit)
        )

    @property
    def unit(self) -> str:
        """Unit of the stored coordinates (always millimetres)."""
        return "mm"

    def __getitem__(self, name: str) -> np.ndarray:
        return self.points[name]

    def __contains__(self, name: object) -> bool:
        return name in self.points

    def __iter__(self) -> Iterator[str]:
        return iter(self.points)

    def __len__(self) -> int:
        return len(self.points)

    def get(self, name: str, default: Any = None) -> Any:
        return self.points.get(name, default)

    def keys(self) -> tuple[str, ...]:
        return tuple(self.points)

    def values(self) -> tuple[np.ndarray, ...]:
        return tuple(self.points.values())

    def items(self) -> tuple[tuple[str, np.ndarray], ...]:
        return tuple(self.points.items())

    def to_points_dict(self, unit: str = "mm") -> dict[str, list[float]]:
        """Return raw landmark coordinates converted to the requested unit."""
        target = _normalize_landmark_unit(unit)
        factor = UNIT_TO_MM[target]
        return {
            name: (np.asarray(point, dtype=np.float64) / factor).tolist()
            for name, point in self.points.items()
        }

    def to_dict(self, unit: str = "mm") -> dict[str, Any]:
        """Return a landmarks JSON payload compatible with the v1.0 schema."""
        target = _normalize_landmark_unit(unit)
        return {
            "schema_version": SCHEMA_VERSION,
            "unit": target,
            "landmarks": self.to_points_dict(target),
        }

    @classmethod
    def from_dict(
        cls, data: Mapping[str, Any], unit: str | None = None
    ) -> "Landmarks":
        """Build landmarks from a raw point mapping or a full JSON payload.

        A raw point mapping is interpreted in ``unit`` (millimetres by
        default).  A full payload uses its declared unit unless ``unit`` is
        given, in which case that value overrides the file metadata.
        """
        if not isinstance(data, Mapping):
            raise LandmarkError("landmarks must be a mapping")
        if "landmarks" in data and isinstance(data["landmarks"], Mapping):
            return parse_landmarks(data, unit=unit)
        factor = UNIT_TO_MM[_normalize_landmark_unit(unit or "mm")]
        points = {
            name: _coerce_point(value, name) * factor
            for name, value in data.items()
        }
        return cls(points, source_unit=unit or "mm")


def parse_landmarks(
    data: Mapping[str, Any], unit: str | None = None
) -> Landmarks:
    """Validate a landmarks JSON payload and convert it to millimetres."""
    if not isinstance(data, Mapping):
        raise LandmarkError("landmarks JSON root must be an object")

    unknown_top = sorted(set(data) - _TOP_LEVEL_KEYS)
    if unknown_top:
        raise LandmarkError(
            f"unknown top-level key(s) in landmarks JSON: {', '.join(unknown_top)}"
        )
    missing_top = sorted(_TOP_LEVEL_KEYS - set(data))
    if missing_top:
        raise LandmarkError(
            f"landmarks JSON is missing required key(s): {', '.join(missing_top)}"
        )

    if data["schema_version"] != SCHEMA_VERSION:
        raise LandmarkError(
            f"unsupported landmarks schema_version {data['schema_version']!r}; "
            f"expected {SCHEMA_VERSION!r}"
        )
    declared_unit = _normalize_landmark_unit(data["unit"])
    effective_unit = (
        declared_unit if unit is None else _normalize_landmark_unit(unit)
    )

    raw_points = data["landmarks"]
    if not isinstance(raw_points, Mapping):
        raise LandmarkError("'landmarks' must be an object of named points")

    unknown = sorted(set(raw_points) - set(KNOWN_LANDMARKS))
    if unknown:
        raise LandmarkError(f"unknown landmark(s): {', '.join(unknown)}")
    missing = [
        name for name in REQUIRED_LANDMARKS if name not in raw_points
    ]
    if missing:
        raise LandmarkError(
            f"missing required landmark(s): {', '.join(missing)}"
        )

    factor = UNIT_TO_MM[effective_unit]
    points = {
        name: _coerce_point(raw_points[name], name) * factor
        for name in KNOWN_LANDMARKS
        if name in raw_points
    }
    return Landmarks(points, source_unit=declared_unit)


def load_landmarks(
    path: str | Path, unit: str | None = None
) -> Landmarks:
    """Load landmarks from JSON and convert them to millimetres.

    ``unit`` overrides the unit declared in the file.  Without an override the
    file's ``unit`` field is used.
    """
    landmarks_path = Path(path)
    if not landmarks_path.exists():
        raise LandmarkError(f"landmarks file not found: {landmarks_path}")

    try:
        text = landmarks_path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        raise LandmarkError(
            f"failed to read landmarks file {landmarks_path}: {exc}"
        ) from exc

    try:
        data = json.loads(text)
    except json.JSONDecodeError as exc:
        raise LandmarkError(
            f"invalid JSON in landmarks file {landmarks_path}: {exc}"
        ) from exc

    try:
        return parse_landmarks(data, unit=unit)
    except LandmarkError as exc:
        raise LandmarkError(f"{landmarks_path}: {exc}") from exc


def write_landmarks(
    landmarks: Landmarks | Mapping[str, Any],
    path: str | Path,
    unit: str = "mm",
) -> Path:
    """Write landmarks as v1.0 JSON converted to ``unit``."""
    if not isinstance(landmarks, Landmarks):
        landmarks = Landmarks.from_dict(landmarks)
    payload = landmarks.to_dict(unit=unit)
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(
        json.dumps(payload, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    return target
