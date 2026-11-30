"""End-to-end CLI smoke tests for the documented commands."""

from __future__ import annotations

import json
import subprocess
import sys

from helpers import (
    REQUIRED_LANDMARKS,
    SIX_MEASUREMENTS,
    assert_report_contract,
    measurement_value,
)


def _run_cli(
    args: list[str], cwd, env: dict[str, str]
) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, "-m", "headmeasure", *args],
        cwd=str(cwd),
        env=env,
        capture_output=True,
        text=True,
        timeout=180,
    )


def test_cli_help_smoke(project_root, cli_env: dict[str, str]) -> None:
    completed = _run_cli(["--help"], project_root, cli_env)
    assert completed.returncode == 0, completed.stderr
    assert "demo" in (completed.stdout + completed.stderr)


def test_cli_measure_writes_json_and_markdown(
    tmp_path, project_root, cli_env: dict[str, str]
) -> None:
    mesh_path = project_root / "examples" / "demo_head.obj"
    landmarks_path = project_root / "examples" / "demo_landmarks.json"
    json_path = tmp_path / "report.json"
    markdown_path = tmp_path / "report.md"
    completed = _run_cli(
        [
            "measure",
            str(mesh_path),
            "--landmarks",
            str(landmarks_path),
            "--json",
            str(json_path),
            "--md",
            str(markdown_path),
            "--quiet",
        ],
        project_root,
        cli_env,
    )
    assert completed.returncode == 0, (
        f"measure failed\nstdout:\n{completed.stdout}\nstderr:\n{completed.stderr}"
    )
    assert json_path.is_file()
    assert markdown_path.is_file()

    report = json.loads(json_path.read_text(encoding="utf-8"))
    assert_report_contract(report)
    assert "未经过真人精度验证" in markdown_path.read_text(encoding="utf-8")


def test_cli_demo_generates_loadable_examples(
    tmp_path, project_root, cli_env: dict[str, str]
) -> None:
    out_dir = tmp_path / "demo"
    completed = _run_cli(["demo", "--out-dir", str(out_dir)], project_root, cli_env)
    assert completed.returncode == 0, (
        f"demo failed\nstdout:\n{completed.stdout}\nstderr:\n{completed.stderr}"
    )

    mesh_path = out_dir / "demo_head.obj"
    landmarks_path = out_dir / "demo_landmarks.json"
    report_path = out_dir / "demo_report.json"
    markdown_path = out_dir / "demo_report.md"
    for path in (mesh_path, landmarks_path, report_path, markdown_path):
        assert path.is_file(), f"missing generated file: {path}"

    landmark_document = json.loads(landmarks_path.read_text(encoding="utf-8"))
    assert landmark_document["schema_version"] == "1.0"
    assert landmark_document["unit"] in {"mm", "cm", "m", "in"}
    for key in REQUIRED_LANDMARKS:
        assert key in landmark_document["landmarks"]
        assert len(landmark_document["landmarks"][key]) == 3

    report = json.loads(report_path.read_text(encoding="utf-8"))
    assert_report_contract(report)
    assert set(report["measurements"]) == set(SIX_MEASUREMENTS)

    from headmeasure import load_landmarks, load_mesh, measure_head

    mesh = load_mesh(str(mesh_path), unit="mm")
    landmarks = load_landmarks(str(landmarks_path))
    remeasured = measure_head(mesh, landmarks)
    for key in SIX_MEASUREMENTS:
        difference = abs(
            measurement_value(remeasured, key)
            - report["measurements"][key]["value_mm"]
        )
        assert difference <= 0.1001
