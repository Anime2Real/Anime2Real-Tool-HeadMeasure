"""Landmark validation: missing required points must reject measurement."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from helpers import landmark_payload, write_landmarks


def _run_pipeline(mesh_path, landmarks_path) -> None:
    from headmeasure import load_landmarks, load_mesh, measure_head

    mesh = load_mesh(str(mesh_path), unit="mm")
    landmarks = load_landmarks(str(landmarks_path))
    measure_head(mesh, landmarks)


def test_missing_required_landmark_is_rejected(tmp_path, ellipsoid_dataset: dict) -> None:
    from headmeasure import HeadMeasureError

    payload = landmark_payload(ellipsoid_dataset["landmarks_data"])
    del payload["landmarks"]["menton"]
    landmarks_path = write_landmarks(tmp_path / "missing_menton.json", payload)

    with pytest.raises(HeadMeasureError):
        _run_pipeline(ellipsoid_dataset["mesh"], landmarks_path)


def test_landmark_point_must_have_three_coordinates(
    tmp_path, ellipsoid_dataset: dict
) -> None:
    from headmeasure import HeadMeasureError

    payload = landmark_payload(ellipsoid_dataset["landmarks_data"])
    payload["landmarks"]["vertex"] = [0.0, 95.0]
    landmarks_path = write_landmarks(tmp_path / "bad_vertex.json", payload)

    with pytest.raises(HeadMeasureError):
        _run_pipeline(ellipsoid_dataset["mesh"], landmarks_path)


def test_demo_landmarks_follow_subject_left_convention() -> None:
    """The published example must match spec §1: +X is the subject's left."""
    examples = Path(__file__).resolve().parent.parent / "examples"
    document = json.loads(
        (examples / "demo_landmarks.json").read_text(encoding="utf-8")
    )
    landmarks = document["landmarks"]
    assert landmarks["left_pupil"][0] > landmarks["right_pupil"][0]
    assert landmarks["left_tragus"][0] > landmarks["right_tragus"][0]
    assert landmarks["left_euryon"][0] > landmarks["right_euryon"][0]
