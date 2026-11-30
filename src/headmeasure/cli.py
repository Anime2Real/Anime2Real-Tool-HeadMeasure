"""Command-line interface for headmeasure."""

from __future__ import annotations

import argparse
import json
import shlex
import sys
from pathlib import Path
from typing import Any

from . import __version__
from .capture import (
    CaptureInspection,
    CaptureManifest,
    inspect_capture,
    unpack_capture,
)
from .io import (
    HeadMeasureError,
    load_mesh,
    mesh_summary,
)
from .landmarks import load_landmarks, write_landmarks
from .measurements import (
    LANDMARK_DISTANCE_BBOX_FRACTION,
    MIN_LANDMARK_DISTANCE_MM,
    landmark_surface_distances,
    measure_head,
)
from .prepare import PrepareConfig, prepare_mesh_file
from .reconstruct import ColmapConfig, run_colmap
from .report import (
    render_markdown,
    write_json,
    write_markdown,
)
from .scale import SCALE_FACTOR_KEY, scale_mesh_file
from .synthetic import make_synthetic_head

_UNIT_CHOICES = ("mm", "cm", "m", "in")


def _add_unit_argument(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "--unit",
        choices=_UNIT_CHOICES,
        default=None,
        help=(
            "unit for the mesh and an override for landmarks "
            "(default: mesh mm, landmarks use the JSON unit)"
        ),
    )


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="headmeasure",
        description=(
            "Measure head-shell dimensions from a mesh and landmark JSON."
        ),
    )
    parser.add_argument(
        "--version",
        action="version",
        version=f"%(prog)s {__version__}",
    )
    subparsers = parser.add_subparsers(dest="command", metavar="COMMAND")

    measure_parser = subparsers.add_parser(
        "measure",
        help="measure a mesh with landmark JSON",
    )
    measure_parser.add_argument("mesh", type=Path, help="mesh file (OBJ/PLY/STL)")
    measure_parser.add_argument(
        "--landmarks",
        required=True,
        type=Path,
        help="landmarks JSON file",
    )
    _add_unit_argument(measure_parser)
    measure_parser.add_argument(
        "--json",
        type=Path,
        default=None,
        help="write the JSON report to this path",
    )
    measure_parser.add_argument(
        "--md",
        type=Path,
        default=None,
        help="write the Markdown report to this path",
    )
    measure_parser.add_argument(
        "--quiet",
        action="store_true",
        help="only write files; do not print the report",
    )
    measure_parser.set_defaults(func=_run_measure)

    demo_parser = subparsers.add_parser(
        "demo",
        help="generate a synthetic head, landmarks, and reports",
    )
    demo_parser.add_argument(
        "--out-dir",
        type=Path,
        default=Path("examples"),
        help="output directory (default: examples)",
    )
    demo_parser.add_argument(
        "--subdivisions",
        type=int,
        default=3,
        help="icosphere subdivision level (default: 3)",
    )
    demo_parser.add_argument(
        "--no-euryon",
        action="store_true",
        help="omit euryon landmarks to use the tragus-band width method",
    )
    demo_parser.set_defaults(func=_run_demo)

    inspect_parser = subparsers.add_parser(
        "inspect",
        help="print mesh information and optional landmark distances",
    )
    inspect_parser.add_argument("mesh", type=Path, help="mesh file (OBJ/PLY/STL)")
    _add_unit_argument(inspect_parser)
    inspect_parser.add_argument(
        "--landmarks",
        type=Path,
        default=None,
        help="optional landmarks JSON file",
    )
    inspect_parser.add_argument(
        "--json",
        type=Path,
        default=None,
        help="write mesh information as JSON",
    )
    inspect_parser.set_defaults(func=_run_inspect)

    reconstruct_parser = subparsers.add_parser(
        "reconstruct",
        help="reconstruct a head mesh from photos with COLMAP",
    )
    reconstruct_parser.add_argument(
        "images_dir",
        type=Path,
        help="directory of photos (searched recursively)",
    )
    reconstruct_parser.add_argument(
        "--workspace",
        required=True,
        type=Path,
        help="COLMAP workspace directory",
    )
    reconstruct_parser.add_argument(
        "--out",
        required=True,
        type=Path,
        dest="out_mesh",
        help="output mesh (OBJ/PLY/STL)",
    )
    reconstruct_parser.add_argument(
        "--engine",
        choices=("colmap",),
        default="colmap",
        help="reconstruction engine (default: colmap)",
    )
    reconstruct_parser.add_argument(
        "--colmap-bin",
        default=None,
        help="COLMAP executable path (default: colmap on PATH)",
    )
    reconstruct_parser.add_argument(
        "--matcher",
        choices=("exhaustive", "sequential"),
        default=None,
        help="COLMAP matcher (default: exhaustive)",
    )
    reconstruct_parser.add_argument(
        "--quality",
        choices=("low", "medium", "high"),
        default=None,
        help="undistortion image size preset (default: medium)",
    )
    reconstruct_parser.add_argument(
        "--camera-model",
        default=None,
        help="COLMAP camera model (default: OPENCV)",
    )
    reconstruct_parser.add_argument(
        "--no-gpu",
        action="store_true",
        help="disable GPU SIFT extraction and matching",
    )
    reconstruct_parser.add_argument(
        "--max-image-size",
        type=int,
        default=None,
        help="override the maximum undistorted image edge in pixels",
    )
    reconstruct_parser.add_argument(
        "--mesher",
        choices=("poisson", "delaunay"),
        default=None,
        help="COLMAP mesher (default: poisson)",
    )
    reconstruct_parser.add_argument(
        "--min-images",
        type=int,
        default=24,
        help="minimum recommended photo count (default: 24)",
    )
    reconstruct_parser.add_argument(
        "--force",
        action="store_true",
        help="continue even when there are fewer than --min-images photos",
    )
    reconstruct_parser.add_argument(
        "--dry-run",
        action="store_true",
        help="print the COLMAP commands without running them",
    )
    reconstruct_parser.set_defaults(func=_run_reconstruct)

    prepare_parser = subparsers.add_parser(
        "prepare",
        help="clean a raw mesh before landmark annotation",
    )
    prepare_parser.add_argument(
        "mesh", type=Path, help="raw mesh file (OBJ/PLY/STL)"
    )
    prepare_parser.add_argument(
        "--out",
        required=True,
        type=Path,
        dest="out_mesh",
        help="output mesh (OBJ/PLY/STL)",
    )
    largest_group = prepare_parser.add_mutually_exclusive_group()
    largest_group.add_argument(
        "--keep-largest",
        dest="keep_largest",
        action="store_true",
        default=True,
        help="keep only the largest connected component (default)",
    )
    largest_group.add_argument(
        "--no-keep-largest",
        dest="keep_largest",
        action="store_false",
        help="keep every component at or above the face threshold",
    )
    prepare_parser.add_argument(
        "--min-component-faces",
        type=int,
        default=100,
        help="discard components with fewer faces (default: 100)",
    )
    prepare_parser.add_argument(
        "--no-remove-degenerate",
        dest="remove_degenerate",
        action="store_false",
        default=True,
        help="keep degenerate and duplicate faces",
    )
    prepare_parser.add_argument(
        "--no-merge-vertices",
        dest="merge_vertices",
        action="store_false",
        default=True,
        help="do not weld duplicate vertices",
    )
    prepare_parser.add_argument(
        "--report",
        type=Path,
        default=None,
        help="write preparation statistics as JSON or Markdown",
    )
    prepare_parser.set_defaults(func=_run_prepare)

    scale_parser = subparsers.add_parser(
        "scale",
        help="scale a mesh to a known reference length",
    )
    scale_parser.add_argument("mesh", type=Path, help="mesh file (OBJ/PLY/STL)")
    scale_parser.add_argument(
        "--p1",
        nargs=3,
        type=float,
        required=True,
        metavar=("X", "Y", "Z"),
        help="first endpoint of the reference line in mesh coordinates",
    )
    scale_parser.add_argument(
        "--p2",
        nargs=3,
        type=float,
        required=True,
        metavar=("X", "Y", "Z"),
        help="second endpoint of the reference line in mesh coordinates",
    )
    scale_parser.add_argument(
        "--known-mm",
        type=float,
        required=True,
        help="known length of the reference line in millimetres",
    )
    scale_parser.add_argument(
        "--out",
        required=True,
        type=Path,
        dest="out_mesh",
        help="output mesh (OBJ/PLY/STL)",
    )
    scale_parser.add_argument(
        "--unit",
        choices=_UNIT_CHOICES,
        default="mm",
        help="unit of the input mesh (default: mm)",
    )
    scale_parser.set_defaults(func=_run_scale)

    capture_parser = subparsers.add_parser(
        "capture",
        help="inspect or unpack an iOS capture zip or session directory",
    )
    capture_subparsers = capture_parser.add_subparsers(
        dest="capture_command", metavar="ACTION"
    )

    capture_inspect_parser = capture_subparsers.add_parser(
        "inspect",
        help="validate a capture archive and print its summary",
    )
    capture_inspect_parser.add_argument(
        "path",
        type=Path,
        help="capture zip or session directory",
    )
    capture_inspect_parser.add_argument(
        "--json",
        type=Path,
        default=None,
        help="write the inspection as JSON",
    )
    capture_inspect_parser.set_defaults(func=_run_capture_inspect)

    capture_unpack_parser = capture_subparsers.add_parser(
        "unpack",
        help="safely extract a capture zip and print the photo directory",
    )
    capture_unpack_parser.add_argument(
        "path",
        type=Path,
        help="capture zip or session directory",
    )
    capture_unpack_parser.add_argument(
        "--out",
        required=True,
        type=Path,
        dest="destination",
        help="directory to extract the capture into",
    )
    capture_unpack_parser.add_argument(
        "--force",
        action="store_true",
        help="overwrite same-named files in a non-empty destination",
    )
    capture_unpack_parser.set_defaults(func=_run_capture_unpack)

    capture_parser.set_defaults(
        func=_run_capture_help,
        capture_parser=capture_parser,
    )

    return parser


def _run_measure(args: argparse.Namespace) -> int:
    mesh_unit = args.unit or "mm"
    mesh = load_mesh(args.mesh, unit=mesh_unit)
    landmarks = load_landmarks(args.landmarks, unit=args.unit)
    result = measure_head(mesh, landmarks)

    source = {
        "mesh": str(args.mesh),
        "landmarks": str(args.landmarks),
    }
    wrote_output = False
    if args.json is not None:
        write_json(result, args.json, source=source)
        wrote_output = True
    if args.md is not None:
        write_markdown(result, args.md, source=source)
        wrote_output = True

    if not args.quiet:
        if not wrote_output:
            sys.stdout.write(render_markdown(result, source=source))
        else:
            if args.json is not None:
                print(f"Wrote JSON report: {args.json}")
            if args.md is not None:
                print(f"Wrote Markdown report: {args.md}")
    return 0


def _run_demo(args: argparse.Namespace) -> int:
    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    head = make_synthetic_head(
        subdivisions=args.subdivisions,
        include_euryon=not args.no_euryon,
    )
    mesh_path = out_dir / "demo_head.obj"
    landmarks_path = out_dir / "demo_landmarks.json"
    json_path = out_dir / "demo_report.json"
    markdown_path = out_dir / "demo_report.md"

    head.mesh.export(str(mesh_path))
    write_landmarks(head.landmarks, landmarks_path)

    result = measure_head(head.mesh, head.landmarks)
    source = {
        "mesh": str(mesh_path),
        "landmarks": str(landmarks_path),
    }
    write_json(result, json_path, source=source)
    write_markdown(result, markdown_path, source=source)

    print(
        f"Synthetic head: {len(head.mesh.faces)} faces, "
        f"{len(head.mesh.vertices)} vertices"
    )
    print(f"Wrote mesh: {mesh_path}")
    print(f"Wrote landmarks: {landmarks_path}")
    print(f"Wrote JSON report: {json_path}")
    print(f"Wrote Markdown report: {markdown_path}")
    return 0


def _format_vector(values: list[float]) -> str:
    return "[" + ", ".join(f"{value:.2f}" for value in values) + "]"


def _print_summary(summary: dict[str, Any]) -> None:
    print(f"mesh: {summary['mesh']}")
    print(f"unit: {summary['unit']}")
    print(f"vertices: {summary['vertices']}")
    print(f"faces: {summary['faces']}")
    print(f"bounds_min_mm: {_format_vector(summary['bounds_min_mm'])}")
    print(f"bounds_max_mm: {_format_vector(summary['bounds_max_mm'])}")
    print(f"size_mm: {_format_vector(summary['size_mm'])}")
    print(f"bbox_diagonal_mm: {summary['bbox_diagonal_mm']:.2f}")
    print(f"watertight: {'yes' if summary['watertight'] else 'no'}")
    print(
        "winding_consistent: "
        f"{'yes' if summary['winding_consistent'] else 'no'}"
    )
    print(f"area_mm2: {summary['area_mm2']:.2f}")
    if summary["volume_mm3"] is None:
        print("volume_mm3: unavailable")
    else:
        print(f"volume_mm3: {summary['volume_mm3']:.2f}")

    distances = summary.get("landmark_surface_distances_mm")
    if distances is not None:
        print(
            "landmark_distance_threshold_mm: "
            f"{summary['landmark_distance_threshold_mm']:.2f}"
        )
        print("landmark surface distances (mm):")
        for name, distance in distances.items():
            print(f"  {name}: {distance:.2f}")
        skipped = summary.get("pupils_not_checked", [])
        if skipped:
            print(
                "  skipped (pupils are not surface-checked): "
                f"{', '.join(skipped)}"
            )
        far = summary.get("far_landmarks", [])
        print(f"far_landmarks: {', '.join(far) if far else 'none'}")


def _run_inspect(args: argparse.Namespace) -> int:
    mesh_unit = args.unit or "mm"
    mesh = load_mesh(args.mesh, unit=mesh_unit)
    summary: dict[str, Any] = mesh_summary(mesh)
    summary["mesh"] = str(args.mesh)
    summary["unit"] = "mm"

    if args.landmarks is not None:
        landmarks = load_landmarks(args.landmarks, unit=args.unit)
        distances = landmark_surface_distances(mesh, landmarks)
        threshold = max(
            MIN_LANDMARK_DISTANCE_MM,
            LANDMARK_DISTANCE_BBOX_FRACTION * summary["bbox_diagonal_mm"],
        )
        summary["landmark_distance_threshold_mm"] = threshold
        summary["landmark_surface_distances_mm"] = {
            name: round(distance, 3)
            for name, distance in distances.items()
        }
        summary["far_landmarks"] = [
            name for name, distance in distances.items()
            if distance > threshold
        ]
        summary["pupils_not_checked"] = [
            name
            for name in ("left_pupil", "right_pupil")
            if name in landmarks
        ]

    if args.json is not None:
        target = Path(args.json)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(
            json.dumps(summary, indent=2, ensure_ascii=False) + "\n",
            encoding="utf-8",
        )
        print(f"Wrote JSON inspection: {target}")
    else:
        _print_summary(summary)
    return 0


def _run_reconstruct(args: argparse.Namespace) -> int:
    config_kwargs: dict[str, Any] = {}
    if args.colmap_bin is not None:
        config_kwargs["colmap_bin"] = args.colmap_bin
    if args.matcher is not None:
        config_kwargs["matcher"] = args.matcher
    if args.quality is not None:
        config_kwargs["quality"] = args.quality
    if args.camera_model is not None:
        config_kwargs["camera_model"] = args.camera_model
    if args.no_gpu:
        config_kwargs["use_gpu"] = False
    if args.max_image_size is not None:
        config_kwargs["max_image_size"] = args.max_image_size
    if args.mesher is not None:
        config_kwargs["mesher"] = args.mesher
    config = ColmapConfig(**config_kwargs)

    result = run_colmap(
        args.images_dir,
        args.workspace,
        args.out_mesh,
        config=config,
        min_images=args.min_images,
        dry_run=args.dry_run,
        force=args.force,
    )

    for warning in result.warnings:
        print(f"warning: {warning}", file=sys.stderr)

    if args.dry_run:
        for command in result.commands:
            print(shlex.join(command))
        return 0

    print(f"Wrote mesh: {result.mesh_path}")
    print(f"Images: {result.image_count}")
    print(f"Workspace: {result.workspace}")
    return 0


def _run_prepare(args: argparse.Namespace) -> int:
    config = PrepareConfig(
        keep_largest=args.keep_largest,
        min_component_faces=args.min_component_faces,
        remove_degenerate=args.remove_degenerate,
        merge_vertices=args.merge_vertices,
    )
    _, report = prepare_mesh_file(
        args.mesh,
        args.out_mesh,
        config=config,
        report_path=args.report,
    )
    for warning in report.warnings:
        print(f"warning: {warning}", file=sys.stderr)

    print(f"input faces: {report.input['faces']}")
    print(f"output faces: {report.output['faces']}")
    print(f"components total: {report.components['total']}")
    print(f"components kept: {report.components['kept']}")
    removed = (
        report.components["removed_small"]
        + report.components["removed_large"]
    )
    print(f"components removed: {removed}")
    print(f"Wrote mesh: {args.out_mesh}")
    if args.report is not None:
        print(f"Wrote report: {args.report}")
    return 0


def _run_scale(args: argparse.Namespace) -> int:
    scaled = scale_mesh_file(
        args.mesh,
        args.out_mesh,
        args.p1,
        args.p2,
        args.known_mm,
        unit=args.unit,
    )
    factor = float(scaled.metadata[SCALE_FACTOR_KEY])
    print(f"Wrote scaled mesh: {args.out_mesh}")
    print(f"Scale factor: {factor:.6f}")
    return 0


def _capture_manifest_data(manifest: CaptureManifest) -> dict[str, Any]:
    return {
        "schema_version": manifest.schema_version,
        "app_version": manifest.app_version,
        "created_at": manifest.created_at,
        "mode": manifest.mode,
        "photo_count": manifest.photo_count,
        "min_required": manifest.min_required,
        "recommended": manifest.recommended,
        "device_model": manifest.device_model,
        "notes": manifest.notes,
        "files": list(manifest.files),
    }


def _capture_inspection_data(
    inspection: CaptureInspection,
) -> dict[str, Any]:
    return {
        "source": str(inspection.source),
        "kind": inspection.kind,
        "session_prefix": inspection.session_prefix,
        "image_count": inspection.image_count,
        "manifest": (
            _capture_manifest_data(inspection.manifest)
            if inspection.manifest is not None
            else None
        ),
        "warnings": list(inspection.warnings),
    }


def _print_capture_inspection(inspection: CaptureInspection) -> None:
    print(f"source: {inspection.source}")
    print(f"kind: {inspection.kind}")
    print(f"session: {inspection.session_prefix or '(root)'}")
    manifest = inspection.manifest
    if manifest is None:
        print("manifest: none")
    else:
        print("manifest: yes")
        print(f"mode: {manifest.mode}")
        print(f"photo_count: {manifest.photo_count}")
        print(f"min_required: {manifest.min_required}")
        print(f"recommended: {manifest.recommended}")
        print(f"device_model: {manifest.device_model}")
    print(f"image_count: {inspection.image_count}")
    print(f"warnings: {len(inspection.warnings)}")


def _run_capture_help(args: argparse.Namespace) -> int:
    args.capture_parser.print_help()
    return 0


def _run_capture_inspect(args: argparse.Namespace) -> int:
    inspection = inspect_capture(args.path)
    for warning in inspection.warnings:
        print(f"warning: {warning}", file=sys.stderr)

    if args.json is not None:
        target = Path(args.json)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(
            json.dumps(
                _capture_inspection_data(inspection),
                indent=2,
                ensure_ascii=False,
            )
            + "\n",
            encoding="utf-8",
        )
        print(f"Wrote JSON inspection: {target}")
        return 0

    _print_capture_inspection(inspection)
    return 0


def _run_capture_unpack(args: argparse.Namespace) -> int:
    bundle = unpack_capture(
        args.path,
        args.destination,
        force=args.force,
    )
    for warning in bundle.warnings:
        print(f"warning: {warning}", file=sys.stderr)

    print(f"images_dir: {bundle.images_dir}")
    manifest = bundle.manifest
    if manifest is None:
        print("manifest: none")
    else:
        print(
            "manifest: "
            f"mode={manifest.mode} "
            f"photo_count={manifest.photo_count} "
            f"min_required={manifest.min_required} "
            f"recommended={manifest.recommended} "
            f"device_model={manifest.device_model}"
        )
    print(f"warnings: {len(bundle.warnings)}")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = _build_parser()
    args = parser.parse_args(argv)
    if args.command is None:
        parser.print_help()
        return 0

    try:
        return int(args.func(args))
    except HeadMeasureError as exc:
        print(f"headmeasure: error: {exc}", file=sys.stderr)
        return 1
    except OSError as exc:
        print(f"headmeasure: error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
