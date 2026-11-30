"""Shared fixtures: import path bootstrap plus synthetic mesh/landmark datasets."""

from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from helpers import (  # noqa: E402
    ellipsoid_landmarks,
    landmark_payload,
    landmark_truth,
    make_ellipsoid_mesh,
    ramanujan_ellipse_perimeter,
    sphere_landmarks,
    write_landmarks,
    write_obj,
)


@pytest.fixture(scope="session")
def project_root() -> Path:
    return ROOT


@pytest.fixture(scope="session")
def cli_env() -> dict[str, str]:
    env = os.environ.copy()
    existing = env.get("PYTHONPATH")
    env["PYTHONPATH"] = str(SRC) + (os.pathsep + existing if existing else "")
    return env


@pytest.fixture(scope="session")
def sphere_dataset(tmp_path_factory: pytest.TempPathFactory) -> dict:
    radius = 100.0
    mesh = make_ellipsoid_mesh(radius, radius, radius)
    landmarks = sphere_landmarks(radius)
    directory = tmp_path_factory.mktemp("sphere")
    mesh_path = write_obj(directory / "sphere.obj", mesh)
    landmarks_path = write_landmarks(
        directory / "sphere_landmarks.json", landmark_payload(landmarks)
    )
    return {
        "radius": radius,
        "mesh": mesh_path,
        "landmarks": landmarks_path,
        "landmarks_data": landmarks,
    }


@pytest.fixture(scope="session")
def ellipsoid_dataset(tmp_path_factory: pytest.TempPathFactory) -> dict:
    a, b, c = 70.0, 95.0, 90.0
    mesh = make_ellipsoid_mesh(a, b, c)
    landmarks = ellipsoid_landmarks(a, b, c)
    directory = tmp_path_factory.mktemp("ellipsoid")
    mesh_path = write_obj(directory / "ellipsoid.obj", mesh)
    landmarks_path = write_landmarks(
        directory / "ellipsoid_landmarks.json", landmark_payload(landmarks)
    )
    return {
        "a": a,
        "b": b,
        "c": c,
        "mesh_obj": mesh,
        "mesh": mesh_path,
        "landmarks": landmarks_path,
        "landmarks_data": landmarks,
        "truth": landmark_truth(landmarks),
        "expected_circumference": ramanujan_ellipse_perimeter(a, c),
    }


@pytest.fixture(scope="session")
def ellipsoid_result(ellipsoid_dataset: dict):
    from headmeasure import load_landmarks, load_mesh, measure_head

    mesh = load_mesh(str(ellipsoid_dataset["mesh"]), unit="mm")
    landmarks = load_landmarks(str(ellipsoid_dataset["landmarks"]))
    return measure_head(mesh, landmarks)
