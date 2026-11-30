"""End-to-end CLI smoke tests for ``headmeasure capture``."""

from __future__ import annotations

import json
import subprocess
import sys
import zipfile
from pathlib import Path

SESSION_ID = "20261130-093000"
PHOTOS = ("photo_0001.jpg", "photo_0002.jpg")


def _manifest(**overrides: object) -> dict[str, object]:
    payload: dict[str, object] = {
        "schema_version": "1.0",
        "app_version": "0.1.0",
        "created_at": "2026-11-30T09:30:00Z",
        "mode": "assistant",
        "photo_count": len(PHOTOS),
        "min_required": 36,
        "recommended": 44,
        "device_model": "iPhone17,1",
        "notes": "",
        "files": list(PHOTOS),
    }
    payload.update(overrides)
    return payload


def _zip_capture(
    path: Path,
    manifest: dict[str, object] | None,
    photos: tuple[str, ...] = PHOTOS,
) -> Path:
    prefix = f"Captures/{SESSION_ID}"
    entries: dict[str, bytes] = {}
    if manifest is not None:
        entries[f"{prefix}/manifest.json"] = json.dumps(manifest).encode("utf-8")
    for name in photos:
        entries[f"{prefix}/{name}"] = b"synthetic-jpeg:" + name.encode("utf-8")
    with zipfile.ZipFile(path, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for name, data in entries.items():
            archive.writestr(name, data)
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


def test_cli_capture_inspect_prints_summary(
    tmp_path: Path, project_root: Path, cli_env: dict[str, str]
) -> None:
    archive = _zip_capture(tmp_path / f"{SESSION_ID}.zip", _manifest())

    completed = _run_cli(
        ["capture", "inspect", str(archive)], project_root, cli_env
    )

    output = completed.stdout + completed.stderr
    assert completed.returncode == 0, output
    assert "zip" in output.lower()
    assert SESSION_ID in output
    assert "assistant" in output
    assert "36" in output
    assert "44" in output
    assert "iPhone17,1" in output


def test_cli_capture_inspect_json_is_parseable(
    tmp_path: Path, project_root: Path, cli_env: dict[str, str]
) -> None:
    archive = _zip_capture(tmp_path / f"{SESSION_ID}.zip", _manifest())
    json_path = tmp_path / "inspection.json"

    completed = _run_cli(
        [
            "capture",
            "inspect",
            str(archive),
            "--json",
            str(json_path),
        ],
        project_root,
        cli_env,
    )

    output = completed.stdout + completed.stderr
    assert completed.returncode == 0, output
    assert json_path.is_file(), output
    data = json.loads(json_path.read_text(encoding="utf-8"))
    serialized = json.dumps(data, ensure_ascii=False)
    assert "assistant" in serialized
    assert SESSION_ID in serialized


def test_cli_capture_inspect_legacy_directory_warns(
    tmp_path: Path, project_root: Path, cli_env: dict[str, str]
) -> None:
    session = tmp_path / "legacy"
    session.mkdir()
    for name in PHOTOS:
        (session / name).write_bytes(b"synthetic-jpeg")

    completed = _run_cli(
        ["capture", "inspect", str(session)], project_root, cli_env
    )

    output = completed.stdout + completed.stderr
    assert completed.returncode == 0, output
    assert "warning" in output.lower()


def test_cli_capture_unpack_prints_images_dir(
    tmp_path: Path, project_root: Path, cli_env: dict[str, str]
) -> None:
    archive = _zip_capture(tmp_path / f"{SESSION_ID}.zip", _manifest())
    destination = tmp_path / "unpacked"

    completed = _run_cli(
        [
            "capture",
            "unpack",
            str(archive),
            "--out",
            str(destination),
        ],
        project_root,
        cli_env,
    )

    output = completed.stdout + completed.stderr
    assert completed.returncode == 0, output
    images_dir = destination / "Captures" / SESSION_ID
    for name in PHOTOS:
        assert (images_dir / name).is_file(), output
    assert SESSION_ID in output
    assert "Captures" in output
    assert "manifest" in output.lower()
    assert "photo_count" in output
    assert "36" in output
    assert "44" in output


def test_cli_capture_inspect_rejects_unsafe_zip(
    tmp_path: Path, project_root: Path, cli_env: dict[str, str]
) -> None:
    archive = tmp_path / "evil.zip"
    with zipfile.ZipFile(archive, "w") as handle:
        handle.writestr("../evil.jpg", b"synthetic-jpeg")

    completed = _run_cli(
        ["capture", "inspect", str(archive)], project_root, cli_env
    )

    output = completed.stdout + completed.stderr
    assert completed.returncode != 0
    assert "error" in output.lower()
    assert "Traceback" not in output
    assert not (tmp_path / "evil.jpg").exists()


def test_cli_capture_unpack_requires_out(
    tmp_path: Path, project_root: Path, cli_env: dict[str, str]
) -> None:
    archive = _zip_capture(tmp_path / f"{SESSION_ID}.zip", _manifest())

    completed = _run_cli(
        ["capture", "unpack", str(archive)], project_root, cli_env
    )

    output = completed.stdout + completed.stderr
    assert completed.returncode != 0
    assert "--out" in output


def test_cli_capture_inspect_missing_path_returns_error(
    tmp_path: Path, project_root: Path, cli_env: dict[str, str]
) -> None:
    completed = _run_cli(
        ["capture", "inspect", str(tmp_path / "missing.zip")],
        project_root,
        cli_env,
    )

    output = completed.stdout + completed.stderr
    assert completed.returncode != 0
    assert "error" in output.lower()
    assert "Traceback" not in output


def test_cli_capture_unpack_non_empty_destination_needs_force(
    tmp_path: Path, project_root: Path, cli_env: dict[str, str]
) -> None:
    archive = _zip_capture(tmp_path / f"{SESSION_ID}.zip", _manifest())
    destination = tmp_path / "unpacked"
    destination.mkdir()
    (destination / "keep.txt").write_text("keep", encoding="utf-8")

    blocked = _run_cli(
        [
            "capture",
            "unpack",
            str(archive),
            "--out",
            str(destination),
        ],
        project_root,
        cli_env,
    )
    blocked_output = blocked.stdout + blocked.stderr
    assert blocked.returncode != 0, blocked_output
    assert (destination / "keep.txt").read_text(encoding="utf-8") == "keep"

    forced = _run_cli(
        [
            "capture",
            "unpack",
            str(archive),
            "--out",
            str(destination),
            "--force",
        ],
        project_root,
        cli_env,
    )
    forced_output = forced.stdout + forced.stderr
    assert forced.returncode == 0, forced_output
    assert (
        destination / "Captures" / SESSION_ID / "photo_0001.jpg"
    ).is_file()
    assert (destination / "keep.txt").read_text(encoding="utf-8") == "keep"
