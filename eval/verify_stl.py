"""Deterministic trimesh STL geometry analyzer and ground-truth grader."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

import numpy as np
import trimesh


def _count_bodies_union_find(faces: np.ndarray, vertex_count: int) -> int:
    """Count connected face components via vertex-adjacency Union-Find."""
    if len(faces) == 0 or vertex_count == 0:
        return 0

    parent = list(range(vertex_count))

    def find(x: int) -> int:
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    def union(a: int, b: int) -> None:
        ra, rb = find(a), find(b)
        if ra != rb:
            parent[ra] = rb

    for f0, f1, f2 in faces:
        i0, i1, i2 = int(f0), int(f1), int(f2)
        union(i0, i1)
        union(i1, i2)

    roots = {find(int(idx)) for idx in np.unique(faces)}
    return len(roots)


def count_connected_bodies(mesh: trimesh.Trimesh) -> int:
    """Return number of disconnected mesh bodies using trimesh.split with Union-Find fallback."""
    if len(mesh.faces) == 0 or len(mesh.vertices) == 0:
        return 0
    try:
        parts = mesh.split(only_watertight=False)
        return len(parts)
    except Exception:
        return _count_bodies_union_find(mesh.faces, len(mesh.vertices))


def _count_non_manifold_edges(mesh: trimesh.Trimesh) -> int:
    """Count unique undirected edges whose incident face count is not 2."""
    if len(mesh.edges_sorted) == 0:
        return 0
    _, counts = np.unique(mesh.edges_sorted, axis=0, return_counts=True)
    return int(np.sum(counts != 2))


def _sample_rows(arr: np.ndarray, max_items: int = 400) -> list[list[float]]:
    """Evenly sample up to max_items 3D vectors rounded to 4 decimals."""
    if arr is None or len(arr) == 0:
        return []
    n = len(arr)
    if n <= max_items:
        indices = np.arange(n)
    else:
        indices = np.linspace(0, n - 1, num=max_items, dtype=int)
    return [[round(float(x), 4) for x in row] for row in arr[indices]]


REPO_ROOT = Path(__file__).resolve().parent.parent


def _display_path(path: Path) -> str:
    """Return a repo-relative path when possible to avoid leaking local directories."""
    try:
        return str(path.resolve().relative_to(REPO_ROOT))
    except ValueError:
        return str(path)


def _empty_metrics(stl_path: Path, exists: bool, file_size_bytes: int) -> dict[str, Any]:
    return {
        "stl_path": _display_path(stl_path),
        "exists": exists,
        "file_size_bytes": file_size_bytes,
        "is_empty": True,
        "vertex_count": 0,
        "face_count": 0,
        "is_watertight": False,
        "is_winding_consistent": False,
        "body_count": 0,
        "volume_mm3": 0.0,
        "signed_volume_mm3": 0.0,
        "extents_mm": [0.0, 0.0, 0.0],
        "sorted_bbox_mm": [0.0, 0.0, 0.0],
        "bounds_min_mm": [0.0, 0.0, 0.0],
        "bounds_max_mm": [0.0, 0.0, 0.0],
        "euler_number": 0,
        "non_manifold_edge_count": 0,
    }


def analyze_stl(stl_path: str | Path, include_samples: bool = False) -> dict[str, Any]:
    """Load an STL file with trimesh and extract deterministic geometric metrics."""
    path = Path(stl_path)
    if not path.exists():
        return _empty_metrics(path, exists=False, file_size_bytes=0)

    file_size = path.stat().st_size
    if file_size == 0:
        return _empty_metrics(path, exists=True, file_size_bytes=0)

    try:
        loaded = trimesh.load(str(path), file_type="stl", force="mesh")
    except Exception as exc:
        metrics = _empty_metrics(path, exists=True, file_size_bytes=file_size)
        metrics["load_error"] = f"{type(exc).__name__}: {exc}"
        return metrics

    if isinstance(loaded, trimesh.Scene):
        if len(loaded.geometry) == 0:
            return _empty_metrics(path, exists=True, file_size_bytes=file_size)
        mesh = trimesh.util.concatenate(list(loaded.geometry.values()))
    else:
        mesh = loaded

    if not isinstance(mesh, trimesh.Trimesh) or len(mesh.faces) == 0 or len(mesh.vertices) == 0:
        return _empty_metrics(path, exists=True, file_size_bytes=file_size)

    try:
        signed_vol = float(mesh.volume)
    except Exception:
        signed_vol = 0.0
    volume_mm3 = abs(signed_vol)

    extents = [round(float(x), 3) for x in mesh.extents.tolist()]
    sorted_bbox = sorted(extents)
    bounds = mesh.bounds
    bounds_min = [round(float(x), 3) for x in bounds[0].tolist()]
    bounds_max = [round(float(x), 3) for x in bounds[1].tolist()]

    try:
        euler_number = int(mesh.euler_number)
    except Exception:
        euler_number = 0

    metrics: dict[str, Any] = {
        "stl_path": _display_path(path),
        "exists": True,
        "file_size_bytes": file_size,
        "is_empty": False,
        "vertex_count": int(len(mesh.vertices)),
        "face_count": int(len(mesh.faces)),
        "is_watertight": bool(mesh.is_watertight),
        "is_winding_consistent": bool(mesh.is_winding_consistent),
        "body_count": int(count_connected_bodies(mesh)),
        "volume_mm3": round(volume_mm3, 3),
        "signed_volume_mm3": round(signed_vol, 3),
        "extents_mm": extents,
        "sorted_bbox_mm": sorted_bbox,
        "bounds_min_mm": bounds_min,
        "bounds_max_mm": bounds_max,
        "euler_number": euler_number,
        "non_manifold_edge_count": _count_non_manifold_edges(mesh),
    }

    if include_samples:
        metrics["sample_vertices"] = _sample_rows(np.asarray(mesh.vertices), max_items=400)
        metrics["sample_face_normals"] = _sample_rows(np.asarray(mesh.face_normals), max_items=400)

    return metrics


def grade_stl(
    stl_path: str | Path,
    target_bbox_mm: list[float] | tuple[float, float, float],
    tolerance_mm: float = 1.5,
) -> dict[str, Any]:
    """Deterministically grade an STL against manifold, single-body, volume, and bbox targets."""
    metrics = analyze_stl(stl_path, include_samples=False)

    target_sorted = sorted(round(float(x), 3) for x in target_bbox_mm)
    actual_sorted = metrics["sorted_bbox_mm"]
    deltas = [round(a - t, 3) for a, t in zip(actual_sorted, target_sorted)]
    max_bbox_error = round(max(abs(d) for d in deltas), 3) if deltas else 0.0

    checks = {
        "exists_non_empty": bool(metrics["exists"] and not metrics["is_empty"]),
        "is_watertight": bool(metrics["is_watertight"]),
        "single_body": bool(metrics["body_count"] == 1),
        "volume_gt_10mm3": bool(metrics["volume_mm3"] > 10.0),
        "bbox_within_tolerance": bool(
            all(abs(a - t) <= tolerance_mm for a, t in zip(actual_sorted, target_sorted))
        ),
    }

    failure_reasons: list[str] = []
    if not checks["exists_non_empty"]:
        failure_reasons.append("STL file is missing or empty.")
    if not checks["is_watertight"]:
        failure_reasons.append(
            f"Mesh is not watertight (non_manifold_edge_count={metrics['non_manifold_edge_count']}, "
            f"winding_consistent={metrics['is_winding_consistent']})."
        )
    if not checks["single_body"]:
        failure_reasons.append(f"Expected 1 connected body, found {metrics['body_count']}.")
    if not checks["volume_gt_10mm3"]:
        failure_reasons.append(f"Volume {metrics['volume_mm3']} mm^3 is not > 10.0 mm^3.")
    if not checks["bbox_within_tolerance"]:
        failure_reasons.append(
            f"Sorted bbox {actual_sorted} mm differs from target {target_sorted} mm "
            f"by {deltas} mm (max error {max_bbox_error} mm > ±{tolerance_mm} mm)."
        )

    passed = all(checks.values())
    return {
        "passed": passed,
        "checks": checks,
        "tolerance_mm": float(tolerance_mm),
        "target_sorted_bbox_mm": target_sorted,
        "actual_sorted_bbox_mm": actual_sorted,
        "bbox_deltas_mm": deltas,
        "max_bbox_error_mm": max_bbox_error,
        "failure_reasons": failure_reasons,
        "metrics": metrics,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Verify and grade an STL mesh with trimesh.")
    parser.add_argument("stl_path", help="Path to the .stl file")
    parser.add_argument(
        "--target-bbox",
        nargs=3,
        type=float,
        metavar=("X", "Y", "Z"),
        required=True,
        help="Target bounding box dimensions in millimeters",
    )
    parser.add_argument(
        "--tolerance",
        type=float,
        default=1.5,
        help="Per-axis bounding box tolerance in mm (default: 1.5)",
    )
    parser.add_argument(
        "--strict",
        action="store_true",
        help="Exit non-zero if verification fails",
    )
    args = parser.parse_args()

    result = grade_stl(args.stl_path, args.target_bbox, tolerance_mm=args.tolerance)
    print(json.dumps(result, indent=2))
    if args.strict and not result["passed"]:
        sys.exit(1)


if __name__ == "__main__":
    main()
