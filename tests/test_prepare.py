"""Contract tests for the v0.2 mesh preparation tool.

All meshes are synthetic trimesh primitives; no scan or human data is used.
The behaviours under test are fixed by ``docs/prepare-spec.md``.
"""

from __future__ import annotations

import json
import re
import subprocess
import sys
from pathlib import Path
from typing import Any

import numpy as np
import pytest
import trimesh

from headmeasure import load_mesh
from headmeasure.prepare import PrepareConfig, prepare_mesh

# icosphere(subdivisions=1): 42 vertices / 80 faces
# icosphere(subdivisions=2): 162 vertices / 320 faces
SMALL_VERTICES = 42
SMALL_FACES = 80
BIG_VERTICES = 162
BIG_FACES = 320


def _icosphere(
    subdivisions: int,
    translation: tuple[float, float, float] = (0.0, 0.0, 0.0),
) -> trimesh.Trimesh:
    mesh = trimesh.creation.icosphere(subdivisions=subdivisions)
    mesh.apply_translation(translation)
    return mesh


def _two_spheres() -> trimesh.Trimesh:
    small = _icosphere(1)
    big = _icosphere(2, (200.0, 0.0, 0.0))
    return trimesh.util.concatenate([small, big])


def _prepared_mesh(
    mesh: trimesh.Trimesh, **config_kwargs: Any
) -> trimesh.Trimesh:
    config = PrepareConfig(**config_kwargs)
    outcome = prepare_mesh(mesh, config)
    if isinstance(outcome, trimesh.Trimesh):
        return outcome
    if isinstance(outcome, tuple) and len(outcome) == 2:
        prepared = outcome[0]
    else:
        prepared = getattr(outcome, "mesh", None)
    assert isinstance(prepared, trimesh.Trimesh), (
        f"prepare_mesh returned an unsupported result: {outcome!r}"
    )
    return prepared


def _write_two_spheres(path: Path) -> Path:
    _two_spheres().export(str(path))
    return path


def _run_cli(
    args: list[str], cwd: Path, env: dict[str, str]
) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, "-m", "headmeasure", *args],
        cwd=str(cwd),
        env=env,
        capture_output=True,
        text=True,
        timeout=180,
    )


def _combined_output(
    completed: subprocess.CompletedProcess,
) -> str:
    return completed.stdout + completed.stderr


def test_prepare_config_defaults() -> None:
    config = PrepareConfig()

    assert config.keep_largest is True
    assert config.min_component_faces == 100
    assert config.remove_degenerate is True
    assert config.merge_vertices is True


def test_default_keeps_only_largest_component() -> None:
    prepared = _prepared_mesh(_two_spheres())

    assert len(prepared.faces) == BIG_FACES
    assert len(prepared.vertices) == BIG_VERTICES
    assert prepared.bounds[0][0] > 100.0, (
        "the remaining component should be the large sphere at x=200"
    )
    assert prepared.is_watertight is True


def test_keep_largest_false_keeps_all_components_above_threshold() -> None:
    prepared = _prepared_mesh(
        _two_spheres(), keep_largest=False, min_component_faces=50
    )

    assert len(prepared.faces) == BIG_FACES + SMALL_FACES
    assert len(prepared.vertices) == BIG_VERTICES + SMALL_VERTICES


def test_min_component_faces_filters_small_components() -> None:
    prepared = _prepared_mesh(
        _two_spheres(), keep_largest=False, min_component_faces=200
    )

    assert len(prepared.faces) == BIG_FACES
    assert prepared.bounds[0][0] > 100.0


@pytest.mark.parametrize("keep_largest", [True, False])
def test_all_components_below_threshold_raise(keep_largest: bool) -> None:
    with pytest.raises(ValueError):
        _prepared_mesh(
            _two_spheres(),
            keep_largest=keep_largest,
            min_component_faces=1000,
        )


@pytest.mark.parametrize("value", [0, -1, 1.5])
def test_min_component_faces_must_be_a_positive_integer(value: Any) -> None:
    with pytest.raises((ValueError, TypeError)):
        _prepared_mesh(
            _two_spheres(), keep_largest=False, min_component_faces=value
        )


def _sphere_with_degenerate_face() -> trimesh.Trimesh:
    sphere = _icosphere(1)
    extra = len(sphere.vertices)
    vertices = np.vstack([sphere.vertices, [[5.0, 5.0, 5.0]]])
    faces = np.vstack([sphere.faces, [[extra, extra, 0]]])
    return trimesh.Trimesh(vertices=vertices, faces=faces, process=False)


def test_remove_degenerate_faces_switch() -> None:
    mesh = _sphere_with_degenerate_face()
    assert mesh.nondegenerate_faces().sum() == SMALL_FACES

    cleaned = _prepared_mesh(
        mesh, keep_largest=False, min_component_faces=1
    )
    assert len(cleaned.faces) == SMALL_FACES
    assert np.all(cleaned.area_faces > 0.0)

    kept = _prepared_mesh(
        mesh,
        keep_largest=False,
        min_component_faces=1,
        remove_degenerate=False,
    )
    assert len(kept.faces) == SMALL_FACES + 1
    assert float(kept.area_faces.min()) == pytest.approx(0.0, abs=1e-12)


def _tetra_with_duplicate_vertex() -> trimesh.Trimesh:
    vertices = np.asarray(
        [
            [0.0, 0.0, 0.0],
            [10.0, 0.0, 0.0],
            [0.0, 10.0, 0.0],
            [0.0, 0.0, 10.0],
            [0.0, 0.0, 0.0],
        ],
        dtype=np.float64,
    )
    faces = np.asarray(
        [[0, 1, 2], [4, 1, 3], [0, 2, 3], [1, 2, 3]],
        dtype=np.int64,
    )
    return trimesh.Trimesh(vertices=vertices, faces=faces, process=False)


def test_merge_vertices_switch() -> None:
    mesh = _tetra_with_duplicate_vertex()

    merged = _prepared_mesh(
        mesh, keep_largest=True, min_component_faces=1
    )
    assert len(merged.vertices) == 4
    assert len(merged.faces) == 4
    assert merged.is_watertight is True

    unmerged = _prepared_mesh(
        mesh,
        keep_largest=True,
        min_component_faces=1,
        merge_vertices=False,
    )
    assert len(unmerged.vertices) == 5
    assert len(unmerged.faces) == 4
    assert unmerged.is_watertight is False


def test_single_component_bbox_is_unchanged() -> None:
    mesh = _icosphere(2, (12.5, -4.0, 7.0))
    bounds = mesh.bounds.copy()
    extents = mesh.extents.copy()

    prepared = _prepared_mesh(mesh)

    assert prepared is not mesh
    assert len(prepared.vertices) == len(mesh.vertices) == BIG_VERTICES
    assert len(prepared.faces) == len(mesh.faces) == BIG_FACES
    assert np.allclose(prepared.bounds, bounds, rtol=0.0, atol=1e-9)
    assert np.allclose(prepared.extents, extents, rtol=0.0, atol=1e-9)


def test_prepare_does_not_modify_input_mesh() -> None:
    mesh = _two_spheres()
    vertices = mesh.vertices.copy()
    faces = mesh.faces.copy()

    _prepared_mesh(mesh)

    assert np.array_equal(mesh.vertices, vertices)
    assert np.array_equal(mesh.faces, faces)


@pytest.mark.parametrize("suffix", [".obj", ".ply", ".stl"])
def test_cli_output_formats_reload_with_report_counts(
    tmp_path: Path,
    project_root: Path,
    cli_env: dict[str, str],
    suffix: str,
) -> None:
    input_path = _write_two_spheres(tmp_path / "two_spheres.ply")
    output_path = tmp_path / f"clean{suffix}"
    report_path = tmp_path / "report.json"

    completed = _run_cli(
        [
            "prepare",
            str(input_path),
            "--out",
            str(output_path),
            "--report",
            str(report_path),
        ],
        project_root,
        cli_env,
    )

    output = _combined_output(completed)
    assert completed.returncode == 0, output
    assert output_path.is_file()

    loaded = load_mesh(output_path)
    document = json.loads(report_path.read_text(encoding="utf-8"))
    assert len(loaded.faces) == document["output"]["faces"] == BIG_FACES
    assert len(loaded.vertices) == document["output"]["vertices"] == BIG_VERTICES


def test_report_json_fields_and_values(
    tmp_path: Path,
    project_root: Path,
    cli_env: dict[str, str],
) -> None:
    input_path = _write_two_spheres(tmp_path / "two_spheres.ply")
    output_path = tmp_path / "clean.ply"
    report_path = tmp_path / "report.json"

    completed = _run_cli(
        [
            "prepare",
            str(input_path),
            "--out",
            str(output_path),
            "--report",
            str(report_path),
        ],
        project_root,
        cli_env,
    )
    assert completed.returncode == 0, _combined_output(completed)

    document = json.loads(report_path.read_text(encoding="utf-8"))
    assert set(document) == {
        "schema_version",
        "input",
        "output",
        "components",
        "config",
        "warnings",
    }
    assert document["schema_version"] == "1.0"

    for section, expected in (
        ("input", {"vertices": 204, "faces": 400, "watertight": True}),
        ("output", {"vertices": BIG_VERTICES, "faces": BIG_FACES, "watertight": True}),
    ):
        assert set(document[section]) == {"vertices", "faces", "watertight"}
        assert document[section]["vertices"] == expected["vertices"]
        assert document[section]["faces"] == expected["faces"]
        assert document[section]["watertight"] is expected["watertight"]
        assert isinstance(document[section]["vertices"], int)
        assert isinstance(document[section]["faces"], int)

    components = document["components"]
    assert set(components) == {
        "total",
        "kept",
        "removed_small",
        "removed_large",
        "kept_face_counts",
        "removed_face_counts",
    }
    assert components["total"] == 2
    assert components["kept"] == 1
    assert components["removed_small"] == 1
    assert components["removed_large"] == 0
    assert components["kept_face_counts"] == [BIG_FACES]
    assert components["removed_face_counts"] == [SMALL_FACES]
    for key in ("total", "kept", "removed_small", "removed_large"):
        value = components[key]
        assert isinstance(value, int) and not isinstance(value, bool)
    assert all(isinstance(value, int) for value in components["kept_face_counts"])
    assert all(
        isinstance(value, int) for value in components["removed_face_counts"]
    )

    assert document["config"] == {
        "keep_largest": True,
        "min_component_faces": 100,
        "remove_degenerate": True,
        "merge_vertices": True,
    }
    assert isinstance(document["warnings"], list)
    assert all(isinstance(item, str) for item in document["warnings"])


def test_report_json_reflects_cli_flags_and_kept_components(
    tmp_path: Path,
    project_root: Path,
    cli_env: dict[str, str],
) -> None:
    input_path = _write_two_spheres(tmp_path / "two_spheres.ply")
    output_path = tmp_path / "clean.ply"
    report_path = tmp_path / "report.json"

    completed = _run_cli(
        [
            "prepare",
            str(input_path),
            "--out",
            str(output_path),
            "--no-keep-largest",
            "--min-component-faces",
            "50",
            "--no-remove-degenerate",
            "--no-merge-vertices",
            "--report",
            str(report_path),
        ],
        project_root,
        cli_env,
    )
    assert completed.returncode == 0, _combined_output(completed)

    document = json.loads(report_path.read_text(encoding="utf-8"))
    assert document["config"] == {
        "keep_largest": False,
        "min_component_faces": 50,
        "remove_degenerate": False,
        "merge_vertices": False,
    }
    components = document["components"]
    assert components["total"] == 2
    assert components["kept"] == 2
    assert components["removed_small"] == 0
    assert components["removed_large"] == 0
    assert sorted(components["kept_face_counts"]) == [SMALL_FACES, BIG_FACES]
    assert components["removed_face_counts"] == []
    assert document["output"] == {
        "vertices": BIG_VERTICES + SMALL_VERTICES,
        "faces": BIG_FACES + SMALL_FACES,
        "watertight": True,
    }


def test_report_warns_when_keep_largest_drops_eligible_component(
    tmp_path: Path,
    project_root: Path,
    cli_env: dict[str, str],
) -> None:
    input_path = _write_two_spheres(tmp_path / "two_spheres.ply")
    output_path = tmp_path / "clean.ply"
    report_path = tmp_path / "report.json"

    completed = _run_cli(
        [
            "prepare",
            str(input_path),
            "--out",
            str(output_path),
            "--min-component-faces",
            "50",
            "--report",
            str(report_path),
        ],
        project_root,
        cli_env,
    )
    assert completed.returncode == 0, _combined_output(completed)

    document = json.loads(report_path.read_text(encoding="utf-8"))
    components = document["components"]
    assert components["kept"] == 1
    assert components["removed_small"] == 0
    assert components["removed_large"] == 1
    assert components["kept_face_counts"] == [BIG_FACES]
    assert components["removed_face_counts"] == [SMALL_FACES]
    assert document["warnings"], (
        "removing an above-threshold component because it is not the largest "
        "must be recorded as a warning"
    )


def test_markdown_report_has_stats_and_disclaimer(
    tmp_path: Path,
    project_root: Path,
    cli_env: dict[str, str],
) -> None:
    input_path = _write_two_spheres(tmp_path / "two_spheres.ply")
    output_path = tmp_path / "clean.ply"
    report_path = tmp_path / "report.md"

    completed = _run_cli(
        [
            "prepare",
            str(input_path),
            "--out",
            str(output_path),
            "--report",
            str(report_path),
        ],
        project_root,
        cli_env,
    )
    assert completed.returncode == 0, _combined_output(completed)
    assert report_path.is_file()

    text = report_path.read_text(encoding="utf-8")
    lowered = text.lower()
    assert "免责" in text or "disclaimer" in lowered
    assert str(400) in text, "input face count is missing from the report"
    assert str(BIG_FACES) in text, "output face count is missing from the report"
    assert "组件" in text or "component" in lowered
    assert "输入" in text or "input" in lowered
    assert "输出" in text or "output" in lowered


def test_cli_prepare_smoke(
    tmp_path: Path,
    project_root: Path,
    cli_env: dict[str, str],
) -> None:
    input_path = _write_two_spheres(tmp_path / "two_spheres.ply")
    output_path = tmp_path / "clean.ply"

    completed = _run_cli(
        ["prepare", str(input_path), "--out", str(output_path)],
        project_root,
        cli_env,
    )

    output = _combined_output(completed)
    assert completed.returncode == 0, output
    assert output_path.is_file()
    assert str(output_path) in output
    assert "400" in output
    assert str(BIG_FACES) in output
    assert re.search(r"(kept|保留)", output, re.IGNORECASE)
    assert re.search(r"(removed|移除)", output, re.IGNORECASE)


def test_cli_missing_input_fails(
    tmp_path: Path,
    project_root: Path,
    cli_env: dict[str, str],
) -> None:
    output_path = tmp_path / "clean.ply"

    completed = _run_cli(
        [
            "prepare",
            str(tmp_path / "missing.obj"),
            "--out",
            str(output_path),
        ],
        project_root,
        cli_env,
    )

    output = _combined_output(completed)
    assert completed.returncode != 0, output
    assert "error" in output.lower()
    assert not output_path.exists()


@pytest.mark.parametrize(
    "content",
    [
        "",
        "v 0 0 0\nv 1 0 0\nv 0 1 0\n",
    ],
)
def test_cli_empty_or_face_less_mesh_fails(
    tmp_path: Path,
    project_root: Path,
    cli_env: dict[str, str],
    content: str,
) -> None:
    input_path = tmp_path / "broken.obj"
    input_path.write_text(content, encoding="utf-8")
    output_path = tmp_path / "clean.ply"

    completed = _run_cli(
        ["prepare", str(input_path), "--out", str(output_path)],
        project_root,
        cli_env,
    )

    output = _combined_output(completed)
    assert completed.returncode != 0, output
    assert "error" in output.lower()
    assert not output_path.exists()


def test_cli_rejects_unsupported_output_format(
    tmp_path: Path,
    project_root: Path,
    cli_env: dict[str, str],
) -> None:
    input_path = _write_two_spheres(tmp_path / "two_spheres.ply")
    output_path = tmp_path / "clean.xyz"

    completed = _run_cli(
        ["prepare", str(input_path), "--out", str(output_path)],
        project_root,
        cli_env,
    )

    output = _combined_output(completed)
    assert completed.returncode != 0, output
    assert re.search(r"(format|suffix|格式|后缀)", output, re.IGNORECASE)
    assert not output_path.exists()


def test_cli_all_components_below_threshold_fails(
    tmp_path: Path,
    project_root: Path,
    cli_env: dict[str, str],
) -> None:
    input_path = _write_two_spheres(tmp_path / "two_spheres.ply")
    output_path = tmp_path / "clean.ply"

    completed = _run_cli(
        [
            "prepare",
            str(input_path),
            "--out",
            str(output_path),
            "--min-component-faces",
            "1000",
        ],
        project_root,
        cli_env,
    )

    output = _combined_output(completed)
    assert completed.returncode != 0, output
    assert "error" in output.lower()
    assert not output_path.exists()


@pytest.mark.parametrize("value", ["0", "-5"])
def test_cli_rejects_non_positive_min_component_faces(
    tmp_path: Path,
    project_root: Path,
    cli_env: dict[str, str],
    value: str,
) -> None:
    input_path = _write_two_spheres(tmp_path / "two_spheres.ply")
    output_path = tmp_path / "clean.ply"

    completed = _run_cli(
        [
            "prepare",
            str(input_path),
            "--out",
            str(output_path),
            "--min-component-faces",
            value,
        ],
        project_root,
        cli_env,
    )

    output = _combined_output(completed)
    assert completed.returncode != 0, output
    assert "error" in output.lower()
