"""Contract tests for the v0.2 COLMAP reconstruction adapter.

No real COLMAP installation is required: the command builder and dry-run are
tested directly, a missing binary is simulated with a path that does not
exist, and execution-path tests use a temporary fake executable.
"""

from __future__ import annotations

import shlex
import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest
import trimesh

from headmeasure.reconstruct import (
    ColmapConfig,
    ReconstructionError,
    build_colmap_commands,
    inspect_photo_set,
    run_colmap,
)

COLMAP_SEQUENCE = [
    "feature_extractor",
    "exhaustive_matcher",
    "mapper",
    "image_undistorter",
    "patch_match_stereo",
    "stereo_fusion",
    "poisson_mesher",
]


def _write_photos(directory: Path, count: int, suffix: str = ".jpg") -> None:
    directory.mkdir(parents=True, exist_ok=True)
    for index in range(count):
        (directory / f"frame_{index:03d}{suffix}").write_bytes(b"")


def _photo_set(tmp_path: Path, count: int = 24) -> Path:
    directory = tmp_path / "photos"
    _write_photos(directory, count)
    return directory


def _flag_value(command: list[str], flag: str) -> str:
    positions = [index for index, token in enumerate(command) if token == flag]
    assert positions, f"missing {flag!r} in command: {command}"
    index = positions[-1]
    assert index + 1 < len(command), f"missing value for {flag!r} in {command}"
    return command[index + 1]


def _path_value(command: list[str], flag: str) -> Path:
    return Path(_flag_value(command, flag))


def _same_path(left: object, right: object) -> bool:
    return Path(str(left)).resolve() == Path(str(right)).resolve()


def _command_named(commands: list[list[str]], subcommand: str) -> list[str]:
    matches = [
        command
        for command in commands
        if len(command) > 1 and command[1] == subcommand
    ]
    assert len(matches) == 1, (
        f"expected exactly one {subcommand!r} command, got {commands}"
    )
    return matches[0]


def _fake_colmap(
    tmp_path: Path, workspace: Path, *, write_mesh: bool = True
) -> Path:
    """Create an executable that mimics the COLMAP subcommands we invoke.

    Only the mesher/fusion outputs matter to the adapter; every other
    subcommand succeeds without producing files.
    """

    sample = tmp_path / "sample.ply"
    trimesh.Trimesh(
        vertices=np.asarray(
            [[0.0, 0.0, 0.0], [1.0, 0.0, 0.0], [0.0, 1.0, 0.0]],
            dtype=np.float64,
        ),
        faces=np.asarray([[0, 1, 2]], dtype=np.int64),
        process=False,
    ).export(str(sample))

    dense = workspace / "dense"
    script = tmp_path / "fake_colmap.sh"
    lines = [
        "#!/usr/bin/env bash",
        "set -eu",
        'sub="${1:-}"',
    ]
    if write_mesh:
        lines.extend(
            [
                'case "$sub" in',
                "  stereo_fusion)",
                f"    mkdir -p {shlex.quote(str(dense))}",
                f"    cp {shlex.quote(str(sample))} "
                f"{shlex.quote(str(dense / 'fused.ply'))}",
                "    ;;",
                "  *mesher)",
                f"    mkdir -p {shlex.quote(str(dense))}",
                f"    cp {shlex.quote(str(sample))} "
                f"{shlex.quote(str(dense / 'meshed.ply'))}",
                "    ;;",
                "esac",
            ]
        )
    lines.append("exit 0")
    script.write_text("\n".join(lines) + "\n", encoding="utf-8")
    script.chmod(0o755)
    return script


def test_inspect_photo_set_empty_directory_raises(tmp_path: Path) -> None:
    directory = tmp_path / "empty"
    directory.mkdir()

    with pytest.raises(ReconstructionError):
        inspect_photo_set(directory)


def test_inspect_photo_set_without_supported_images_raises(
    tmp_path: Path,
) -> None:
    directory = tmp_path / "not_photos"
    directory.mkdir()
    (directory / "notes.txt").write_text("no photos here", encoding="utf-8")
    (directory / "preview.gif").write_bytes(b"GIF89a")

    with pytest.raises(ReconstructionError):
        inspect_photo_set(directory)


def test_inspect_photo_set_warns_below_minimum(tmp_path: Path) -> None:
    directory = _photo_set(tmp_path, count=3)

    summary = inspect_photo_set(directory)

    assert summary.image_count == 3
    assert summary.warnings, "a photo set below min_images must carry a warning"
    assert _same_path(summary.directory, directory)


def test_inspect_photo_set_minimum_count_has_no_count_warning(
    tmp_path: Path,
) -> None:
    directory = _photo_set(tmp_path, count=24)

    summary = inspect_photo_set(directory)

    assert summary.image_count == 24
    assert not summary.warnings


def test_inspect_photo_set_recurses_and_ignores_non_photo_files(
    tmp_path: Path,
) -> None:
    directory = tmp_path / "set"
    _write_photos(directory, 2, ".JPG")
    _write_photos(directory / "nested", 2, ".Png")
    _write_photos(directory / "nested" / "deeper", 1, ".TIFF")
    _write_photos(directory, 1, ".heic")
    (directory / "notes.txt").write_text("ignore me", encoding="utf-8")
    (directory / "nested" / "animation.gif").write_bytes(b"GIF89a")

    summary = inspect_photo_set(directory, min_images=6)

    assert summary.image_count == 6
    assert not summary.warnings


def test_inspect_photo_set_counts_all_supported_extensions(
    tmp_path: Path,
) -> None:
    directory = tmp_path / "extensions"
    directory.mkdir()
    suffixes = (".jpg", ".JPEG", ".png", ".TIF", ".tiff", ".HEIC", ".heif")
    for index, suffix in enumerate(suffixes):
        (directory / f"image_{index}{suffix}").write_bytes(b"")

    summary = inspect_photo_set(directory, min_images=len(suffixes))

    assert summary.image_count == len(suffixes)
    assert not summary.warnings


def test_colmap_config_defaults() -> None:
    config = ColmapConfig()

    assert config.colmap_bin == "colmap"
    assert config.matcher == "exhaustive"
    assert config.quality == "medium"
    assert config.camera_model == "OPENCV"
    assert config.use_gpu is True
    assert config.max_image_size is None
    assert config.mesher == "poisson"


def test_build_colmap_commands_runs_seven_subcommands_in_order(
    tmp_path: Path,
) -> None:
    images = _photo_set(tmp_path)
    workspace = tmp_path / "workspace"
    config = ColmapConfig()

    commands = build_colmap_commands(images, workspace, config)

    assert len(commands) == 7
    assert all(command[0] == config.colmap_bin for command in commands)
    assert [command[1] for command in commands] == COLMAP_SEQUENCE


def test_feature_extractor_arguments(tmp_path: Path) -> None:
    images = _photo_set(tmp_path)
    workspace = tmp_path / "workspace"
    config = ColmapConfig(camera_model="PINHOLE")

    commands = build_colmap_commands(images, workspace, config)
    feature = _command_named(commands, "feature_extractor")

    assert _flag_value(feature, "--ImageReader.camera_model") == "PINHOLE"
    assert _flag_value(feature, "--ImageReader.single_camera") == "1"
    assert _flag_value(feature, "--SiftExtraction.use_gpu") == "1"
    assert any(_same_path(token, images) for token in feature), (
        f"feature_extractor does not reference the image directory: {feature}"
    )


@pytest.mark.parametrize(
    ("matcher", "subcommand"),
    [
        ("exhaustive", "exhaustive_matcher"),
        ("sequential", "sequential_matcher"),
    ],
)
def test_matcher_selection(
    tmp_path: Path, matcher: str, subcommand: str
) -> None:
    images = _photo_set(tmp_path)
    workspace = tmp_path / "workspace"
    config = ColmapConfig(matcher=matcher)

    commands = build_colmap_commands(images, workspace, config)
    matcher_command = _command_named(commands, subcommand)

    assert commands[1] == matcher_command
    assert _flag_value(matcher_command, "--SiftMatching.use_gpu") == "1"


def test_gpu_can_be_disabled(tmp_path: Path) -> None:
    images = _photo_set(tmp_path)
    workspace = tmp_path / "workspace"
    config = ColmapConfig(use_gpu=False)

    commands = build_colmap_commands(images, workspace, config)

    assert _flag_value(commands[0], "--SiftExtraction.use_gpu") == "0"
    assert _flag_value(commands[1], "--SiftMatching.use_gpu") == "0"


@pytest.mark.parametrize(
    ("quality", "max_image_size"),
    [("low", "1000"), ("medium", "2000"), ("high", "3200")],
)
def test_quality_sets_max_image_size(
    tmp_path: Path, quality: str, max_image_size: str
) -> None:
    images = _photo_set(tmp_path)
    workspace = tmp_path / "workspace"
    config = ColmapConfig(quality=quality)

    commands = build_colmap_commands(images, workspace, config)
    undistorter = _command_named(commands, "image_undistorter")

    assert _flag_value(undistorter, "--max_image_size") == max_image_size


def test_explicit_max_image_size_overrides_quality(tmp_path: Path) -> None:
    images = _photo_set(tmp_path)
    workspace = tmp_path / "workspace"
    config = ColmapConfig(quality="high", max_image_size=1500)

    commands = build_colmap_commands(images, workspace, config)
    undistorter = _command_named(commands, "image_undistorter")

    assert _flag_value(undistorter, "--max_image_size") == "1500"


def test_workspace_paths_and_dense_flags(tmp_path: Path) -> None:
    images = _photo_set(tmp_path)
    workspace = tmp_path / "workspace"

    commands = build_colmap_commands(images, workspace, ColmapConfig())

    mapper = _command_named(commands, "mapper")
    assert _path_value(mapper, "--output_path").resolve() == (
        workspace / "sparse"
    ).resolve()

    undistorter = _command_named(commands, "image_undistorter")
    assert _path_value(undistorter, "--input_path").resolve() == (
        workspace / "sparse" / "0"
    ).resolve()
    assert _path_value(undistorter, "--output_path").resolve() == (
        workspace / "dense"
    ).resolve()
    assert _flag_value(undistorter, "--output_type") == "COLMAP"

    patch_match = _command_named(commands, "patch_match_stereo")
    assert _path_value(patch_match, "--workspace_path").resolve() == (
        workspace / "dense"
    ).resolve()
    assert _flag_value(patch_match, "--workspace_format") == "COLMAP"
    assert _flag_value(
        patch_match, "--PatchMatchStereo.geom_consistency"
    ) == "true"

    fusion = _command_named(commands, "stereo_fusion")
    assert _path_value(fusion, "--workspace_path").resolve() == (
        workspace / "dense"
    ).resolve()
    assert _flag_value(fusion, "--workspace_format") == "COLMAP"
    assert _flag_value(fusion, "--input_type") == "geometric"
    assert _path_value(fusion, "--output_path").resolve() == (
        workspace / "dense" / "fused.ply"
    ).resolve()


@pytest.mark.parametrize(
    ("mesher", "subcommand"),
    [("poisson", "poisson_mesher"), ("delaunay", "delaunay_mesher")],
)
def test_mesher_selection_and_mesh_paths(
    tmp_path: Path, mesher: str, subcommand: str
) -> None:
    images = _photo_set(tmp_path)
    workspace = tmp_path / "workspace"
    config = ColmapConfig(mesher=mesher)

    commands = build_colmap_commands(images, workspace, config)
    mesher_command = _command_named(commands, subcommand)

    assert mesher_command is commands[-1]
    assert any(
        _same_path(token, workspace / "dense" / "fused.ply")
        for token in mesher_command
    ), f"mesher does not consume fused.ply: {mesher_command}"
    assert any(
        _same_path(token, workspace / "dense" / "meshed.ply")
        for token in mesher_command
    ), f"mesher does not write meshed.ply: {mesher_command}"


def test_dry_run_needs_no_colmap_and_creates_no_workspace(
    tmp_path: Path,
) -> None:
    images = _photo_set(tmp_path)
    workspace = tmp_path / "workspace"
    out_mesh = tmp_path / "head.ply"
    config = ColmapConfig(colmap_bin=str(tmp_path / "missing-colmap"))

    result = run_colmap(
        images,
        workspace,
        out_mesh,
        config=config,
        dry_run=True,
    )

    assert not workspace.exists(), "dry-run must not create the workspace"
    assert not out_mesh.exists(), "dry-run must not write the output mesh"
    assert result.image_count == 24
    assert len(result.commands) == 7
    assert [command[1] for command in result.commands] == COLMAP_SEQUENCE
    assert _same_path(result.workspace, workspace)
    assert _same_path(result.mesh_path, out_mesh)


def test_missing_colmap_binary_raises(tmp_path: Path) -> None:
    images = _photo_set(tmp_path)
    workspace = tmp_path / "workspace"
    out_mesh = tmp_path / "head.ply"
    config = ColmapConfig(colmap_bin=str(tmp_path / "missing-colmap"))

    with pytest.raises(ReconstructionError) as excinfo:
        run_colmap(images, workspace, out_mesh, config=config)

    assert "colmap" in str(excinfo.value).lower()


def test_invalid_output_suffix_rejected_before_running(tmp_path: Path) -> None:
    images = _photo_set(tmp_path)
    workspace = tmp_path / "workspace"
    out_mesh = tmp_path / "head.xyz"
    config = ColmapConfig(colmap_bin=str(tmp_path / "missing-colmap"))

    with pytest.raises(ReconstructionError) as excinfo:
        run_colmap(images, workspace, out_mesh, config=config)

    message = str(excinfo.value).lower()
    assert "format" in message or "suffix" in message
    assert "colmap" not in message


def test_too_few_images_without_force_raises(tmp_path: Path) -> None:
    images = _photo_set(tmp_path, count=3)
    workspace = tmp_path / "workspace"
    out_mesh = tmp_path / "head.ply"
    fake = _fake_colmap(tmp_path, workspace)

    with pytest.raises(ReconstructionError) as excinfo:
        run_colmap(
            images,
            workspace,
            out_mesh,
            config=ColmapConfig(colmap_bin=str(fake)),
        )

    assert "image" in str(excinfo.value).lower()


def test_run_colmap_with_fake_binary_exports_mesh(tmp_path: Path) -> None:
    images = _photo_set(tmp_path)
    workspace = tmp_path / "workspace"
    out_mesh = tmp_path / "head.obj"
    fake = _fake_colmap(tmp_path, workspace)

    result = run_colmap(
        images,
        workspace,
        out_mesh,
        config=ColmapConfig(colmap_bin=str(fake)),
    )

    assert (workspace / "sparse").is_dir()
    assert (workspace / "dense").is_dir()
    assert out_mesh.is_file()
    assert result.image_count == 24
    assert len(result.commands) == 7

    loaded = trimesh.load(str(out_mesh), force="mesh", process=False)
    assert len(loaded.vertices) == 3
    assert len(loaded.faces) == 1


def test_missing_mesher_output_raises(tmp_path: Path) -> None:
    images = _photo_set(tmp_path)
    workspace = tmp_path / "workspace"
    out_mesh = tmp_path / "head.ply"
    fake = _fake_colmap(tmp_path, workspace, write_mesh=False)

    with pytest.raises(ReconstructionError) as excinfo:
        run_colmap(
            images,
            workspace,
            out_mesh,
            config=ColmapConfig(colmap_bin=str(fake)),
        )

    assert "mesh" in str(excinfo.value).lower()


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


def test_cli_reconstruct_dry_run(
    tmp_path: Path, project_root: Path, cli_env: dict[str, str]
) -> None:
    images = _photo_set(tmp_path)
    workspace = tmp_path / "workspace"
    out_mesh = tmp_path / "head.ply"

    completed = _run_cli(
        [
            "reconstruct",
            str(images),
            "--workspace",
            str(workspace),
            "--out",
            str(out_mesh),
            "--dry-run",
        ],
        project_root,
        cli_env,
    )

    output = completed.stdout + completed.stderr
    assert completed.returncode == 0, output
    for subcommand in COLMAP_SEQUENCE:
        assert subcommand in output, f"{subcommand} missing from CLI output:\n{output}"
    assert not workspace.exists()
    assert not out_mesh.exists()


def test_cli_dry_run_prints_low_image_warning(
    tmp_path: Path, project_root: Path, cli_env: dict[str, str]
) -> None:
    images = _photo_set(tmp_path, count=3)
    workspace = tmp_path / "workspace"
    out_mesh = tmp_path / "head.ply"

    completed = _run_cli(
        [
            "reconstruct",
            str(images),
            "--workspace",
            str(workspace),
            "--out",
            str(out_mesh),
            "--dry-run",
        ],
        project_root,
        cli_env,
    )

    output = completed.stdout + completed.stderr
    assert completed.returncode == 0, output
    assert "warning" in output.lower()
    assert "3 supported image" in output
