"""COLMAP photogrammetry adapter for photo-based head reconstruction.

The workspace layout and command sequence follow ``docs/reconstruction-spec.md``.
COLMAP output is scale-free; use :mod:`headmeasure.scale` with a rigid
reference of known length before measuring.
"""

from __future__ import annotations

import os
import shlex
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path

import trimesh

from .io import HeadMeasureError

IMAGE_EXTENSIONS: tuple[str, ...] = (
    ".jpg",
    ".jpeg",
    ".png",
    ".tif",
    ".tiff",
    ".heic",
    ".heif",
)
MESH_EXTENSIONS: tuple[str, ...] = (".obj", ".ply", ".stl")
QUALITY_IMAGE_SIZES: dict[str, int] = {
    "low": 1000,
    "medium": 2000,
    "high": 3200,
}
MATCHERS: tuple[str, ...] = ("exhaustive", "sequential")
MESHERS: tuple[str, ...] = ("poisson", "delaunay")
DEFAULT_MIN_IMAGES = 24


class ReconstructionError(HeadMeasureError):
    """Raised when a photo set or COLMAP run cannot produce a mesh."""


@dataclass(frozen=True)
class PhotoSetSummary:
    """Facts about the supported images found in a photo directory."""

    directory: Path
    image_count: int
    extensions: tuple[str, ...]
    warnings: list[str]


@dataclass(frozen=True)
class ColmapConfig:
    """COLMAP executable and reconstruction options."""

    colmap_bin: str = "colmap"
    matcher: str = "exhaustive"
    quality: str = "medium"
    camera_model: str = "OPENCV"
    use_gpu: bool = True
    max_image_size: int | None = None
    mesher: str = "poisson"

    def __post_init__(self) -> None:
        if isinstance(self.colmap_bin, os.PathLike):
            object.__setattr__(self, "colmap_bin", os.fspath(self.colmap_bin))
        if not isinstance(self.colmap_bin, str) or not self.colmap_bin.strip():
            raise ReconstructionError("colmap_bin must be a non-empty string")
        if self.matcher not in MATCHERS:
            supported = ", ".join(MATCHERS)
            raise ReconstructionError(
                f"unsupported matcher {self.matcher!r}; expected one of {supported}"
            )
        if self.quality not in QUALITY_IMAGE_SIZES:
            supported = ", ".join(QUALITY_IMAGE_SIZES)
            raise ReconstructionError(
                f"unsupported quality {self.quality!r}; expected one of {supported}"
            )
        if not isinstance(self.camera_model, str) or not self.camera_model.strip():
            raise ReconstructionError("camera_model must be a non-empty string")
        if self.max_image_size is not None:
            if (
                not isinstance(self.max_image_size, int)
                or isinstance(self.max_image_size, bool)
                or self.max_image_size <= 0
            ):
                raise ReconstructionError(
                    "max_image_size must be a positive integer or None"
                )
        if self.mesher not in MESHERS:
            supported = ", ".join(MESHERS)
            raise ReconstructionError(
                f"unsupported mesher {self.mesher!r}; expected one of {supported}"
            )

    @property
    def image_size(self) -> int:
        """Maximum image edge passed to ``image_undistorter``."""
        if self.max_image_size is not None:
            return self.max_image_size
        return QUALITY_IMAGE_SIZES[self.quality]


@dataclass(frozen=True)
class ReconstructionResult:
    """A planned or completed COLMAP reconstruction."""

    mesh_path: Path
    workspace: Path
    image_count: int
    commands: list[list[str]]
    warnings: list[str]


def _collect_images(directory: Path) -> list[Path]:
    """Return supported image files below *directory*, recursively and sorted."""
    if not directory.is_dir():
        return []
    return sorted(
        path
        for path in directory.rglob("*")
        if path.is_file() and path.suffix.lower() in IMAGE_EXTENSIONS
    )


def _too_few_images_warning(
    directory: Path, image_count: int, min_images: int
) -> str:
    return (
        f"only {image_count} supported image(s) found in {directory}; "
        f"at least {min_images} are recommended for a reliable reconstruction"
    )


def inspect_photo_set(
    images_dir: str | Path, min_images: int = DEFAULT_MIN_IMAGES
) -> PhotoSetSummary:
    """Inspect a photo directory and warn when it has too few images.

    Supported extensions are matched case-insensitively and searched
    recursively.  A missing or empty photo set raises
    :class:`ReconstructionError`; a set below *min_images* only produces a
    warning so that the caller can decide whether to continue.
    """
    directory = Path(images_dir)
    if not directory.is_dir():
        raise ReconstructionError(f"photo directory not found: {directory}")

    images = _collect_images(directory)
    if not images:
        supported = ", ".join(IMAGE_EXTENSIONS)
        raise ReconstructionError(
            f"no supported images found in {directory}; expected one of {supported}"
        )

    extensions = tuple(sorted({image.suffix.lower() for image in images}))
    warnings: list[str] = []
    if len(images) < min_images:
        warnings.append(_too_few_images_warning(directory, len(images), min_images))

    return PhotoSetSummary(
        directory=directory,
        image_count=len(images),
        extensions=extensions,
        warnings=warnings,
    )


def build_colmap_commands(
    images_dir: str | Path,
    workspace: str | Path,
    config: ColmapConfig | None = None,
) -> list[list[str]]:
    """Build the ordered COLMAP argv sequence for a photo reconstruction."""
    config = config or ColmapConfig()
    images = Path(images_dir)
    workspace_path = Path(workspace)

    database = workspace_path / "database.db"
    sparse = workspace_path / "sparse"
    dense = workspace_path / "dense"
    fused = dense / "fused.ply"
    meshed = dense / "meshed.ply"

    gpu = "1" if config.use_gpu else "0"
    images_arg = str(images)
    return [
        [
            config.colmap_bin,
            "feature_extractor",
            "--database_path",
            str(database),
            "--image_path",
            images_arg,
            "--ImageReader.camera_model",
            config.camera_model,
            "--ImageReader.single_camera",
            "1",
            "--SiftExtraction.use_gpu",
            gpu,
        ],
        [
            config.colmap_bin,
            f"{config.matcher}_matcher",
            "--database_path",
            str(database),
            "--SiftMatching.use_gpu",
            gpu,
        ],
        [
            config.colmap_bin,
            "mapper",
            "--database_path",
            str(database),
            "--image_path",
            images_arg,
            "--output_path",
            str(sparse),
        ],
        [
            config.colmap_bin,
            "image_undistorter",
            "--image_path",
            images_arg,
            "--input_path",
            str(sparse / "0"),
            "--output_path",
            str(dense),
            "--output_type",
            "COLMAP",
            "--max_image_size",
            str(config.image_size),
        ],
        [
            config.colmap_bin,
            "patch_match_stereo",
            "--workspace_path",
            str(dense),
            "--workspace_format",
            "COLMAP",
            "--PatchMatchStereo.geom_consistency",
            "true",
        ],
        [
            config.colmap_bin,
            "stereo_fusion",
            "--workspace_path",
            str(dense),
            "--workspace_format",
            "COLMAP",
            "--input_type",
            "geometric",
            "--output_path",
            str(fused),
        ],
        [
            config.colmap_bin,
            f"{config.mesher}_mesher",
            "--input_path",
            str(fused),
            "--output_path",
            str(meshed),
        ],
    ]


def _is_executable(binary: str) -> bool:
    """Return whether *binary* is on PATH or an executable file path."""
    if os.sep in binary or (os.altsep is not None and os.altsep in binary):
        candidate = Path(binary)
        return candidate.is_file() and os.access(candidate, os.X_OK)
    return shutil.which(binary) is not None


def _check_mesh_extension(path: Path) -> None:
    if path.suffix.lower() not in MESH_EXTENSIONS:
        supported = ", ".join(MESH_EXTENSIONS)
        raise ReconstructionError(
            f"unsupported output mesh format {path.suffix!r}; "
            f"expected one of {supported}"
        )


def _load_and_export_mesh(meshed: Path, out_mesh: Path) -> None:
    try:
        loaded = trimesh.load(str(meshed), force="mesh", process=True)
    except Exception as exc:  # noqa: BLE001 - boundary around trimesh loaders
        raise ReconstructionError(
            f"failed to load COLMAP mesh {meshed}: {exc}"
        ) from exc

    if isinstance(loaded, trimesh.Scene):
        if len(loaded.geometry) == 0:
            raise ReconstructionError(
                f"COLMAP mesh contains no geometry: {meshed}"
            )
        try:
            loaded = trimesh.util.concatenate(tuple(loaded.geometry.values()))
        except Exception as exc:  # noqa: BLE001 - boundary around trimesh scenes
            raise ReconstructionError(
                f"failed to combine COLMAP scene geometry {meshed}: {exc}"
            ) from exc

    if not isinstance(loaded, trimesh.Trimesh):
        raise ReconstructionError(
            f"COLMAP output is not a triangle mesh: {meshed}"
        )
    if len(loaded.vertices) == 0 or len(loaded.faces) == 0:
        raise ReconstructionError(
            f"COLMAP mesh is empty (vertices={len(loaded.vertices)}, "
            f"faces={len(loaded.faces)}): {meshed}"
        )

    out_mesh.parent.mkdir(parents=True, exist_ok=True)
    file_type = out_mesh.suffix.lower().lstrip(".")
    try:
        loaded.export(str(out_mesh), file_type=file_type)
    except Exception as exc:  # noqa: BLE001 - boundary around trimesh exporters
        raise ReconstructionError(
            f"failed to export mesh {out_mesh}: {exc}"
        ) from exc
    if not out_mesh.is_file():
        raise ReconstructionError(f"mesh export produced no file: {out_mesh}")


def run_colmap(
    images_dir: str | Path,
    workspace: str | Path,
    out_mesh: str | Path,
    config: ColmapConfig | None = None,
    min_images: int = DEFAULT_MIN_IMAGES,
    dry_run: bool = False,
    force: bool = False,
) -> ReconstructionResult:
    """Run the COLMAP photo reconstruction or return the planned commands.

    With ``dry_run=True`` no directories are created, the COLMAP executable is
    not checked, and no command is executed.  Otherwise the executable and
    photo count are validated, every command runs in order, and the mesher
    output is exported to *out_mesh* (OBJ, PLY, or STL).
    """
    config = config or ColmapConfig()
    images = Path(images_dir)
    workspace_path = Path(workspace)
    mesh_path = Path(out_mesh)
    _check_mesh_extension(mesh_path)

    commands = build_colmap_commands(images, workspace_path, config)
    warnings: list[str] = []
    image_count = len(_collect_images(images))
    if image_count < min_images:
        warnings.append(_too_few_images_warning(images, image_count, min_images))

    if dry_run:
        return ReconstructionResult(
            mesh_path=mesh_path,
            workspace=workspace_path,
            image_count=image_count,
            commands=commands,
            warnings=warnings,
        )

    if not _is_executable(config.colmap_bin):
        raise ReconstructionError(
            f"COLMAP executable not found: {config.colmap_bin!r}; "
            "install COLMAP and make sure it is on PATH"
        )

    photo_set = inspect_photo_set(images, min_images=min_images)
    warnings = list(photo_set.warnings)
    if photo_set.image_count < min_images:
        if not force:
            raise ReconstructionError(
                f"photo set has {photo_set.image_count} image(s), "
                f"fewer than the required {min_images}; rerun with force=True "
                "to continue anyway"
            )
        warnings.append(
            f"continuing with {photo_set.image_count} images because force=True"
        )

    (workspace_path / "sparse").mkdir(parents=True, exist_ok=True)
    (workspace_path / "dense").mkdir(parents=True, exist_ok=True)

    for command in commands:
        try:
            completed = subprocess.run(command)
        except OSError as exc:
            raise ReconstructionError(
                f"failed to run COLMAP command {shlex.join(command)}: {exc}"
            ) from exc
        if completed.returncode != 0:
            raise ReconstructionError(
                f"COLMAP command failed with exit code {completed.returncode}: "
                f"{shlex.join(command)}"
            )

    meshed = workspace_path / "dense" / "meshed.ply"
    if not meshed.is_file():
        raise ReconstructionError(
            f"COLMAP did not produce the expected mesh: {meshed}"
        )

    _load_and_export_mesh(meshed, mesh_path)

    return ReconstructionResult(
        mesh_path=mesh_path,
        workspace=workspace_path,
        image_count=photo_set.image_count,
        commands=commands,
        warnings=warnings,
    )
