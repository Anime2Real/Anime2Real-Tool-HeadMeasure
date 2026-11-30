#!/usr/bin/env python3
"""Minimal end-to-end self-test for tools/compare_tape.py.

Creates a synthetic report and tape CSV under /tmp, runs the CLI in JSON and
text modes, and checks the Bland-Altman statistics for known differences.
Also checks the n=1 case, where SD and LoA must be null / n/a.

Run from the repository root with the project virtualenv:
    .venv/bin/python tools/selftest_compare_tape.py
"""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

TOOL = Path(__file__).resolve().with_name("compare_tape.py")

METHODS = {
    "head_circumference": "plane_section_glabella_opisthocranion",
    "head_width": "euryon_landmarks",
    "head_height": "vertex_menton_distance",
    "eye_height": "pupil_midpoint_menton_distance",
    "ipd": "pupil_distance",
    "head_depth": "glabella_opisthocranion_distance",
}

REPORT_VALUES = {
    "head_circumference": 570.0,
    "head_width": 150.0,
    "head_height": 190.0,
    "eye_height": 115.0,
    "ipd": 64.0,
    "head_depth": 190.0,
}

TAPE_VALUES = {
    "head_circumference": [568.0, 569.0, 570.0],
    "head_width": [149.0, 150.0, 151.0],
    "head_height": [189.5, 190.5, 190.0],
    "eye_height": [114.0, 115.0, 116.0],
    "ipd": [63.5, 64.0, 64.5],
    "head_depth": [189.0, 190.0, 191.0],
}

# item: (bias, sd, loa95 lower, loa95 upper), differences = report - tape
EXPECTED = {
    "head_circumference": (1.0, 1.0, -0.96, 2.96),
    "head_width": (0.0, 1.0, -1.96, 1.96),
    "head_height": (0.0, 0.5, -0.98, 0.98),
    "eye_height": (0.0, 1.0, -1.96, 1.96),
    "ipd": (0.0, 0.5, -0.98, 0.98),
    "head_depth": (0.0, 1.0, -1.96, 1.96),
}


def write_report(path: Path) -> None:
    payload = {
        "schema_version": "1.0",
        "generated_at": "2026-11-30T00:00:00Z",
        "unit": "mm",
        "coordinate_system": {
            "x": "subject_left",
            "y": "up",
            "z": "forward",
        },
        "source": {
            "mesh": "synthetic.obj",
            "landmarks": "synthetic_landmarks.json",
        },
        "measurements": {
            item: {
                "value_mm": REPORT_VALUES[item],
                "method": METHODS[item],
                "confidence": 0.9,
            }
            for item in REPORT_VALUES
        },
        "warnings": [],
    }
    path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")


def write_csv(
    path: Path, subject: str = "synthetic-01", rows_per_item: int = 3
) -> None:
    lines = ["subject,item,tape_mm"]
    for item, values in TAPE_VALUES.items():
        for value in values[:rows_per_item]:
            lines.append(f"{subject},{item},{value}")
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def run_cli(*args: object) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(TOOL), *(str(arg) for arg in args)],
        text=True,
        capture_output=True,
        check=False,
    )


def assert_close(actual: float, expected: float, label: str) -> None:
    if abs(actual - expected) > 5e-3:
        raise AssertionError(f"{label}: expected {expected}, got {actual}")


def main() -> int:
    tmpdir = Path(tempfile.mkdtemp(prefix="compare_tape_selftest_", dir="/tmp"))
    try:
        report_path = tmpdir / "report.json"
        csv_path = tmpdir / "tape.csv"
        write_report(report_path)
        write_csv(csv_path)

        result = run_cli(report_path, csv_path, "--json")
        if result.returncode != 0:
            raise AssertionError(
                f"JSON run failed ({result.returncode}): {result.stderr}"
            )
        data = json.loads(result.stdout)
        if data["subject"] != "synthetic-01":
            raise AssertionError(f"unexpected subject: {data['subject']!r}")
        if data["difference"] != "report - tape":
            raise AssertionError(
                f"unexpected difference direction: {data['difference']!r}"
            )
        if data["warnings"]:
            raise AssertionError(f"unexpected warnings: {data['warnings']}")

        for item, (bias, sd, lower, upper) in EXPECTED.items():
            summary = data["items"][item]
            if summary["n"] != 3:
                raise AssertionError(f"{item}: expected n=3, got {summary['n']}")
            assert_close(summary["bias_mm"], bias, f"{item}.bias_mm")
            assert_close(summary["sd_mm"], sd, f"{item}.sd_mm")
            assert_close(summary["loa95_lower_mm"], lower, f"{item}.loa95_lower_mm")
            assert_close(summary["loa95_upper_mm"], upper, f"{item}.loa95_upper_mm")

        text_result = run_cli(report_path, csv_path)
        if text_result.returncode != 0:
            raise AssertionError(
                f"text run failed ({text_result.returncode}): {text_result.stderr}"
            )
        for needle in ("head_circumference", "+1.00", "2.96", "LoA95 low"):
            if needle not in text_result.stdout:
                raise AssertionError(f"text output is missing {needle!r}")

        single_csv = tmpdir / "tape_single.csv"
        write_csv(single_csv, subject="solo", rows_per_item=1)
        single = run_cli(report_path, single_csv, "--json")
        if single.returncode != 0:
            raise AssertionError(
                f"n=1 run failed ({single.returncode}): {single.stderr}"
            )
        one = json.loads(single.stdout)
        circ = one["items"]["head_circumference"]
        if circ["n"] != 1:
            raise AssertionError(f"n=1 case: expected n=1, got {circ['n']}")
        if circ["sd_mm"] is not None or circ["loa95_lower_mm"] is not None:
            raise AssertionError("n=1 case: SD and LoA must be null")
        if not any("n=1" in warning for warning in one["warnings"]):
            raise AssertionError("n=1 case: missing n=1 warning")

        print("SELFTEST PASSED")
        return 0
    finally:
        shutil.rmtree(tmpdir, ignore_errors=True)


if __name__ == "__main__":
    raise SystemExit(main())
