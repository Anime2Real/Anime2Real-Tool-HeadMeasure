"""Value tests for docs/measurement-spec.md §7 synthetic tolerances."""

from __future__ import annotations

import math

import pytest

from helpers import (
    SIX_MEASUREMENTS,
    landmark_payload,
    measurement_value,
    write_landmarks,
    write_obj,
)


def test_sphere_plane_section_circumference_matches_2_pi_r(
    sphere_dataset: dict,
) -> None:
    from headmeasure import load_landmarks, load_mesh, measure_head

    radius = sphere_dataset["radius"]
    mesh = load_mesh(str(sphere_dataset["mesh"]), unit="mm")
    landmarks = load_landmarks(str(sphere_dataset["landmarks"]))
    result = measure_head(mesh, landmarks)

    actual = measurement_value(result, "head_circumference")
    expected = 2.0 * math.pi * radius
    relative_error = abs(actual - expected) / expected
    assert relative_error <= 0.005, (
        f"sphere circumference {actual:.3f} mm vs 2*pi*r {expected:.3f} mm "
        f"(relative error {relative_error:.4%})"
    )


def test_ellipsoid_plane_section_circumference_matches_ramanujan(
    ellipsoid_dataset: dict,
) -> None:
    from headmeasure import load_landmarks, load_mesh, measure_head

    mesh = load_mesh(str(ellipsoid_dataset["mesh"]), unit="mm")
    landmarks = load_landmarks(str(ellipsoid_dataset["landmarks"]))
    result = measure_head(mesh, landmarks)

    actual = measurement_value(result, "head_circumference")
    expected = ellipsoid_dataset["expected_circumference"]
    relative_error = abs(actual - expected) / expected
    assert relative_error <= 0.01, (
        f"ellipsoid circumference {actual:.3f} mm vs Ramanujan {expected:.3f} mm "
        f"(relative error {relative_error:.4%})"
    )


@pytest.mark.parametrize(
    "measurement",
    ["head_width", "head_height", "head_depth", "ipd", "eye_height"],
)
def test_landmark_distance_matches_synthetic_truth(
    ellipsoid_dataset: dict, ellipsoid_result, measurement: str
) -> None:
    expected = ellipsoid_dataset["truth"][measurement]
    actual = measurement_value(ellipsoid_result, measurement)
    assert abs(actual - expected) <= 0.5, (
        f"{measurement} {actual:.3f} mm vs synthetic truth {expected:.3f} mm "
        f"(absolute error {abs(actual - expected):.3f} mm)"
    )


@pytest.mark.parametrize(
    ("unit", "scale"),
    [
        ("cm", 0.1),
        ("m", 0.001),
        ("in", 1.0 / 25.4),
    ],
)
def test_unit_conversion_matches_mm_baseline(
    tmp_path,
    ellipsoid_dataset: dict,
    ellipsoid_result,
    unit: str,
    scale: float,
) -> None:
    from headmeasure import load_landmarks, load_mesh, measure_head

    mesh_path = write_obj(
        tmp_path / f"head_{unit}.obj",
        ellipsoid_dataset["mesh_obj"],
        scale=scale,
    )
    landmarks_path = write_landmarks(
        tmp_path / f"landmarks_{unit}.json",
        landmark_payload(ellipsoid_dataset["landmarks_data"], unit=unit, scale=scale),
    )

    mesh = load_mesh(str(mesh_path), unit=unit)
    landmarks = load_landmarks(str(landmarks_path))
    result = measure_head(mesh, landmarks)

    for key in SIX_MEASUREMENTS:
        baseline = measurement_value(ellipsoid_result, key)
        converted = measurement_value(result, key)
        assert abs(converted - baseline) <= 0.1001, (
            f"{unit} input: {key} {converted:.3f} mm vs mm baseline {baseline:.3f} mm"
        )
