"""Minimal cleanup of raw COLMAP or scanner meshes for annotation.

The contract is ``docs/prepare-spec.md``: weld duplicate vertices, drop
degenerate and duplicate faces, split disconnected components, discard tiny
fragments, optionally keep only the largest component, and export an OBJ, PLY,
or STL mesh without changing its coordinate system or scale.  Hole filling,
retopology, smoothing, alignment, and background segmentation are out of scope.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import numpy as np
import trimesh

from .io import HeadMeasureError

PREPARE_SCHEMA_VERSION = "1.0"
PREPARE_OUTPUT_EXTENSIONS: tuple[str, ...] = (".obj", ".ply", ".stl")
PREPARE_REPORT_EXTENSIONS: tuple[str, ...] = (".json", ".md")


class PrepareError(HeadMeasureError):
    """Raised when a mesh cannot be cleaned for landmark annotation."""


@dataclass(frozen=True)
class PrepareConfig:
    """Options for :func:`prepare_mesh`."""

    keep_largest: bool = True
    min_component_faces: int = 100
    remove_degenerate: bool = True
    merge_vertices: bool = True

    def __post_init__(self) -> None:
        if (
            not isinstance(self.min_component_faces, int)
            or isinstance(self.min_component_faces, bool)
            or self.min_component_faces <= 0
        ):
            raise PrepareError("min_component_faces must be a positive integer")
        for name in ("keep_largest", "remove_degenerate", "merge_vertices"):
            if not isinstance(getattr(self, name), bool):
                raise PrepareError(f"{name} must be a boolean")

    def to_dict(self) -> dict[str, Any]:
        """Return the configuration fields used by the report JSON."""
        return {
            "keep_largest": self.keep_largest,
            "min_component_faces": self.min_component_faces,
            "remove_degenerate": self.remove_degenerate,
            "merge_vertices": self.merge_vertices,
        }


@dataclass(frozen=True)
class PrepareReport:
    """Statistics describing one mesh preparation run."""

    input: dict[str, Any]
    output: dict[str, Any]
    components: dict[str, Any]
    config: dict[str, Any]
    warnings: list[str] = field(default_factory=list)
    schema_version: str = PREPARE_SCHEMA_VERSION

    def to_dict(self) -> dict[str, Any]:
        """Return the report payload defined by ``docs/prepare-spec.md``."""
        return {
            "schema_version": self.schema_version,
            "input": dict(self.input),
            "output": dict(self.output),
            "components": {
                key: list(value) if isinstance(value, list) else value
                for key, value in self.components.items()
            },
            "config": dict(self.config),
            "warnings": list(self.warnings),
        }

    def as_dict(self) -> dict[str, Any]:
        """Alias of :meth:`to_dict`."""
        return self.to_dict()


def _mesh_stats(mesh: trimesh.Trimesh) -> dict[str, Any]:
    return {
        "vertices": int(len(mesh.vertices)),
        "faces": int(len(mesh.faces)),
        "watertight": bool(mesh.is_watertight),
    }


def _face_components(faces: np.ndarray) -> list[np.ndarray]:
    """Group face indices into edge-connected components.

    A pure numpy union-find is used instead of ``Trimesh.split`` so that
    component splitting does not require an optional graph engine.
    """
    face_count = len(faces)
    parent = np.arange(face_count, dtype=np.int64)

    def find(index: int) -> int:
        root = index
        while parent[root] != root:
            root = int(parent[root])
        while parent[index] != index:
            next_index = int(parent[index])
            parent[index] = root
            index = next_index
        return root

    edge_face: dict[tuple[int, int], int] = {}
    for face_index in range(face_count):
        a, b, c = (int(value) for value in faces[face_index])
        for first, second in ((a, b), (b, c), (c, a)):
            if first == second:
                continue
            key = (
                (first, second) if first < second else (second, first)
            )
            owner = edge_face.get(key)
            if owner is None:
                edge_face[key] = face_index
                continue
            owner_root = find(owner)
            face_root = find(face_index)
            if owner_root != face_root:
                parent[face_root] = owner_root

    grouped: dict[int, list[int]] = {}
    for face_index in range(face_count):
        root = find(face_index)
        grouped.setdefault(root, []).append(face_index)
    return [
        np.asarray(indices, dtype=np.int64)
        for indices in grouped.values()
    ]


def _split_components(mesh: trimesh.Trimesh) -> list[trimesh.Trimesh]:
    """Return the edge-connected components of *mesh* in face order."""
    groups = _face_components(mesh.faces)
    if not groups:
        return []
    try:
        return list(
            mesh.submesh(groups, only_watertight=False, repair=False)
        )
    except Exception as exc:  # noqa: BLE001 - boundary around trimesh submesh
        raise PrepareError(
            f"failed to split mesh into components: {exc}"
        ) from exc


def _remove_degenerate_faces(mesh: trimesh.Trimesh) -> None:
    try:
        keep = np.asarray(
            mesh.nondegenerate_faces(), dtype=bool
        ) & np.asarray(mesh.unique_faces(), dtype=bool)
    except Exception as exc:  # noqa: BLE001 - boundary around trimesh topology
        raise PrepareError(
            f"failed to inspect degenerate faces: {exc}"
        ) from exc
    if keep.shape != (len(mesh.faces),):
        raise PrepareError("trimesh returned an invalid degenerate face mask")
    mesh.update_faces(keep)


def prepare_mesh(
    mesh: trimesh.Trimesh,
    config: PrepareConfig | None = None,
) -> tuple[trimesh.Trimesh, PrepareReport]:
    """Clean a raw mesh and return the result with its :class:`PrepareReport`.

    The input mesh is never modified.  Vertices keep their original
    coordinates; no scaling, rotation, translation, or hole filling is applied.
    """
    if config is None:
        config = PrepareConfig()
    if not isinstance(config, PrepareConfig):
        raise PrepareError("config must be a PrepareConfig")
    if not isinstance(mesh, trimesh.Trimesh):
        raise PrepareError("mesh must be a trimesh.Trimesh")
    if len(mesh.vertices) == 0 or len(mesh.faces) == 0:
        raise PrepareError(
            f"mesh is empty (vertices={len(mesh.vertices)}, "
            f"faces={len(mesh.faces)})"
        )
    if not bool(np.all(np.isfinite(mesh.vertices))):
        raise PrepareError("mesh contains non-finite vertex coordinates")
    if (
        mesh.faces.min() < 0
        or mesh.faces.max() >= len(mesh.vertices)
    ):
        raise PrepareError("mesh faces reference vertices outside the mesh")

    input_stats = _mesh_stats(mesh)
    working = mesh.copy()

    if config.merge_vertices:
        working.merge_vertices()

    if config.remove_degenerate:
        _remove_degenerate_faces(working)
        if len(working.faces) == 0:
            raise PrepareError(
                "mesh has no faces after removing degenerate and duplicate faces"
            )

    components = _split_components(working)
    if not components:
        raise PrepareError("mesh has no connected components")

    face_counts = [int(len(component.faces)) for component in components]
    eligible_indices = [
        index
        for index, count in enumerate(face_counts)
        if count >= config.min_component_faces
    ]
    if not eligible_indices:
        counts = ", ".join(str(count) for count in face_counts)
        raise PrepareError(
            "no connected component has at least "
            f"{config.min_component_faces} faces (component face counts: "
            f"{counts}); lower min_component_faces or clean the mesh"
        )

    warnings: list[str] = []
    if config.keep_largest:
        largest_faces = max(
            face_counts[index] for index in eligible_indices
        )
        kept_indices = [
            next(
                index
                for index in eligible_indices
                if face_counts[index] == largest_faces
            )
        ]
        removed_large_count = len(eligible_indices) - 1
        if removed_large_count:
            warnings.append(
                f"removed {removed_large_count} component(s) with at "
                f"least {config.min_component_faces} faces because "
                f"keep_largest=True; kept the largest component "
                f"({largest_faces} faces)"
            )
    else:
        kept_indices = list(eligible_indices)
        removed_large_count = 0

    kept = [components[index] for index in kept_indices]
    kept_index_set = set(kept_indices)
    removed_small_counts = [
        count
        for index, count in enumerate(face_counts)
        if count < config.min_component_faces
    ]
    removed_counts = [
        count
        for index, count in enumerate(face_counts)
        if index not in kept_index_set
    ]

    if len(kept) == 1:
        cleaned = kept[0].copy()
    else:
        cleaned = trimesh.util.concatenate(kept)
    cleaned.metadata = dict(mesh.metadata or {})

    report = PrepareReport(
        input=input_stats,
        output=_mesh_stats(cleaned),
        components={
            "total": len(components),
            "kept": len(kept),
            "removed_small": len(removed_small_counts),
            "removed_large": removed_large_count,
            "kept_face_counts": sorted(
                (int(len(component.faces)) for component in kept),
                reverse=True,
            ),
            "removed_face_counts": sorted(removed_counts, reverse=True),
        },
        config=config.to_dict(),
        warnings=warnings,
    )
    return cleaned, report


def _check_output_extension(path: Path) -> None:
    if path.suffix.lower() not in PREPARE_OUTPUT_EXTENSIONS:
        supported = ", ".join(PREPARE_OUTPUT_EXTENSIONS)
        raise PrepareError(
            f"unsupported output mesh format {path.suffix!r}; "
            f"expected one of {supported}"
        )


def _check_report_extension(path: Path) -> None:
    if path.suffix.lower() not in PREPARE_REPORT_EXTENSIONS:
        supported = ", ".join(PREPARE_REPORT_EXTENSIONS)
        raise PrepareError(
            f"unsupported report format {path.suffix!r}; "
            f"expected one of {supported}"
        )


def render_prepare_json(report: PrepareReport) -> str:
    """Render the preparation report as JSON text."""
    return json.dumps(report.to_dict(), indent=2, ensure_ascii=False) + "\n"


def render_prepare_markdown(
    report: PrepareReport,
    *,
    source: str | Path | None = None,
    output: str | Path | None = None,
) -> str:
    """Render a Markdown preparation report."""
    config = report.config
    components = report.components
    input_stats = report.input
    output_stats = report.output

    def yes_no(value: bool) -> str:
        return "是" if value else "否"

    def counts_line(values: list[int]) -> str:
        if not values:
            return "无"
        return ", ".join(str(value) for value in values)

    lines = ["# 网格预处理报告", ""]
    if source is not None:
        lines.append(f"- 输入网格：`{source}`")
    if output is not None:
        lines.append(f"- 输出网格：`{output}`")
    lines.extend(
        [
            f"- 保留最大组件：{'是' if config['keep_largest'] else '否'}",
            f"- 最小组件面数：{config['min_component_faces']}",
            f"- 移除退化/重复面：{'是' if config['remove_degenerate'] else '否'}",
            f"- 焊接重复顶点：{'是' if config['merge_vertices'] else '否'}",
            "",
            "## 输入/输出统计",
            "",
            "| 指标 | 输入 | 输出 |",
            "|---|---:|---:|",
            f"| 顶点数 | {input_stats['vertices']} | {output_stats['vertices']} |",
            f"| 面数 | {input_stats['faces']} | {output_stats['faces']} |",
            "| 封闭（watertight） "
            f"| {yes_no(input_stats['watertight'])} "
            f"| {yes_no(output_stats['watertight'])} |",
            "",
            "## 组件过滤",
            "",
            f"- 组件总数：{components['total']}",
            f"- 保留组件：{components['kept']}",
            f"- 丢弃（低于面数阈值）：{components['removed_small']}",
            f"- 丢弃（非最大组件）：{components['removed_large']}",
            "- 保留组件面数："
            f"{counts_line(components['kept_face_counts'])}",
            "- 丢弃组件面数："
            f"{counts_line(components['removed_face_counts'])}",
            "",
            "## 警告（warnings）",
            "",
        ]
    )
    if report.warnings:
        lines.extend(f"- {warning}" for warning in report.warnings)
    else:
        lines.append("- 无。")

    lines.extend(
        [
            "",
            "## 免责声明（Disclaimer）",
            "",
            "预处理只做最小化清理：焊接重复顶点、移除退化/重复面、"
            "过滤碎片组件，并可只保留最大组件；不做孔洞修复、重拓扑、"
            "平滑、坐标对齐、背景分割或精度验证。输出网格仍需人工检查，"
            "不构成医疗或工业测量结论。",
            "",
        ]
    )
    return "\n".join(lines)


def write_prepare_report(
    report: PrepareReport,
    path: str | Path,
    *,
    source: str | Path | None = None,
    output: str | Path | None = None,
) -> Path:
    """Write a JSON (``.json``) or Markdown (``.md``) preparation report."""
    target = Path(path)
    _check_report_extension(target)
    if target.suffix.lower() == ".json":
        text = render_prepare_json(report)
    else:
        text = render_prepare_markdown(
            report,
            source=source,
            output=output,
        )
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(text, encoding="utf-8")
    return target


def _load_prepare_mesh(path: Path) -> trimesh.Trimesh:
    """Load a mesh without welding vertices or altering its topology.

    ``load_mesh`` always merges vertices, which would make ``merge_vertices``
    impossible to disable for file input.  Coordinates are used exactly as
    stored; no unit conversion is applied.
    """
    if not path.exists():
        raise PrepareError(f"mesh file not found: {path}")
    try:
        loaded = trimesh.load(str(path), force="mesh", process=False)
    except Exception as exc:  # noqa: BLE001 - boundary around trimesh loaders
        raise PrepareError(f"failed to load mesh {path}: {exc}") from exc

    if isinstance(loaded, trimesh.Scene):
        if len(loaded.geometry) == 0:
            raise PrepareError(f"mesh file contains no geometry: {path}")
        try:
            loaded = trimesh.util.concatenate(
                tuple(loaded.geometry.values())
            )
        except Exception as exc:  # noqa: BLE001 - boundary around trimesh scenes
            raise PrepareError(
                f"failed to combine scene geometry in {path}: {exc}"
            ) from exc

    if not isinstance(loaded, trimesh.Trimesh):
        raise PrepareError(f"mesh file did not contain a triangle mesh: {path}")

    mesh = loaded.copy()
    if len(mesh.vertices) == 0 or len(mesh.faces) == 0:
        raise PrepareError(
            f"mesh is empty (vertices={len(mesh.vertices)}, "
            f"faces={len(mesh.faces)}): {path}"
        )
    if not bool(np.all(np.isfinite(mesh.vertices))):
        raise PrepareError(
            f"mesh contains non-finite vertex coordinates: {path}"
        )
    return mesh


def prepare_mesh_file(
    input_path: str | Path,
    output_path: str | Path,
    config: PrepareConfig | None = None,
    report_path: str | Path | None = None,
) -> tuple[trimesh.Trimesh, PrepareReport]:
    """Load, clean, and export a mesh, optionally writing a report.

    The output format is chosen by the suffix of *output_path* (OBJ, PLY, or
    STL).  Input coordinates are used as stored, without unit conversion, and
    the input file is never modified.  *report_path* writes JSON for ``.json``
    and Markdown for ``.md``.
    """
    source = Path(input_path)
    target = Path(output_path)
    _check_output_extension(target)
    report_target = Path(report_path) if report_path is not None else None
    if report_target is not None:
        _check_report_extension(report_target)
    try:
        same_path = target.resolve() == source.resolve()
    except OSError:
        same_path = False
    if same_path:
        raise PrepareError(
            "output path must differ from the input mesh; "
            "the input file is never modified"
        )

    mesh = _load_prepare_mesh(source)

    cleaned, report = prepare_mesh(mesh, config)

    target.parent.mkdir(parents=True, exist_ok=True)
    file_type = target.suffix.lower().lstrip(".")
    try:
        cleaned.export(str(target), file_type=file_type)
    except Exception as exc:  # noqa: BLE001 - boundary around trimesh exporters
        raise PrepareError(
            f"failed to export prepared mesh {target}: {exc}"
        ) from exc
    if not target.is_file():
        raise PrepareError(f"mesh export produced no file: {target}")

    if report_target is not None:
        write_prepare_report(
            report,
            report_target,
            source=source,
            output=target,
        )
    return cleaned, report
