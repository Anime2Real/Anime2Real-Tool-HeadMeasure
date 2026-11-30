"""Report JSON/Markdown contract tests (spec §5, §6 and report.schema.json)."""

from __future__ import annotations

import json

from helpers import (
    EXPECTED_METHODS,
    SIX_MEASUREMENTS,
    assert_report_contract,
    measurement_field,
)


def test_write_json_matches_report_schema(tmp_path, ellipsoid_result) -> None:
    from headmeasure import write_json

    source = {
        "mesh": "synthetic/ellipsoid.obj",
        "landmarks": "synthetic/ellipsoid_landmarks.json",
    }
    report_path = tmp_path / "report.json"
    write_json(ellipsoid_result, str(report_path), source=source)

    document = json.loads(report_path.read_text(encoding="utf-8"))
    assert_report_contract(
        document, source=source, expected_methods=EXPECTED_METHODS
    )


def test_report_covers_all_six_measurements(ellipsoid_result) -> None:
    measurements = getattr(ellipsoid_result, "measurements", None)
    if measurements is None:
        measurements = ellipsoid_result["measurements"]
    assert set(measurements) == set(SIX_MEASUREMENTS)


def test_report_confidence_rules_for_clean_watertight_mesh(ellipsoid_result) -> None:
    for key in SIX_MEASUREMENTS:
        confidence = measurement_field(ellipsoid_result, key, "confidence")
        expected = 0.95 if key == "head_width" else 0.9
        assert confidence == expected, (
            f"{key} confidence {confidence!r}, expected {expected!r} for a "
            "watertight synthetic mesh with euryon landmarks"
        )


def test_write_markdown_contains_required_sections(tmp_path, ellipsoid_result) -> None:
    from headmeasure import write_markdown

    source = {
        "mesh": "synthetic/ellipsoid.obj",
        "landmarks": "synthetic/ellipsoid_landmarks.json",
    }
    report_path = tmp_path / "report.md"
    write_markdown(ellipsoid_result, str(report_path), source=source)

    text = report_path.read_text(encoding="utf-8")
    for heading in ("项目", "数值", "mm", "方法", "置信度"):
        assert heading in text
    for label in ("头围", "头宽", "头高", "瞳高", "瞳距", "头深"):
        assert label in text
    assert source["mesh"] in text
    assert source["landmarks"] in text
    assert "未经过真人精度验证" in text
