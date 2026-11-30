"""JSON and Markdown report rendering for head measurements."""

from __future__ import annotations

import json
from collections.abc import Mapping
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .io import HeadMeasureError
from .measurements import MEASUREMENT_NAMES, MeasurementResult

SCHEMA_VERSION = "1.0"
COORDINATE_SYSTEM = {
    "x": "subject_left",
    "y": "up",
    "z": "forward",
}

DISPLAY_NAMES = {
    "head_circumference": "头围",
    "head_width": "头宽",
    "head_height": "头高",
    "eye_height": "瞳高",
    "ipd": "瞳距",
    "head_depth": "头深",
}

DISCLAIMER = (
    "v0.1 为几何参考实现，未经过真人精度验证，"
    "不构成医疗或工业测量结论。"
)


def _format_generated_at(value: datetime | str | None) -> str:
    if value is None:
        moment = datetime.now(timezone.utc)
    elif isinstance(value, datetime):
        moment = value
        if moment.tzinfo is None:
            moment = moment.replace(tzinfo=timezone.utc)
        moment = moment.astimezone(timezone.utc)
    elif isinstance(value, str):
        return value
    else:
        raise HeadMeasureError(
            "generated_at must be a datetime or an ISO 8601 string"
        )

    return moment.replace(microsecond=0).isoformat().replace("+00:00", "Z")


def _normalize_source(
    source: Mapping[str, Any] | None,
) -> dict[str, str]:
    if source is None:
        return {"mesh": "", "landmarks": ""}
    if isinstance(source, Mapping):
        mesh = source.get("mesh", "")
        landmarks = source.get("landmarks", "")
    else:
        mesh = getattr(source, "mesh", None)
        landmarks = getattr(source, "landmarks", None)
        if mesh is None or landmarks is None:
            raise HeadMeasureError(
                "source must provide 'mesh' and 'landmarks' values"
            )
    return {"mesh": str(mesh), "landmarks": str(landmarks)}


def report_dict(
    result: MeasurementResult,
    source: Mapping[str, Any] | None = None,
    generated_at: datetime | str | None = None,
) -> dict[str, Any]:
    """Build the v1.0 report payload for a measurement result."""
    normalized_source = _normalize_source(source)
    measurements: dict[str, dict[str, float | str]] = {}
    for name in MEASUREMENT_NAMES:
        try:
            measurement = result.measurements[name]
        except KeyError as exc:
            raise HeadMeasureError(
                f"measurement result is missing {name!r}"
            ) from exc
        measurements[name] = measurement.to_dict()

    return {
        "schema_version": SCHEMA_VERSION,
        "generated_at": _format_generated_at(generated_at),
        "unit": "mm",
        "coordinate_system": dict(COORDINATE_SYSTEM),
        "source": normalized_source,
        "measurements": measurements,
        "warnings": [str(warning) for warning in result.warnings],
    }


def render_json(
    result: MeasurementResult,
    source: Mapping[str, Any] | None = None,
    generated_at: datetime | str | None = None,
) -> str:
    """Render the report JSON payload as text."""
    payload = report_dict(result, source=source, generated_at=generated_at)
    return json.dumps(payload, indent=2, ensure_ascii=False) + "\n"


def render_markdown(
    result: MeasurementResult,
    source: Mapping[str, Any] | None = None,
    generated_at: datetime | str | None = None,
) -> str:
    """Render a Markdown report with the required table and disclaimer."""
    normalized_source = _normalize_source(source)
    generated = _format_generated_at(generated_at)

    mesh_label = (
        f"`{normalized_source['mesh']}`"
        if normalized_source["mesh"]
        else "（未提供）"
    )
    landmarks_label = (
        f"`{normalized_source['landmarks']}`"
        if normalized_source["landmarks"]
        else "（未提供）"
    )

    lines = [
        "# 头壳尺寸测量报告",
        "",
        f"- 生成时间（UTC）：{generated}",
        "- 单位：mm",
        "- 坐标系：+X = 被测者左侧，+Y = 上，+Z = 面部朝向",
        f"- 网格：{mesh_label}",
        f"- Landmarks：{landmarks_label}",
        "",
        "| 项目 | 数值 (mm) | 方法 | 置信度 |",
        "|---|---:|---|---:|",
    ]

    for name in MEASUREMENT_NAMES:
        measurement = result.measurements[name]
        lines.append(
            f"| {DISPLAY_NAMES[name]} | {measurement.value_mm:.1f} "
            f"| {measurement.method} | {measurement.confidence:.2f} |"
        )

    lines.extend(["", "## 警告", ""])
    if result.warnings:
        lines.extend(f"- {warning}" for warning in result.warnings)
    else:
        lines.append("- 无。")

    lines.extend(
        [
            "",
            "## 免责声明",
            "",
            DISCLAIMER,
            "",
        ]
    )
    return "\n".join(lines)


def write_json(
    result: MeasurementResult,
    path: str | Path,
    source: Mapping[str, Any] | None = None,
    *,
    generated_at: datetime | str | None = None,
) -> Path:
    """Write the v1.0 JSON report and return the written path."""
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(
        render_json(result, source=source, generated_at=generated_at),
        encoding="utf-8",
    )
    return target


def write_markdown(
    result: MeasurementResult,
    path: str | Path,
    source: Mapping[str, Any] | None = None,
    *,
    generated_at: datetime | str | None = None,
) -> Path:
    """Write the Markdown report and return the written path."""
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(
        render_markdown(result, source=source, generated_at=generated_at),
        encoding="utf-8",
    )
    return target
