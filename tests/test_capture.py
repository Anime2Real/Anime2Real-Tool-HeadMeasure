"""Contract tests for ``headmeasure capture inspect`` / ``capture unpack``.

Everything here is synthetic: photos are placeholder bytes and archives are
built with the standard library, so no iOS device, real photo, or COLMAP
installation is required.
"""

from __future__ import annotations

import json
import stat
import struct
import zipfile
from pathlib import Path

import pytest

from headmeasure.capture import CaptureError, inspect_capture, unpack_capture

SESSION_ID = "20261130-093000"
PHOTOS = ("photo_0001.jpg", "photo_0002.jpg")
MIB = 1024 * 1024


def _manifest(
    files: tuple[str, ...] = PHOTOS, **overrides: object
) -> dict[str, object]:
    payload: dict[str, object] = {
        "schema_version": "1.0",
        "app_version": "0.1.0",
        "created_at": "2026-11-30T09:30:00Z",
        "mode": "assistant",
        "photo_count": len(files),
        "min_required": 36,
        "recommended": 44,
        "device_model": "iPhone17,1",
        "notes": "",
        "files": list(files),
    }
    payload.update(overrides)
    return payload


def _photo_bytes(name: str) -> bytes:
    return b"synthetic-jpeg:" + name.encode("utf-8")


def _write_directory(
    root: Path,
    manifest: dict[str, object] | None,
    photos: tuple[str, ...] = PHOTOS,
    extra: dict[str, bytes] | None = None,
) -> Path:
    root.mkdir(parents=True, exist_ok=True)
    for name in photos:
        (root / name).write_bytes(_photo_bytes(name))
    if manifest is not None:
        (root / "manifest.json").write_text(
            json.dumps(manifest), encoding="utf-8"
        )
    for name, data in (extra or {}).items():
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
    return root


def _write_zip(path: Path, entries: dict[str, bytes]) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(path, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for name, data in entries.items():
            archive.writestr(name, data)
    return path


def _zip_entries(
    prefix: str,
    manifest: dict[str, object] | None,
    photos: tuple[str, ...] = PHOTOS,
    extra: dict[str, bytes] | None = None,
) -> dict[str, bytes]:
    base = f"{prefix}/" if prefix else ""
    entries: dict[str, bytes] = {}
    if manifest is not None:
        entries[f"{base}manifest.json"] = json.dumps(manifest).encode("utf-8")
    for name in photos:
        entries[f"{base}{name}"] = _photo_bytes(name)
    entries.update(extra or {})
    return entries


def _zip_capture(
    path: Path,
    *,
    prefix: str = "",
    manifest: dict[str, object] | None = None,
    photos: tuple[str, ...] = PHOTOS,
    extra: dict[str, bytes] | None = None,
) -> Path:
    return _write_zip(path, _zip_entries(prefix, manifest, photos, extra))


def _nested_directory_capture(
    tmp_path: Path, manifest: dict[str, object] | None
) -> tuple[Path, Path]:
    root = tmp_path / "export"
    session = root / "Captures" / SESSION_ID
    _write_directory(session, manifest)
    return root, session


def _warning_text(warnings: list[str]) -> str:
    return " ".join(str(warning) for warning in warnings).lower()


def _assert_manifest(manifest: object) -> None:
    assert manifest is not None
    assert manifest.schema_version == "1.0"  # type: ignore[attr-defined]
    assert manifest.mode == "assistant"  # type: ignore[attr-defined]
    assert manifest.photo_count == len(PHOTOS)  # type: ignore[attr-defined]
    assert manifest.min_required == 36  # type: ignore[attr-defined]
    assert manifest.recommended == 44  # type: ignore[attr-defined]
    assert manifest.device_model == "iPhone17,1"  # type: ignore[attr-defined]
    assert list(manifest.files) == list(PHOTOS)  # type: ignore[attr-defined]


def _assert_photos(directory: Path) -> None:
    for name in PHOTOS:
        photo = directory / name
        assert photo.is_file(), f"missing extracted photo: {photo}"
        assert photo.read_bytes() == _photo_bytes(name)


def _write_size_patched_zip(path: Path, names: list[str], sizes: list[int]) -> Path:
    """Write tiny entries, then lie about their uncompressed size.

    The limit checks in the contract concern the declared decompressed size, so
    patching the central directory keeps the test small while still exercising
    the guard (a real 4 GiB fixture would be absurd).
    """
    with zipfile.ZipFile(path, "w", compression=zipfile.ZIP_STORED) as archive:
        for name in names:
            archive.writestr(name, b"x")

    data = bytearray(path.read_bytes())
    signature = b"PK\x01\x02"
    cursor = 0
    for size in sizes:
        cursor = data.find(signature, cursor)
        assert cursor != -1, "central directory entry not found"
        # Central file header: uncompressed size lives at offset 24.
        struct.pack_into("<I", data, cursor + 24, size)
        cursor += 4
    path.write_bytes(bytes(data))
    return path


# ---------------------------------------------------------------------------
# inspect: zip and directory layouts
# ---------------------------------------------------------------------------


def test_inspect_zip_manifest_at_root(tmp_path: Path) -> None:
    archive = _zip_capture(tmp_path / "root.zip", manifest=_manifest())

    inspection = inspect_capture(archive)

    assert inspection.kind == "zip"
    assert Path(str(inspection.source)).resolve() == archive.resolve()
    assert inspection.session_prefix == ""
    assert inspection.image_count == len(PHOTOS)
    assert isinstance(inspection.warnings, list)
    _assert_manifest(inspection.manifest)


def test_inspect_zip_manifest_under_captures(tmp_path: Path) -> None:
    archive = _zip_capture(
        tmp_path / f"{SESSION_ID}.zip",
        prefix=f"Captures/{SESSION_ID}",
        manifest=_manifest(),
    )

    inspection = inspect_capture(archive)

    assert inspection.kind == "zip"
    assert inspection.session_prefix == f"Captures/{SESSION_ID}"
    assert inspection.image_count == len(PHOTOS)
    _assert_manifest(inspection.manifest)


def test_inspect_accepts_string_path(tmp_path: Path) -> None:
    archive = _zip_capture(tmp_path / "root.zip", manifest=_manifest())

    inspection = inspect_capture(str(archive))

    assert inspection.kind == "zip"
    assert inspection.image_count == len(PHOTOS)


def test_inspect_directory_manifest_at_root(tmp_path: Path) -> None:
    session = _write_directory(tmp_path / SESSION_ID, _manifest())

    inspection = inspect_capture(session)

    assert inspection.kind == "directory"
    assert Path(str(inspection.source)).resolve() == session.resolve()
    assert inspection.session_prefix == ""
    assert inspection.image_count == len(PHOTOS)
    _assert_manifest(inspection.manifest)


def test_inspect_parent_directory_with_captures_session(tmp_path: Path) -> None:
    root, _session = _nested_directory_capture(tmp_path, _manifest())

    inspection = inspect_capture(root)

    assert inspection.kind == "directory"
    assert inspection.session_prefix == f"Captures/{SESSION_ID}"
    assert inspection.image_count == len(PHOTOS)
    _assert_manifest(inspection.manifest)


# ---------------------------------------------------------------------------
# unpack: zip and directory layouts
# ---------------------------------------------------------------------------


def test_unpack_zip_manifest_at_root(tmp_path: Path) -> None:
    archive = _zip_capture(tmp_path / "root.zip", manifest=_manifest())
    destination = tmp_path / "unpacked"

    bundle = unpack_capture(archive, destination)

    assert bundle.images_dir.resolve() == destination.resolve()
    assert (destination / "manifest.json").is_file()
    _assert_photos(destination)
    _assert_manifest(bundle.manifest)


def test_unpack_zip_manifest_under_captures(tmp_path: Path) -> None:
    archive = _zip_capture(
        tmp_path / f"{SESSION_ID}.zip",
        prefix=f"Captures/{SESSION_ID}",
        manifest=_manifest(),
    )
    destination = tmp_path / "unpacked"

    bundle = unpack_capture(archive, destination)

    images_dir = destination / "Captures" / SESSION_ID
    assert bundle.images_dir.resolve() == images_dir.resolve()
    assert (images_dir / "manifest.json").is_file()
    _assert_photos(images_dir)
    _assert_manifest(bundle.manifest)


def test_unpack_directory_returns_it_without_copying(tmp_path: Path) -> None:
    session = _write_directory(tmp_path / SESSION_ID, _manifest())
    destination = tmp_path / "unused"
    destination.mkdir()
    (destination / "keep.txt").write_text("keep", encoding="utf-8")

    bundle = unpack_capture(session, destination)

    assert bundle.images_dir.resolve() == session.resolve()
    _assert_photos(bundle.images_dir)
    assert (destination / "keep.txt").read_text(encoding="utf-8") == "keep"
    assert sorted(path.name for path in session.iterdir()) == sorted(
        ["manifest.json", *PHOTOS]
    )


def test_unpack_directory_without_manifest_returns_it(tmp_path: Path) -> None:
    session = _write_directory(tmp_path / "legacy", None)
    destination = tmp_path / "unused"

    bundle = unpack_capture(session, destination)

    assert bundle.manifest is None
    assert bundle.images_dir.resolve() == session.resolve()
    _assert_photos(bundle.images_dir)
    assert not destination.exists()


def test_unpack_zip_ignores_unlisted_entries(tmp_path: Path) -> None:
    archive = _zip_capture(
        tmp_path / f"{SESSION_ID}.zip",
        prefix=f"Captures/{SESSION_ID}",
        manifest=_manifest(),
        extra={
            f"Captures/{SESSION_ID}/readme.txt": b"not a photo",
            f"Captures/{SESSION_ID}/preview.gif": b"GIF89a",
        },
    )
    destination = tmp_path / "unpacked"

    inspection = inspect_capture(archive)
    assert inspection.image_count == len(PHOTOS)

    bundle = unpack_capture(archive, destination)

    images_dir = destination / "Captures" / SESSION_ID
    _assert_photos(images_dir)
    assert not (images_dir / "readme.txt").exists()
    assert not (images_dir / "preview.gif").exists()
    assert bundle.warnings, "ignored zip entries must produce a warning"


# ---------------------------------------------------------------------------
# legacy archives without manifest.json
# ---------------------------------------------------------------------------


def test_inspect_directory_without_manifest_warns(tmp_path: Path) -> None:
    session = _write_directory(
        tmp_path / "legacy",
        None,
        extra={"notes.txt": b"ignore me", "preview.gif": b"GIF89a"},
    )

    inspection = inspect_capture(session)

    assert inspection.kind == "directory"
    assert inspection.manifest is None
    assert inspection.image_count == len(PHOTOS)
    text = _warning_text(inspection.warnings)
    assert "manifest" in text or "清单" in text


def test_inspect_zip_without_manifest_warns(tmp_path: Path) -> None:
    archive = _zip_capture(
        tmp_path / "legacy.zip",
        manifest=None,
        extra={"notes.txt": b"ignore me"},
    )

    inspection = inspect_capture(archive)

    assert inspection.kind == "zip"
    assert inspection.manifest is None
    assert inspection.image_count == len(PHOTOS)
    text = _warning_text(inspection.warnings)
    assert "manifest" in text or "清单" in text


def test_unpack_zip_without_manifest_extracts_images(tmp_path: Path) -> None:
    archive = _zip_capture(
        tmp_path / "legacy.zip",
        manifest=None,
        extra={"notes.txt": b"ignore me"},
    )
    destination = tmp_path / "unpacked"

    bundle = unpack_capture(archive, destination)

    assert bundle.manifest is None
    for name in PHOTOS:
        assert (bundle.images_dir / name).is_file()
    assert not (destination / "notes.txt").exists()
    assert bundle.warnings


# ---------------------------------------------------------------------------
# manifest validation
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "missing",
    [
        "schema_version",
        "mode",
        "photo_count",
        "min_required",
        "recommended",
        "files",
    ],
)
def test_manifest_missing_required_field_raises(
    tmp_path: Path, missing: str
) -> None:
    manifest = _manifest()
    del manifest[missing]
    session = _write_directory(tmp_path / "session", manifest)

    with pytest.raises(CaptureError):
        inspect_capture(session)


def test_manifest_invalid_json_raises(tmp_path: Path) -> None:
    session = tmp_path / "session"
    session.mkdir()
    (session / "manifest.json").write_text("{not json", encoding="utf-8")

    with pytest.raises(CaptureError):
        inspect_capture(session)


@pytest.mark.parametrize("schema_version", ["2.0", 1.0, None])
def test_manifest_schema_version_mismatch_raises(
    tmp_path: Path, schema_version: object
) -> None:
    session = _write_directory(
        tmp_path / "session", _manifest(schema_version=schema_version)
    )

    with pytest.raises(CaptureError):
        inspect_capture(session)


@pytest.mark.parametrize("mode", ["panorama", "Assistant", "", None])
def test_manifest_invalid_mode_raises(tmp_path: Path, mode: object) -> None:
    session = _write_directory(tmp_path / "session", _manifest(mode=mode))

    with pytest.raises(CaptureError):
        inspect_capture(session)


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("photo_count", -1),
        ("photo_count", "2"),
        ("min_required", 0),
        ("min_required", -36),
        ("recommended", 0),
        ("recommended", 44.5),
    ],
)
def test_manifest_non_positive_or_non_integer_counts_raise(
    tmp_path: Path, field: str, value: object
) -> None:
    session = _write_directory(
        tmp_path / "session", _manifest(**{field: value})
    )

    with pytest.raises(CaptureError):
        inspect_capture(session)


def test_manifest_photo_count_must_match_files(tmp_path: Path) -> None:
    session = _write_directory(
        tmp_path / "session", _manifest(photo_count=len(PHOTOS) + 1)
    )

    with pytest.raises(CaptureError):
        inspect_capture(session)


def test_manifest_files_must_be_a_list(tmp_path: Path) -> None:
    manifest = _manifest()
    manifest["files"] = "photo_0001.jpg"
    session = _write_directory(tmp_path / "session", manifest)

    with pytest.raises(CaptureError):
        inspect_capture(session)


def test_manifest_files_items_must_be_strings(tmp_path: Path) -> None:
    manifest = _manifest()
    manifest["files"] = ["photo_0001.jpg", 123]
    session = _write_directory(tmp_path / "session", manifest)

    with pytest.raises(CaptureError):
        inspect_capture(session)


@pytest.mark.parametrize(
    "bad_name",
    [
        "/absolute/photo_0001.jpg",
        "../photo_0001.jpg",
        "nested/photo_0001.jpg",
        "nested\\photo_0001.jpg",
        "C:/photo_0001.jpg",
        "C:\\photo_0001.jpg",
        "",
    ],
)
def test_manifest_rejects_non_plain_filenames(
    tmp_path: Path, bad_name: str
) -> None:
    manifest = _manifest(files=(bad_name,))
    session = _write_directory(tmp_path / "session", manifest, photos=())

    with pytest.raises(CaptureError):
        inspect_capture(session)


def test_manifest_rejects_unknown_extension(tmp_path: Path) -> None:
    name = "photo_0001.gif"
    manifest = _manifest(files=(name,))
    session = _write_directory(tmp_path / "session", manifest, photos=(name,))

    with pytest.raises(CaptureError):
        inspect_capture(session)


def test_manifest_rejects_duplicate_filenames(tmp_path: Path) -> None:
    manifest = _manifest(files=("photo_0001.jpg", "photo_0001.jpg"))
    session = _write_directory(
        tmp_path / "session", manifest, photos=("photo_0001.jpg",)
    )

    with pytest.raises(CaptureError):
        inspect_capture(session)


def test_manifest_allows_zero_photos(tmp_path: Path) -> None:
    manifest = _manifest(files=())
    session = _write_directory(tmp_path / "session", manifest, photos=())

    inspection = inspect_capture(session)

    assert inspection.image_count == 0
    assert inspection.manifest is not None
    assert inspection.manifest.photo_count == 0
    assert list(inspection.manifest.files) == []


def test_manifest_long_notes_warns_without_rejecting(tmp_path: Path) -> None:
    session = _write_directory(
        tmp_path / "session", _manifest(notes="x" * 201)
    )

    inspection = inspect_capture(session)

    assert inspection.manifest is not None
    text = _warning_text(inspection.warnings)
    assert any(marker in text for marker in ("note", "备注", "200")), text


def test_manifest_unparseable_created_at_warns_without_rejecting(
    tmp_path: Path,
) -> None:
    session = _write_directory(
        tmp_path / "session", _manifest(created_at="not-a-timestamp")
    )

    inspection = inspect_capture(session)

    assert inspection.manifest is not None
    text = _warning_text(inspection.warnings)
    assert any(
        marker in text
        for marker in ("created_at", "created", "date", "time", "时间")
    ), text


def test_manifest_unknown_field_warns_without_rejecting(tmp_path: Path) -> None:
    manifest = _manifest()
    manifest["future_field"] = {"added_in": "2.0"}
    session = _write_directory(tmp_path / "session", manifest)

    inspection = inspect_capture(session)

    assert inspection.manifest is not None
    text = _warning_text(inspection.warnings)
    assert any(
        marker in text for marker in ("future_field", "unknown", "未知")
    ), text


# ---------------------------------------------------------------------------
# manifest files versus actual archive content
# ---------------------------------------------------------------------------


def test_directory_manifest_missing_photo_raises(tmp_path: Path) -> None:
    session = _write_directory(
        tmp_path / "session", _manifest(), photos=("photo_0001.jpg",)
    )

    with pytest.raises(CaptureError):
        inspect_capture(session)


def test_directory_extra_photo_not_in_manifest_raises(tmp_path: Path) -> None:
    # docs/capture-archive-spec.md §3: manifest files must match the actual
    # session content; an unlisted photo is a mismatch, not just a warning.
    session = _write_directory(
        tmp_path / "session",
        _manifest(),
        photos=(*PHOTOS, "photo_0003.jpg"),
    )

    with pytest.raises(CaptureError):
        inspect_capture(session)


def test_zip_rejects_duplicate_normalized_entry_names(tmp_path: Path) -> None:
    archive = tmp_path / "duplicate.zip"
    manifest = _manifest()
    with zipfile.ZipFile(archive, "w", compression=zipfile.ZIP_DEFLATED) as handle:
        handle.writestr("manifest.json", json.dumps(manifest))
        handle.writestr("photo_0001.jpg", b"first")
        handle.writestr("./photo_0001.jpg", b"second")

    with pytest.raises(CaptureError):
        inspect_capture(archive)


def test_zip_manifest_missing_photo_raises(tmp_path: Path) -> None:
    archive = _write_zip(
        tmp_path / "session.zip",
        _zip_entries(
            f"Captures/{SESSION_ID}",
            _manifest(),
            photos=("photo_0001.jpg",),
        ),
    )

    with pytest.raises(CaptureError):
        inspect_capture(archive)


def test_zip_manifest_extra_photo_raises(tmp_path: Path) -> None:
    archive = _write_zip(
        tmp_path / "session.zip",
        _zip_entries(
            f"Captures/{SESSION_ID}",
            _manifest(),
            photos=(*PHOTOS, "photo_0003.jpg"),
        ),
    )

    with pytest.raises(CaptureError):
        inspect_capture(archive)


def test_unpack_rejects_invalid_manifest(tmp_path: Path) -> None:
    archive = _zip_capture(
        tmp_path / "session.zip",
        prefix=f"Captures/{SESSION_ID}",
        manifest=_manifest(mode="panorama"),
    )

    with pytest.raises(CaptureError):
        unpack_capture(archive, tmp_path / "unpacked")


# ---------------------------------------------------------------------------
# destination handling
# ---------------------------------------------------------------------------


def test_unpack_non_empty_destination_without_force_raises(
    tmp_path: Path,
) -> None:
    archive = _zip_capture(
        tmp_path / f"{SESSION_ID}.zip",
        prefix=f"Captures/{SESSION_ID}",
        manifest=_manifest(),
    )
    destination = tmp_path / "unpacked"
    destination.mkdir()
    (destination / "keep.txt").write_text("keep", encoding="utf-8")

    with pytest.raises(CaptureError):
        unpack_capture(archive, destination)

    assert (destination / "keep.txt").read_text(encoding="utf-8") == "keep"
    assert not (destination / "Captures").exists()


def test_unpack_force_overwrites_same_names_and_keeps_others(
    tmp_path: Path,
) -> None:
    archive = _zip_capture(
        tmp_path / f"{SESSION_ID}.zip",
        prefix=f"Captures/{SESSION_ID}",
        manifest=_manifest(),
    )
    destination = tmp_path / "unpacked"
    images_dir = destination / "Captures" / SESSION_ID
    images_dir.mkdir(parents=True)
    (images_dir / "photo_0001.jpg").write_bytes(b"stale")
    (destination / "keep.txt").write_text("keep", encoding="utf-8")

    bundle = unpack_capture(archive, destination, force=True)

    assert bundle.images_dir.resolve() == images_dir.resolve()
    _assert_photos(images_dir)
    assert (destination / "keep.txt").read_text(encoding="utf-8") == "keep"


# ---------------------------------------------------------------------------
# zip safety
# ---------------------------------------------------------------------------


def test_unpack_rejects_path_traversal_entry(tmp_path: Path) -> None:
    archive = _write_zip(tmp_path / "evil.zip", {"../evil.jpg": b"jpeg"})
    destination = tmp_path / "unpacked"

    with pytest.raises(CaptureError):
        unpack_capture(archive, destination)

    assert not (tmp_path / "evil.jpg").exists()


def test_unpack_rejects_absolute_entry(tmp_path: Path) -> None:
    outside = tmp_path / "absolute_evil.jpg"
    archive = _write_zip(tmp_path / "evil.zip", {str(outside): b"jpeg"})

    with pytest.raises(CaptureError):
        unpack_capture(archive, tmp_path / "unpacked")

    assert not outside.exists()


def test_unpack_rejects_backslash_entry(tmp_path: Path) -> None:
    archive = _write_zip(
        tmp_path / "evil.zip",
        {f"Captures\\{SESSION_ID}\\photo_0001.jpg": b"jpeg"},
    )

    with pytest.raises(CaptureError):
        unpack_capture(archive, tmp_path / "unpacked")


def test_unpack_rejects_symlink_entry(tmp_path: Path) -> None:
    archive = tmp_path / "symlink.zip"
    info = zipfile.ZipInfo(f"Captures/{SESSION_ID}/photo_0001.jpg")
    info.create_system = 3
    info.external_attr = (stat.S_IFLNK | 0o777) << 16
    with zipfile.ZipFile(archive, "w") as handle:
        handle.writestr(info, "../outside.jpg")

    with pytest.raises(CaptureError):
        unpack_capture(archive, tmp_path / "unpacked")

    assert not (tmp_path / "outside.jpg").exists()


def test_unpack_rejects_single_file_over_limit(tmp_path: Path) -> None:
    archive = _write_size_patched_zip(
        tmp_path / "large.zip", ["photo_0001.jpg"], [200 * MIB + 1]
    )

    with pytest.raises(CaptureError):
        unpack_capture(archive, tmp_path / "unpacked")


def test_unpack_rejects_total_size_over_limit(tmp_path: Path) -> None:
    names = [f"photo_{index:04d}.jpg" for index in range(1, 22)]
    archive = _write_size_patched_zip(
        tmp_path / "large.zip", names, [200 * MIB] * len(names)
    )

    with pytest.raises(CaptureError):
        unpack_capture(archive, tmp_path / "unpacked")


def test_unpack_rejects_too_many_entries(tmp_path: Path) -> None:
    names = [f"photo_{index:04d}.jpg" for index in range(1, 5002)]
    archive = _write_size_patched_zip(
        tmp_path / "many.zip", names, [1] * len(names)
    )

    with pytest.raises(CaptureError):
        unpack_capture(archive, tmp_path / "unpacked")


# ---------------------------------------------------------------------------
# invalid inputs
# ---------------------------------------------------------------------------


def test_missing_input_raises(tmp_path: Path) -> None:
    with pytest.raises(CaptureError):
        inspect_capture(tmp_path / "missing.zip")


def test_empty_legacy_directory_raises(tmp_path: Path) -> None:
    directory = tmp_path / "empty"
    directory.mkdir()

    with pytest.raises(CaptureError):
        inspect_capture(directory)


def test_empty_legacy_zip_raises(tmp_path: Path) -> None:
    archive = tmp_path / "empty.zip"
    with zipfile.ZipFile(archive, "w"):
        pass

    with pytest.raises(CaptureError):
        inspect_capture(archive)


def test_empty_input_raises() -> None:
    with pytest.raises(CaptureError):
        inspect_capture("")


def test_non_zip_file_raises(tmp_path: Path) -> None:
    path = tmp_path / "notes.txt"
    path.write_text("not an archive", encoding="utf-8")

    with pytest.raises(CaptureError):
        inspect_capture(path)


def test_corrupt_zip_raises(tmp_path: Path) -> None:
    path = tmp_path / "broken.zip"
    path.write_bytes(b"this is not a zip archive")

    with pytest.raises(CaptureError):
        inspect_capture(path)
