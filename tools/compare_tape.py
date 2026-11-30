#!/usr/bin/env python3
"""Compare a HeadMeasure report against tape measurements.

Reads one report JSON (schema/report.schema.json) and a CSV with columns
subject,item,tape_mm, then reports paired bias, sample SD, and Bland-Altman
95% limits of agreement for each measurement item.

Differences are always report - tape. Only numpy and the standard library
are used.
"""

from __future__ import annotations

import argparse
import csv
import json
import math
import sys
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import TypedDict

import numpy as np

ITEMS: tuple[str, ...] = (
    "head_circumference",
    "head_width",
    "head_height",
    "eye_height",
    "ipd",
    "head_depth",
)
ITEM_SET = frozenset(ITEMS)
LOA_Z = 1.96
ROUND_DIGITS = 2


class CompareError(Exception):
    """Invalid input that should be reported without a traceback."""


class ItemSummary(TypedDict):
    n: int
    bias_mm: float | None
    sd_mm: float | None
    loa95_lower_mm: float | None
    loa95_upper_mm: float | None


@dataclass(frozen=True)
class TapeRow:
    subject: str
    item: str
    tape_mm: float
    line: int


def _read_json(path: Path) -> dict:
    try:
        with path.open("r", encoding="utf-8") as handle:
            data = json.load(handle)
    except OSError as exc:
        raise CompareError(f"cannot read report {path}: {exc}") from exc
    except json.JSONDecodeError as exc:
        raise CompareError(f"report {path} is not valid JSON: {exc}") from exc
    if not isinstance(data, dict):
        raise CompareError(f"report {path} must be a JSON object")
    return data


def load_report(path: Path) -> dict[str, float]:
    data = _read_json(path)
    if data.get("unit") != "mm":
        raise CompareError(
            f"report {path} must have unit 'mm' for tape comparison "
            f"(got {data.get('unit')!r})"
        )
    measurements = data.get("measurements")
    if not isinstance(measurements, dict):
        raise CompareError(f"report {path} is missing a 'measurements' object")

    values: dict[str, float] = {}
    missing: list[str] = []
    for item in ITEMS:
        if item not in measurements:
            missing.append(item)
            continue
        entry = measurements[item]
        if not isinstance(entry, dict):
            raise CompareError(
                f"report {path}: measurements.{item} must be an object"
            )
        raw = entry.get("value_mm")
        if isinstance(raw, bool) or not isinstance(raw, (int, float)):
            raise CompareError(
                f"report {path}: measurements.{item}.value_mm must be a number"
            )
        value = float(raw)
        if not math.isfinite(value) or value <= 0:
            raise CompareError(
                f"report {path}: measurements.{item}.value_mm must be a "
                "finite positive number"
            )
        values[item] = value

    if missing:
        raise CompareError(
            f"report {path} is missing required measurement(s): "
            f"{', '.join(missing)}"
        )
    return values


def _cell(record: dict[str, str | None], column: str) -> str:
    value = record.get(column)
    return "" if value is None else str(value).strip()


def load_tape_rows(path: Path) -> list[TapeRow]:
    try:
        handle = path.open("r", encoding="utf-8-sig", newline="")
    except OSError as exc:
        raise CompareError(f"cannot read tape CSV {path}: {exc}") from exc

    with handle:
        reader = csv.DictReader(handle)
        if not reader.fieldnames:
            raise CompareError(f"tape CSV {path} has no header row")

        columns: dict[str, str] = {}
        for name in reader.fieldnames:
            if name is None:
                continue
            normalized = name.strip().lower()
            if normalized:
                columns.setdefault(normalized, name)

        missing = [
            name for name in ("subject", "item", "tape_mm") if name not in columns
        ]
        if missing:
            found = ", ".join(name for name in reader.fieldnames if name)
            raise CompareError(
                f"tape CSV {path} is missing column(s): {', '.join(missing)} "
                f"(found: {found})"
            )

        rows: list[TapeRow] = []
        for record in reader:
            line = reader.line_num
            subject = _cell(record, columns["subject"])
            item_text = _cell(record, columns["item"]).lower()
            tape_text = _cell(record, columns["tape_mm"])

            if not subject and not item_text and not tape_text:
                continue
            if record.get(None):
                raise CompareError(
                    f"tape CSV {path} line {line}: more fields than the header"
                )
            if not subject:
                raise CompareError(
                    f"tape CSV {path} line {line}: subject is empty"
                )
            if not item_text:
                raise CompareError(f"tape CSV {path} line {line}: item is empty")
            if item_text not in ITEM_SET:
                raise CompareError(
                    f"tape CSV {path} line {line}: unknown item {item_text!r}; "
                    f"expected one of: {', '.join(ITEMS)}"
                )
            if not tape_text:
                raise CompareError(
                    f"tape CSV {path} line {line}: tape_mm is empty"
                )
            try:
                tape_mm = float(tape_text)
            except ValueError as exc:
                raise CompareError(
                    f"tape CSV {path} line {line}: tape_mm {tape_text!r} "
                    "is not a number"
                ) from exc
            if not math.isfinite(tape_mm) or tape_mm <= 0:
                raise CompareError(
                    f"tape CSV {path} line {line}: tape_mm must be a finite "
                    "positive number"
                )
            rows.append(TapeRow(subject, item_text, tape_mm, line))

    if not rows:
        raise CompareError(f"tape CSV {path} contains no measurement rows")
    return rows


def _preview(names: list[str], limit: int = 8) -> str:
    if len(names) <= limit:
        return ", ".join(names)
    return ", ".join(names[:limit]) + f", ... ({len(names) - limit} more)"


def select_subject(
    rows: list[TapeRow], requested: str | None, csv_path: Path
) -> str:
    subjects = sorted({row.subject for row in rows})
    if requested is not None:
        requested = requested.strip()
        if not requested:
            raise CompareError("--subject must not be empty")
        if requested not in subjects:
            raise CompareError(
                f"subject {requested!r} not found in tape CSV {csv_path}; "
                f"available subjects: {_preview(subjects)}"
            )
        return requested
    if len(subjects) == 1:
        return subjects[0]
    raise CompareError(
        f"tape CSV {csv_path} contains {len(subjects)} subjects "
        f"({_preview(subjects)}); choose one with --subject"
    )


def _rounded(value: float) -> float:
    rounded = round(float(value), ROUND_DIGITS)
    return 0.0 if rounded == 0 else rounded


def summarize(report_value: float, tape_values: list[float]) -> ItemSummary:
    n = len(tape_values)
    if n == 0:
        return {
            "n": 0,
            "bias_mm": None,
            "sd_mm": None,
            "loa95_lower_mm": None,
            "loa95_upper_mm": None,
        }

    diffs = report_value - np.asarray(tape_values, dtype=float)
    bias = float(np.mean(diffs))
    if n == 1:
        return {
            "n": 1,
            "bias_mm": _rounded(bias),
            "sd_mm": None,
            "loa95_lower_mm": None,
            "loa95_upper_mm": None,
        }

    sd = float(np.std(diffs, ddof=1))
    return {
        "n": n,
        "bias_mm": _rounded(bias),
        "sd_mm": _rounded(sd),
        "loa95_lower_mm": _rounded(bias - LOA_Z * sd),
        "loa95_upper_mm": _rounded(bias + LOA_Z * sd),
    }


def compare(
    report_values: dict[str, float], rows: list[TapeRow], subject: str
) -> tuple[dict[str, ItemSummary], list[str]]:
    tape_by_item: dict[str, list[float]] = {item: [] for item in ITEMS}
    for row in rows:
        if row.subject == subject:
            tape_by_item[row.item].append(row.tape_mm)

    items: dict[str, ItemSummary] = {}
    warnings: list[str] = []
    for item in ITEMS:
        summary = summarize(report_values[item], tape_by_item[item])
        items[item] = summary
        if summary["n"] == 0:
            warnings.append(f"{item}: no tape rows for subject {subject!r}")
        elif summary["n"] == 1:
            warnings.append(
                f"{item}: n=1; sample SD and 95% LoA require at least 2 rows"
            )
    return items, warnings


def _fmt(value: float | None, *, signed: bool = False) -> str:
    if value is None:
        return "n/a"
    return f"{float(value):+.2f}" if signed else f"{float(value):.2f}"


def render_text(
    report_path: Path,
    csv_path: Path,
    subject: str,
    items: dict[str, ItemSummary],
    warnings: list[str],
) -> str:
    lines = [
        "HeadMeasure report vs tape",
        f"  report:     {report_path}",
        f"  tape CSV:   {csv_path}",
        f"  subject:    {subject}",
        "  difference: report - tape (mm)",
        "",
    ]
    header = (
        f"{'item':<20} {'n':>3} {'bias(mm)':>9} {'SD(mm)':>8} "
        f"{'LoA95 low':>11} {'LoA95 high':>11}"
    )
    lines.append(header)
    lines.append("-" * len(header))
    for item in ITEMS:
        summary = items[item]
        lines.append(
            f"{item:<20} {summary['n']:>3} "
            f"{_fmt(summary['bias_mm'], signed=True):>9} "
            f"{_fmt(summary['sd_mm']):>8} "
            f"{_fmt(summary['loa95_lower_mm'], signed=True):>11} "
            f"{_fmt(summary['loa95_upper_mm'], signed=True):>11}"
        )
    lines.append("")
    lines.append(
        "bias = mean(report - tape); SD = sample SD (ddof=1); "
        "LoA95 = bias +/- 1.96*SD"
    )
    if warnings:
        lines.append("")
        lines.append("warnings:")
        lines.extend(f"  - {warning}" for warning in warnings)
    return "\n".join(lines)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="compare_tape.py",
        description=(
            "Compare one HeadMeasure report JSON against tape measurements in "
            "a CSV (columns: subject,item,tape_mm)."
        ),
    )
    parser.add_argument(
        "report", type=Path, help="HeadMeasure report JSON (unit: mm)"
    )
    parser.add_argument(
        "tape_csv", type=Path, help="CSV with columns subject,item,tape_mm"
    )
    parser.add_argument(
        "--subject",
        help="subject to select from the CSV; optional if the CSV has one subject",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="write machine-readable JSON to stdout instead of a table",
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        report_values = load_report(args.report)
        rows = load_tape_rows(args.tape_csv)
        subject = select_subject(rows, args.subject, args.tape_csv)
        items, warnings = compare(report_values, rows, subject)
    except CompareError as exc:
        print(f"compare_tape.py: error: {exc}", file=sys.stderr)
        return 1

    if args.json:
        payload = {
            "subject": subject,
            "report": str(args.report),
            "csv": str(args.tape_csv),
            "unit": "mm",
            "difference": "report - tape",
            "loa95_method": "bias +/- 1.96 * sample_sd (ddof=1)",
            "items": items,
            "warnings": warnings,
        }
        json.dump(payload, sys.stdout, ensure_ascii=False, indent=2, allow_nan=False)
        sys.stdout.write("\n")
    else:
        print(render_text(args.report, args.tape_csv, subject, items, warnings))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
