"""Head measurement toolkit for kigurumi head-shell ordering."""

from __future__ import annotations

from .capture import (
    CaptureBundle,
    CaptureError,
    CaptureInspection,
    CaptureManifest,
    inspect_capture,
    load_capture_manifest,
    unpack_capture,
)
from .io import (
    HeadMeasureError,
    LandmarkError,
    MeasurementError,
    MeshError,
    bbox_diagonal,
    load_mesh,
    mesh_summary,
    normalize_unit,
    unit_scale,
)
from .landmarks import (
    KNOWN_LANDMARKS,
    OPTIONAL_LANDMARKS,
    REQUIRED_LANDMARKS,
    Landmarks,
    load_landmarks,
    parse_landmarks,
    write_landmarks,
)
from .measurements import (
    MEASUREMENT_NAMES,
    Measurement,
    MeasurementResult,
    landmark_surface_distances,
    measure_head,
)
from .prepare import (
    PrepareConfig,
    PrepareError,
    PrepareReport,
    prepare_mesh,
    prepare_mesh_file,
)
from .reconstruct import (
    DEFAULT_MIN_IMAGES,
    IMAGE_EXTENSIONS,
    MESH_EXTENSIONS,
    ColmapConfig,
    PhotoSetSummary,
    ReconstructionError,
    ReconstructionResult,
    build_colmap_commands,
    inspect_photo_set,
    run_colmap,
)
from .report import (
    render_json,
    render_markdown,
    report_dict,
    write_json,
    write_markdown,
)
from .scale import (
    SCALE_FACTOR_KEY,
    ScaleError,
    scale_mesh_file,
    scale_mesh_to_reference,
)
from .synthetic import SyntheticHead, make_synthetic_head

__version__ = "0.1.0"

__all__ = [
    "__version__",
    "HeadMeasureError",
    "CaptureError",
    "LandmarkError",
    "MeasurementError",
    "MeshError",
    "PrepareError",
    "ReconstructionError",
    "ScaleError",
    "CaptureManifest",
    "CaptureInspection",
    "CaptureBundle",
    "Landmarks",
    "Measurement",
    "MeasurementResult",
    "ColmapConfig",
    "PhotoSetSummary",
    "PrepareConfig",
    "PrepareReport",
    "ReconstructionResult",
    "SyntheticHead",
    "DEFAULT_MIN_IMAGES",
    "IMAGE_EXTENSIONS",
    "MEASUREMENT_NAMES",
    "MESH_EXTENSIONS",
    "SCALE_FACTOR_KEY",
    "KNOWN_LANDMARKS",
    "OPTIONAL_LANDMARKS",
    "REQUIRED_LANDMARKS",
    "bbox_diagonal",
    "build_colmap_commands",
    "inspect_photo_set",
    "inspect_capture",
    "load_mesh",
    "load_capture_manifest",
    "load_landmarks",
    "parse_landmarks",
    "write_landmarks",
    "measure_head",
    "landmark_surface_distances",
    "mesh_summary",
    "make_synthetic_head",
    "normalize_unit",
    "prepare_mesh",
    "prepare_mesh_file",
    "run_colmap",
    "scale_mesh_file",
    "scale_mesh_to_reference",
    "unpack_capture",
    "unit_scale",
    "report_dict",
    "render_json",
    "render_markdown",
    "write_json",
    "write_markdown",
]
