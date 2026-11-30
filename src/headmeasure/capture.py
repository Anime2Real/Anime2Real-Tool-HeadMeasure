"""Capture archive inspection and safe extraction.

The archive contract is documented in ``docs/capture-archive-spec.md``.  A
capture is either the zip exported by the iOS photo capture screen or an
already unpacked session directory.  Both normally contain ``manifest.json``
next to the photos listed in it; legacy photo directories and zips without a
manifest are accepted with a warning.
"""

from __future__ import annotations

import json
import os
import re
import stat
import tempfile
import zipfile
import zlib
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path, PurePosixPath

from .io import HeadMeasureError
from .reconstruct import IMAGE_EXTENSIONS

CAPTURE_MANIFEST_NAME = "manifest.json"
CAPTURES_DIRECTORY = "Captures"
MANIFEST_SCHEMA_VERSION = "1.0"
SUPPORTED_MODES: tuple[str, ...] = ("assistant", "turntable")
MAX_NOTES_LENGTH = 200
MAX_ZIP_ENTRIES = 5000
MAX_ZIP_FILE_BYTES = 200 * 1024 * 1024
MAX_ZIP_TOTAL_BYTES = 4 * 1024 * 1024 * 1024
_MAX_COPY_CHUNK_BYTES = 1024 * 1024
_WINDOWS_DRIVE_RE = re.compile(r"^[A-Za-z]:")
_MANIFEST_REQUIRED_FIELDS: tuple[str, ...] = (
    "schema_version",
    "app_version",
    "created_at",
    "mode",
    "photo_count",
    "min_required",
    "recommended",
    "device_model",
    "files",
)
_MANIFEST_KNOWN_FIELDS = frozenset((*_MANIFEST_REQUIRED_FIELDS, "notes"))


class CaptureError(HeadMeasureError):
    """Raised when a capture archive or manifest is invalid."""


@dataclass(frozen=True)
class CaptureManifest:
    """Validated contents of a capture session ``manifest.json``."""

    schema_version: str
    app_version: str
    created_at: str
    mode: str
    photo_count: int
    min_required: int
    recommended: int
    device_model: str
    files: list[str]
    notes: str = ""
    warnings: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class CaptureInspection:
    """What ``inspect_capture`` found in a zip or session directory."""

    source: Path
    kind: str
    manifest: CaptureManifest | None
    session_prefix: str
    image_count: int
    warnings: list[str]


@dataclass(frozen=True)
class CaptureBundle:
    """The usable photo directory produced by ``unpack_capture``."""

    root: Path
    images_dir: Path
    manifest: CaptureManifest | None
    warnings: list[str]


@dataclass(frozen=True)
class _ZipEntry:
    info: zipfile.ZipInfo
    name: str
    is_directory: bool


def _manifest_mapping(
    payload: object, source: Path | str
) -> dict[str, object]:
    if not isinstance(payload, dict):
        raise CaptureError(f"{source}: manifest must be a JSON object")
    return payload


def _manifest_string(
    payload: dict[str, object], key: str, source: Path | str
) -> str:
    value = payload[key]
    if not isinstance(value, str):
        raise CaptureError(
            f"{source}: manifest field {key!r} must be a string"
        )
    return value


def _manifest_int(
    payload: dict[str, object],
    key: str,
    source: Path | str,
    minimum: int,
) -> int:
    value = payload[key]
    if isinstance(value, bool) or not isinstance(value, int):
        raise CaptureError(
            f"{source}: manifest field {key!r} must be an integer"
        )
    if value < minimum:
        raise CaptureError(
            f"{source}: manifest field {key!r} must be at least {minimum}"
        )
    return value


def _validate_manifest_file_name(name: object, source: Path | str) -> str:
    if not isinstance(name, str):
        raise CaptureError(
            f"{source}: manifest field 'files' must contain only strings"
        )
    if not name:
        raise CaptureError(f"{source}: manifest contains an empty file name")
    if "\x00" in name:
        raise CaptureError(
            f"{source}: manifest file name contains a NUL byte: {name!r}"
        )
    if (
        name.startswith("/")
        or PurePosixPath(name).is_absolute()
        or _WINDOWS_DRIVE_RE.match(name)
    ):
        raise CaptureError(
            f"{source}: manifest file name must be relative: {name!r}"
        )
    if "/" in name or "\\" in name:
        raise CaptureError(
            f"{source}: manifest file name must be a plain file name: {name!r}"
        )
    if ".." in name:
        raise CaptureError(
            f"{source}: manifest file name must not contain '..': {name!r}"
        )
    suffix = PurePosixPath(name).suffix.lower()
    if suffix not in IMAGE_EXTENSIONS:
        supported = ", ".join(IMAGE_EXTENSIONS)
        raise CaptureError(
            f"{source}: unsupported image extension {suffix!r} for {name!r}; "
            f"expected one of {supported}"
        )
    return name


def _valid_created_at(value: str) -> bool:
    text = value.strip()
    if text[-1:] in ("Z", "z"):
        text = text[:-1] + "+00:00"
    try:
        datetime.fromisoformat(text)
    except ValueError:
        return False
    return True


def _parse_manifest(
    payload: object, source: Path | str
) -> CaptureManifest:
    data = _manifest_mapping(payload, source)
    missing = [
        name for name in _MANIFEST_REQUIRED_FIELDS if name not in data
    ]
    if missing:
        raise CaptureError(
            f"{source}: manifest is missing required field(s): "
            f"{', '.join(missing)}"
        )

    schema_version = _manifest_string(data, "schema_version", source)
    if schema_version != MANIFEST_SCHEMA_VERSION:
        raise CaptureError(
            f"{source}: unsupported manifest schema_version "
            f"{schema_version!r}; expected {MANIFEST_SCHEMA_VERSION!r}"
        )

    mode = _manifest_string(data, "mode", source)
    if mode not in SUPPORTED_MODES:
        supported = ", ".join(SUPPORTED_MODES)
        raise CaptureError(
            f"{source}: unsupported capture mode {mode!r}; "
            f"expected one of {supported}"
        )

    photo_count = _manifest_int(data, "photo_count", source, 0)
    min_required = _manifest_int(data, "min_required", source, 1)
    recommended = _manifest_int(data, "recommended", source, 1)

    raw_files = data["files"]
    if not isinstance(raw_files, list):
        raise CaptureError(
            f"{source}: manifest field 'files' must be an array"
        )
    files: list[str] = []
    seen: set[str] = set()
    for item in raw_files:
        name = _validate_manifest_file_name(item, source)
        if name in seen:
            raise CaptureError(
                f"{source}: manifest lists duplicate file name {name!r}"
            )
        seen.add(name)
        files.append(name)
    if photo_count != len(files):
        raise CaptureError(
            f"{source}: manifest photo_count is {photo_count} but 'files' "
            f"lists {len(files)} item(s)"
        )

    notes_value = data.get("notes", "")
    if not isinstance(notes_value, str):
        raise CaptureError(
            f"{source}: manifest field 'notes' must be a string"
        )

    warnings: list[str] = []
    if len(notes_value) > MAX_NOTES_LENGTH:
        warnings.append(
            f"manifest notes is {len(notes_value)} characters; the capture "
            f"page limits it to {MAX_NOTES_LENGTH}"
        )
    created_at = _manifest_string(data, "created_at", source)
    if not _valid_created_at(created_at):
        warnings.append(
            "manifest created_at is not a valid ISO 8601 timestamp: "
            f"{created_at!r}"
        )
    unknown = sorted(
        str(key) for key in data if key not in _MANIFEST_KNOWN_FIELDS
    )
    if unknown:
        warnings.append(
            "manifest has unknown field(s) that will be ignored: "
            f"{', '.join(unknown)}"
        )

    return CaptureManifest(
        schema_version=schema_version,
        app_version=_manifest_string(data, "app_version", source),
        created_at=created_at,
        mode=mode,
        photo_count=photo_count,
        min_required=min_required,
        recommended=recommended,
        device_model=_manifest_string(data, "device_model", source),
        files=files,
        notes=notes_value,
        warnings=warnings,
    )


def load_capture_manifest(path: str | Path) -> CaptureManifest:
    """Load and validate a capture ``manifest.json`` from disk."""
    manifest_path = Path(path)
    if not manifest_path.is_file():
        raise CaptureError(f"manifest file not found: {manifest_path}")
    try:
        text = manifest_path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        raise CaptureError(
            f"failed to read manifest {manifest_path}: {exc}"
        ) from exc
    try:
        payload = json.loads(text)
    except json.JSONDecodeError as exc:
        raise CaptureError(
            f"invalid JSON in manifest {manifest_path}: {exc}"
        ) from exc
    return _parse_manifest(payload, manifest_path)


def _collect_directory_images(directory: Path) -> list[Path]:
    if not directory.is_dir():
        return []
    return sorted(
        path
        for path in directory.rglob("*")
        if path.is_file() and path.suffix.lower() in IMAGE_EXTENSIONS
    )


def _is_supported_image(name: str) -> bool:
    return PurePosixPath(name).suffix.lower() in IMAGE_EXTENSIONS


def _join_prefix(prefix: str, name: str) -> str:
    return f"{prefix}/{name}" if prefix else name


def _unlisted_images_error(
    listed: int, extra: int, location: Path | str
) -> CaptureError:
    return CaptureError(
        f"manifest lists {listed} photo(s) but {extra} unlisted supported "
        f"image(s) were found under {location}; the manifest does not match "
        "the session content"
    )


def _discover_directory_manifest(
    root: Path,
) -> tuple[Path | None, str]:
    root_manifest = root / CAPTURE_MANIFEST_NAME
    if root_manifest.exists():
        if not root_manifest.is_file():
            raise CaptureError(
                f"manifest path is not a file: {root_manifest}"
            )
        return root_manifest, ""

    captures = root / CAPTURES_DIRECTORY
    if not captures.is_dir():
        return None, ""

    candidates: list[tuple[Path, str]] = []
    try:
        children = sorted(captures.iterdir())
    except OSError as exc:
        raise CaptureError(
            f"failed to read capture directory {captures}: {exc}"
        ) from exc
    for child in children:
        if not child.is_dir():
            continue
        candidate = child / CAPTURE_MANIFEST_NAME
        if candidate.is_file():
            candidates.append(
                (candidate, f"{CAPTURES_DIRECTORY}/{child.name}")
            )

    if not candidates:
        return None, ""
    if len(candidates) > 1:
        names = ", ".join(prefix for _, prefix in candidates)
        raise CaptureError(
            f"multiple capture manifests found under {root}: {names}; "
            "pass a single session directory"
        )
    return candidates[0]


def _inspect_directory(root: Path) -> CaptureInspection:
    manifest_path, prefix = _discover_directory_manifest(root)
    warnings: list[str] = []
    if manifest_path is None:
        warnings.append(
            f"no manifest.json found in {root}; treating it as a legacy "
            "photo directory"
        )
        image_count = len(_collect_directory_images(root))
        if image_count == 0:
            raise CaptureError(
                f"no supported images found in {root}; pass a capture "
                "directory with photos or a zip archive"
            )
        return CaptureInspection(
            source=root,
            kind="directory",
            manifest=None,
            session_prefix="",
            image_count=image_count,
            warnings=warnings,
        )

    manifest = load_capture_manifest(manifest_path)
    warnings.extend(manifest.warnings)
    base = manifest_path.parent
    for name in manifest.files:
        if not (base / name).is_file():
            raise CaptureError(
                f"manifest lists {name!r} but the photo is missing from "
                f"{base}"
            )

    listed = set(manifest.files)
    extra = [
        path
        for path in _collect_directory_images(base)
        if path.relative_to(base).as_posix() not in listed
    ]
    if extra:
        raise _unlisted_images_error(len(manifest.files), len(extra), base)

    return CaptureInspection(
        source=root,
        kind="directory",
        manifest=manifest,
        session_prefix=prefix,
        image_count=len(manifest.files),
        warnings=warnings,
    )


def _normalize_zip_entry_name(
    name: object, source: Path | str
) -> str:
    if not isinstance(name, str) or not name:
        raise CaptureError(
            f"{source}: zip contains an entry with an empty name"
        )
    if "\x00" in name:
        raise CaptureError(
            f"{source}: zip entry name contains a NUL byte: {name!r}"
        )
    if "\\" in name:
        raise CaptureError(
            f"{source}: zip entry name contains a backslash: {name!r}"
        )
    if name.startswith("/") or _WINDOWS_DRIVE_RE.match(name):
        raise CaptureError(
            f"{source}: zip entry name must be relative: {name!r}"
        )

    raw = name
    while raw.endswith("/"):
        raw = raw[:-1]
    if not raw:
        raise CaptureError(
            f"{source}: zip contains an entry with an empty path"
        )

    parts: list[str] = []
    for part in PurePosixPath(raw).parts:
        if part == "..":
            raise CaptureError(
                f"{source}: zip entry escapes the archive root: {name!r}"
            )
        if part in ("", "."):
            continue
        parts.append(part)
    if not parts:
        raise CaptureError(
            f"{source}: zip contains an entry with an empty path"
        )
    return "/".join(parts)


def _validate_zip_entries(
    archive: zipfile.ZipFile, source: Path | str
) -> list[_ZipEntry]:
    infos = archive.infolist()
    if len(infos) > MAX_ZIP_ENTRIES:
        raise CaptureError(
            f"{source}: zip contains {len(infos)} entries; the limit is "
            f"{MAX_ZIP_ENTRIES}"
        )

    entries: list[_ZipEntry] = []
    total_bytes = 0
    seen_files: set[str] = set()
    for info in infos:
        name = _normalize_zip_entry_name(info.filename, source)
        mode = info.external_attr >> 16
        file_type = stat.S_IFMT(mode)
        if file_type == stat.S_IFLNK:
            raise CaptureError(
                f"{source}: zip entry is a symbolic link: {info.filename!r}"
            )
        is_directory = file_type == stat.S_IFDIR or info.is_dir()
        if file_type not in (0, stat.S_IFREG, stat.S_IFDIR):
            raise CaptureError(
                f"{source}: zip entry is not a regular file or directory: "
                f"{info.filename!r}"
            )
        if is_directory:
            entries.append(_ZipEntry(info, name, True))
            continue
        if name in seen_files:
            raise CaptureError(
                f"{source}: zip contains duplicate file entry: {name!r}"
            )
        seen_files.add(name)
        if info.file_size > MAX_ZIP_FILE_BYTES:
            raise CaptureError(
                f"{source}: zip entry exceeds the {MAX_ZIP_FILE_BYTES}-byte "
                f"limit: {info.filename!r}"
            )
        total_bytes += info.file_size
        if total_bytes > MAX_ZIP_TOTAL_BYTES:
            raise CaptureError(
                f"{source}: zip uncompressed size exceeds the "
                f"{MAX_ZIP_TOTAL_BYTES}-byte limit"
            )
        entries.append(_ZipEntry(info, name, False))
    return entries


def _open_zip(path: Path) -> zipfile.ZipFile:
    try:
        return zipfile.ZipFile(path, "r")
    except (OSError, zipfile.BadZipFile) as exc:
        raise CaptureError(
            f"cannot read zip archive {path}: {exc}"
        ) from exc


def _discover_zip_manifest(
    entries: list[_ZipEntry], source: Path | str
) -> tuple[_ZipEntry | None, str]:
    root_manifests = [
        entry
        for entry in entries
        if not entry.is_directory and entry.name == CAPTURE_MANIFEST_NAME
    ]
    if len(root_manifests) > 1:
        raise CaptureError(
            f"{source}: zip contains multiple root manifest.json entries"
        )
    if root_manifests:
        return root_manifests[0], ""

    candidates: list[tuple[_ZipEntry, str]] = []
    for entry in entries:
        if entry.is_directory:
            continue
        parts = PurePosixPath(entry.name).parts
        if (
            len(parts) == 3
            and parts[0] == CAPTURES_DIRECTORY
            and parts[2] == CAPTURE_MANIFEST_NAME
        ):
            candidates.append(
                (entry, f"{CAPTURES_DIRECTORY}/{parts[1]}")
            )
    if not candidates:
        return None, ""
    if len(candidates) > 1:
        names = ", ".join(prefix for _, prefix in candidates)
        raise CaptureError(
            f"{source}: zip contains multiple capture manifests: {names}; "
            "pass a single session archive"
        )
    return candidates[0]


def _read_zip_entry(
    archive: zipfile.ZipFile,
    entry: _ZipEntry,
    source: Path | str,
    limit: int,
) -> bytes:
    if entry.info.file_size > limit:
        raise CaptureError(
            f"{source}: zip entry exceeds the {limit}-byte limit: "
            f"{entry.name!r}"
        )
    try:
        with archive.open(entry.info, "r") as handle:
            data = handle.read(limit + 1)
    except (
        OSError,
        RuntimeError,
        EOFError,
        NotImplementedError,
        zipfile.BadZipFile,
        zlib.error,
    ) as exc:
        raise CaptureError(
            f"{source}: failed to read zip entry {entry.name!r}: {exc}"
        ) from exc
    if len(data) > limit:
        raise CaptureError(
            f"{source}: zip entry exceeds the {limit}-byte limit: "
            f"{entry.name!r}"
        )
    return data


def _load_zip_manifest(
    archive: zipfile.ZipFile,
    entry: _ZipEntry,
    source: Path | str,
) -> CaptureManifest:
    data = _read_zip_entry(
        archive, entry, source, MAX_ZIP_FILE_BYTES
    )
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise CaptureError(
            f"{source}: manifest {entry.name!r} is not valid UTF-8: {exc}"
        ) from exc
    try:
        payload = json.loads(text)
    except json.JSONDecodeError as exc:
        raise CaptureError(
            f"{source}: invalid JSON in manifest {entry.name!r}: {exc}"
        ) from exc
    return _parse_manifest(payload, f"{source}:{entry.name}")


def _inspect_zip(path: Path) -> CaptureInspection:
    with _open_zip(path) as archive:
        entries = _validate_zip_entries(archive, path)
        manifest_entry, prefix = _discover_zip_manifest(entries, path)
        warnings: list[str] = []

        if manifest_entry is None:
            warnings.append(
                f"no manifest.json found in {path}; treating it as a legacy "
                "photo archive"
            )
            image_count = sum(
                1
                for entry in entries
                if not entry.is_directory
                and _is_supported_image(entry.name)
            )
            if image_count == 0:
                raise CaptureError(
                    f"no supported images found in {path}; pass a capture "
                    "archive with photos or a manifest.json"
                )
            return CaptureInspection(
                source=path,
                kind="zip",
                manifest=None,
                session_prefix="",
                image_count=image_count,
                warnings=warnings,
            )

        manifest = _load_zip_manifest(archive, manifest_entry, path)
        warnings.extend(manifest.warnings)
        names = {
            entry.name for entry in entries if not entry.is_directory
        }
        listed_names = {
            _join_prefix(prefix, name) for name in manifest.files
        }
        for name in manifest.files:
            if _join_prefix(prefix, name) not in names:
                raise CaptureError(
                    f"manifest lists {name!r} but the photo is missing from "
                    f"{path}"
                )

        prefix_with_slash = f"{prefix}/" if prefix else ""
        extra = [
            entry
            for entry in entries
            if not entry.is_directory
            and entry.name not in listed_names
            and entry.name != manifest_entry.name
            and entry.name.startswith(prefix_with_slash)
            and _is_supported_image(entry.name)
        ]
        if extra:
            location = prefix if prefix else "the archive root"
            raise _unlisted_images_error(
                len(manifest.files), len(extra), location
            )

        return CaptureInspection(
            source=path,
            kind="zip",
            manifest=manifest,
            session_prefix=prefix,
            image_count=len(manifest.files),
            warnings=warnings,
        )


def _coerce_path(value: object, label: str) -> Path:
    try:
        raw = os.fspath(value)  # type: ignore[arg-type]
    except TypeError as exc:
        raise CaptureError(f"{label} must be a path") from exc
    if not isinstance(raw, str) or not raw.strip():
        raise CaptureError(f"{label} must not be empty")
    return Path(raw)


def inspect_capture(path: str | Path) -> CaptureInspection:
    """Inspect a capture zip or session directory without extracting it."""
    source = _coerce_path(path, "capture path")
    if not source.exists():
        raise CaptureError(f"capture path not found: {source}")
    if source.is_dir():
        return _inspect_directory(source)
    if source.is_file():
        if not zipfile.is_zipfile(source):
            raise CaptureError(
                f"capture path is neither a directory nor a zip archive: "
                f"{source}"
            )
        return _inspect_zip(source)
    raise CaptureError(
        f"capture path is neither a directory nor a zip archive: {source}"
    )


def _prepare_destination(destination: Path, force: bool) -> None:
    if destination.exists():
        if not destination.is_dir():
            raise CaptureError(
                f"destination is not a directory: {destination}"
            )
        try:
            non_empty = next(destination.iterdir(), None) is not None
        except OSError as exc:
            raise CaptureError(
                f"failed to read destination directory {destination}: {exc}"
            ) from exc
        if non_empty and not force:
            raise CaptureError(
                f"destination directory is not empty: {destination}; "
                "use --force to overwrite existing files"
            )
        return

    try:
        destination.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        raise CaptureError(
            f"failed to create destination directory {destination}: {exc}"
        ) from exc


def _select_zip_entries(
    entries: list[_ZipEntry],
    manifest: CaptureManifest | None,
    prefix: str,
) -> tuple[list[_ZipEntry], list[_ZipEntry]]:
    selected_names: set[str] = set()
    if manifest is not None:
        selected_names.add(_join_prefix(prefix, CAPTURE_MANIFEST_NAME))
        selected_names.update(
            _join_prefix(prefix, name) for name in manifest.files
        )
    else:
        selected_names.update(
            entry.name
            for entry in entries
            if not entry.is_directory
            and _is_supported_image(entry.name)
        )

    selected = [
        entry
        for entry in entries
        if not entry.is_directory and entry.name in selected_names
    ]
    ignored = [
        entry
        for entry in entries
        if not entry.is_directory and entry.name not in selected_names
    ]
    return selected, ignored


def _ignored_entries_warning(ignored: list[_ZipEntry]) -> str:
    names = ", ".join(entry.name for entry in ignored[:5])
    if len(ignored) > 5:
        names += f", and {len(ignored) - 5} more"
    return (
        f"ignored {len(ignored)} zip entry/entries not part of the capture: "
        f"{names}"
    )


def _extract_entry(
    archive: zipfile.ZipFile,
    entry: _ZipEntry,
    destination: Path,
    destination_root: Path,
    total_written: int,
) -> int:
    target = destination.joinpath(*entry.name.split("/"))
    try:
        resolved = target.resolve()
    except (OSError, RuntimeError) as exc:
        raise CaptureError(
            f"failed to resolve extraction target {target}: {exc}"
        ) from exc
    if (
        resolved != destination_root
        and destination_root not in resolved.parents
    ):
        raise CaptureError(
            f"zip entry would be written outside the destination: "
            f"{entry.name!r}"
        )
    if target.is_symlink():
        raise CaptureError(
            f"refusing to overwrite a symbolic link: {target}"
        )
    if target.exists() and not target.is_file():
        raise CaptureError(
            f"extraction target is not a regular file: {target}"
        )
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        raise CaptureError(
            f"failed to create directory {target.parent}: {exc}"
        ) from exc

    try:
        temp_handle = tempfile.NamedTemporaryFile(
            mode="wb",
            dir=str(target.parent),
            prefix=f".{target.name}.",
            suffix=".part",
            delete=False,
        )
    except OSError as exc:
        raise CaptureError(
            f"failed to create a temporary file in {target.parent}: {exc}"
        ) from exc
    temp_path = Path(temp_handle.name)

    try:
        written = 0
        with temp_handle:
            try:
                with archive.open(entry.info, "r") as source_file:
                    while True:
                        chunk = source_file.read(_MAX_COPY_CHUNK_BYTES)
                        if not chunk:
                            break
                        written += len(chunk)
                        if written > MAX_ZIP_FILE_BYTES:
                            raise CaptureError(
                                f"zip entry exceeds the "
                                f"{MAX_ZIP_FILE_BYTES}-byte limit: "
                                f"{entry.name!r}"
                            )
                        if total_written + written > MAX_ZIP_TOTAL_BYTES:
                            raise CaptureError(
                                "unpacked data exceeds the "
                                f"{MAX_ZIP_TOTAL_BYTES}-byte limit"
                            )
                        temp_handle.write(chunk)
            except CaptureError:
                raise
            except (
                OSError,
                RuntimeError,
                EOFError,
                NotImplementedError,
                zipfile.BadZipFile,
                zlib.error,
            ) as exc:
                raise CaptureError(
                    f"failed to extract zip entry {entry.name!r}: {exc}"
                ) from exc
        os.replace(temp_path, target)
    except BaseException:
        try:
            temp_path.unlink()
        except OSError:
            pass
        raise
    return written


def _verify_extracted(
    destination: Path,
    prefix: str,
    manifest: CaptureManifest | None,
    expected_image_count: int,
) -> None:
    if manifest is None:
        found = len(_collect_directory_images(destination))
        if found < expected_image_count:
            raise CaptureError(
                f"expected {expected_image_count} image(s) after unpacking, "
                f"found {found} in {destination}"
            )
        return

    base = (
        destination.joinpath(*prefix.split("/")) if prefix else destination
    )
    manifest_path = base / CAPTURE_MANIFEST_NAME
    if not manifest_path.is_file():
        raise CaptureError(
            f"unpacked manifest is missing: {manifest_path}"
        )
    extracted = load_capture_manifest(manifest_path)
    if (
        extracted.schema_version != manifest.schema_version
        or extracted.mode != manifest.mode
        or extracted.photo_count != manifest.photo_count
        or extracted.files != manifest.files
    ):
        raise CaptureError(
            f"unpacked manifest does not match the original archive: "
            f"{manifest_path}"
        )
    missing = [
        name for name in extracted.files if not (base / name).is_file()
    ]
    if missing:
        preview = ", ".join(missing[:5])
        raise CaptureError(
            f"unpacked capture is missing {len(missing)} photo(s): {preview}"
        )


def unpack_capture(
    path: str | Path,
    destination: str | Path | None = None,
    force: bool = False,
) -> CaptureBundle:
    """Validate a capture and return the directory that holds its photos.

    A session directory is used in place and *destination* is ignored.  A zip
    is safely extracted to *destination*; ``force=True`` allows overwriting
    files whose names already exist there but never deletes other files.
    """
    inspection = inspect_capture(path)
    if inspection.kind == "directory":
        root = inspection.source
        images_dir = (
            root.joinpath(*inspection.session_prefix.split("/"))
            if inspection.session_prefix
            else root
        )
        return CaptureBundle(
            root=root,
            images_dir=images_dir,
            manifest=inspection.manifest,
            warnings=list(inspection.warnings),
        )

    destination_path = _coerce_path(destination, "destination")
    _prepare_destination(destination_path, force)
    try:
        destination_root = destination_path.resolve()
    except (OSError, RuntimeError) as exc:
        raise CaptureError(
            f"failed to resolve destination directory "
            f"{destination_path}: {exc}"
        ) from exc
    warnings = list(inspection.warnings)

    with _open_zip(inspection.source) as archive:
        entries = _validate_zip_entries(archive, inspection.source)
        manifest_entry, prefix = _discover_zip_manifest(
            entries, inspection.source
        )
        if manifest_entry is None:
            if inspection.manifest is not None:
                raise CaptureError(
                    f"zip archive changed while unpacking: "
                    f"{inspection.source}"
                )
            manifest = None
        else:
            manifest = inspection.manifest
            if (
                manifest is None
                or prefix != inspection.session_prefix
            ):
                raise CaptureError(
                    f"zip archive changed while unpacking: "
                    f"{inspection.source}"
                )
            for name in manifest.files:
                if _join_prefix(prefix, name) not in {
                    entry.name for entry in entries
                }:
                    raise CaptureError(
                        f"manifest lists {name!r} but the photo is missing "
                        f"from {inspection.source}"
                    )

        selected, ignored = _select_zip_entries(
            entries, manifest, prefix
        )
        if ignored:
            warnings.append(_ignored_entries_warning(ignored))

        total_written = 0
        for entry in selected:
            total_written += _extract_entry(
                archive,
                entry,
                destination_path,
                destination_root,
                total_written,
            )

    _verify_extracted(
        destination_path,
        prefix,
        manifest,
        inspection.image_count,
    )

    images_dir = (
        destination_path.joinpath(*prefix.split("/"))
        if prefix
        else destination_path
    )
    return CaptureBundle(
        root=destination_path,
        images_dir=images_dir,
        manifest=manifest,
        warnings=warnings,
    )
