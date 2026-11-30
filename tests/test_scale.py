"""Contract tests for the v0.2 scale tool and its CLI entry point."""

from __future__ import annotations

import math
import re
import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest
import trimesh

from headmeasure.scale import scale_mesh_file, scale_mesh_to_reference


def _box_mesh() -> trimesh.Trimesh:
    return trimesh.creation.box(extents=(10.0, 20.0, 30.0))


def test_scale_mesh_to_reference_hits_known_distance() -> None:
    mesh = _box_mesh()
    original_vertices = mesh.vertices.copy()
    p1 = mesh.vertices[0].copy()
    p2 = mesh.vertices[1].copy()
    known_mm = 150.0
    factor = known_mm / math.dist(tuple(p1), tuple(p2))

    scaled = scale_mesh_to_reference(mesh, p1, p2, known_mm)

    assert scaled is not mesh, "the input mesh must not be modified in place"
    assert scaled.metadata["headmeasure_scale_factor"] == pytest.approx(
        factor, rel=0.0, abs=1e-12
    )
    assert np.allclose(scaled.extents, mesh.extents * factor, rtol=0.0, atol=1e-9)
    assert np.array_equal(mesh.vertices, original_vertices)

    scaled_distance = float(
        np.linalg.norm(scaled.vertices[1] - scaled.vertices[0])
    )
    assert abs(scaled_distance - known_mm) <= 1e-6


@pytest.mark.parametrize(
    ("p1", "p2"),
    [
        ((0.0, 0.0), (1.0, 0.0, 0.0)),
        ((0.0, 0.0, 0.0), (1.0, 0.0)),
        ((0.0, 0.0, 0.0, 0.0), (1.0, 0.0, 0.0)),
        ((0.0, 0.0, 0.0), (1.0, 0.0, 0.0, 0.0)),
        ((0.0, 0.0, float("nan")), (1.0, 0.0, 0.0)),
        ((0.0, 0.0, 0.0), (float("inf"), 0.0, 0.0)),
        (("abc", "0", "0"), (1.0, 0.0, 0.0)),
    ],
)
def test_invalid_reference_points_raise(
    p1: tuple, p2: tuple
) -> None:
    with pytest.raises((ValueError, TypeError)):
        scale_mesh_to_reference(_box_mesh(), p1, p2, 150.0)


def test_zero_reference_distance_raises() -> None:
    point = (1.0, 2.0, 3.0)

    with pytest.raises((ValueError, TypeError)):
        scale_mesh_to_reference(_box_mesh(), point, point, 150.0)


@pytest.mark.parametrize("known_mm", [0.0, -1.0, -0.001])
def test_non_positive_known_mm_raises(known_mm: float) -> None:
    with pytest.raises((ValueError, TypeError)):
        scale_mesh_to_reference(
            _box_mesh(), (0.0, 0.0, 0.0), (0.0, 0.0, 30.0), known_mm
        )


def test_scale_mesh_file_exports_scaled_mesh(tmp_path: Path) -> None:
    input_path = tmp_path / "box.obj"
    output_path = tmp_path / "box_scaled.obj"
    _box_mesh().export(str(input_path))

    scale_mesh_file(
        input_path,
        output_path,
        (0.0, 0.0, 0.0),
        (0.0, 0.0, 30.0),
        150.0,
        unit="mm",
    )

    assert output_path.is_file()
    loaded = trimesh.load(str(output_path), force="mesh", process=False)
    assert np.allclose(
        loaded.extents, (50.0, 100.0, 150.0), rtol=0.0, atol=1e-6
    )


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


def test_cli_scale_smoke(
    tmp_path: Path, project_root: Path, cli_env: dict[str, str]
) -> None:
    input_path = tmp_path / "box.obj"
    output_path = tmp_path / "box_scaled.obj"
    _box_mesh().export(str(input_path))

    completed = _run_cli(
        [
            "scale",
            str(input_path),
            "--p1",
            "0",
            "0",
            "0",
            "--p2",
            "0",
            "0",
            "30",
            "--known-mm",
            "150",
            "--out",
            str(output_path),
        ],
        project_root,
        cli_env,
    )

    output = completed.stdout + completed.stderr
    assert completed.returncode == 0, output
    assert output_path.is_file()
    assert "factor" in output.lower()
    assert re.search(r"(?<!\d)5(?:\.0+)?(?!\d)", output), (
        f"expected the 5x scale factor in CLI output:\n{output}"
    )

    loaded = trimesh.load(str(output_path), force="mesh", process=False)
    assert np.allclose(
        loaded.extents, (50.0, 100.0, 150.0), rtol=0.0, atol=1e-6
    )
