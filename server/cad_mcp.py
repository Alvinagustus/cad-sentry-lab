"""Parametric 3D CAD MCP Server (OpenSCAD 2021.01 + trimesh) with Sentry SDK 3.x tracing."""

from __future__ import annotations

import asyncio
import os
import re
import resource
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

from dotenv import load_dotenv

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

load_dotenv()

import sentry_sdk
from sentry_sdk.integrations.mcp import MCPIntegration
from sentry_sdk.integrations.starlette import StarletteIntegration

AGENT_MODE = os.getenv("AGENT_MODE", "v1").strip().lower()
if AGENT_MODE not in {"v1", "v2", "v3", "v4"}:
    raise ValueError(
        f"Unsupported AGENT_MODE={AGENT_MODE!r}; expected 'v1', 'v2', 'v3', or 'v4'."
    )

_DEFAULT_RELEASES = {
    "v1": "cad-agent@v1-baseline",
    "v2": "cad-agent@v2-fixed",
    "v3": "cad-agent@v3-unmasked",
    "v4": "cad-agent@v4-optimized",
}
DEFAULT_RELEASE = _DEFAULT_RELEASES[AGENT_MODE]
SENTRY_RELEASE = os.getenv("SENTRY_RELEASE", DEFAULT_RELEASE).strip()
ARTIFACTS_DIR = Path(os.getenv("ARTIFACTS_DIR", str(REPO_ROOT / "artifacts"))).resolve()
MCP_HOST = os.getenv("MCP_HOST", "127.0.0.1").strip()
MCP_PORT = int(os.getenv("MCP_PORT", "8000"))

RLIMIT_AS_BYTES = 3 * 1024**3  # 3 GiB virtual memory cap per OpenSCAD subprocess
V1_TIMEOUT_S = 60
V2_TIMEOUT_S = 15
V2_MAX_FN = 64
BBOX_TOLERANCE_MM = 1.5

# CRITICAL: initialize Sentry SDK 3.x BEFORE instantiating MCPServer
sentry_sdk.init(
    dsn=os.getenv("SENTRY_DSN"),
    release=SENTRY_RELEASE,
    environment=AGENT_MODE,
    traces_sample_rate=1.0,
    integrations=[MCPIntegration(), StarletteIntegration()],
    data_collection={
        "gen_ai": {"inputs": True, "outputs": True},
        "mcp": {"inputs": True, "outputs": True},
    },
)

from mcp.server import MCPServer
from mcp.server.mcpserver.exceptions import ToolError

from eval.verify_stl import analyze_stl

# v4 allows 2 concurrent OpenSCAD subprocesses (2 x 3 GiB RLIMIT_AS ceiling); v1-v3 stay serialized.
_OPENSCAD_MAX_CONCURRENCY = 2 if AGENT_MODE == "v4" else 1
_OPENSCAD_SEMAPHORE = asyncio.Semaphore(_OPENSCAD_MAX_CONCURRENCY)

_SERVER_INSTRUCTIONS = (
    "Parametric OpenSCAD 2021.01 CAD compilation and trimesh geometry verification server. "
    "Use compile_scad to compile OpenSCAD source into an STL file in millimeters, and inspect_mesh "
    "to measure mesh topology and dimensions."
)

mcp = MCPServer(
    name="cad-sentry-mcp",
    instructions=_SERVER_INSTRUCTIONS,
)


def _sanitize_part_id(part_id: str) -> str:
    cleaned = re.sub(r"[^a-zA-Z0-9_-]+", "_", (part_id or "").strip()).strip("_")
    if not cleaned:
        raise ValueError("part_id must contain at least one alphanumeric character.")
    return cleaned[:64]


def _limit_openscad_memory() -> None:
    """Cap OpenSCAD subprocess virtual address space at 3 GiB."""
    try:
        _, hard = resource.getrlimit(resource.RLIMIT_AS)
        target = RLIMIT_AS_BYTES if hard == resource.RLIM_INFINITY else min(RLIMIT_AS_BYTES, hard)
        resource.setrlimit(resource.RLIMIT_AS, (target, hard))
    except (ValueError, OSError):
        pass


def _clamp_fn(scad_code: str, max_fn: int = V2_MAX_FN) -> tuple[str, bool, int]:
    """Clamp $fn integer literals above max_fn down to max_fn."""
    clamped = False
    max_seen = 0

    def _replace(match: re.Match[str]) -> str:
        nonlocal clamped, max_seen
        val = int(match.group(2))
        if val > max_seen:
            max_seen = val
        if val > max_fn:
            clamped = True
            return f"{match.group(1)}{max_fn}"
        return match.group(0)

    updated = re.sub(r"(\$fn\s*=\s*)(\d+)", _replace, scad_code)
    return updated, clamped, max_seen


def _run_openscad_sync(
    scad_path: Path,
    stl_path: Path,
    timeout_s: int,
) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["openscad", "-o", str(stl_path), str(scad_path)],
        preexec_fn=_limit_openscad_memory,
        timeout=timeout_s,
        capture_output=True,
        text=True,
        check=False,
    )


def _build_csg_diagnostics(part_id: str, metrics: dict[str, Any]) -> str:
    issues: list[str] = []
    if not metrics["exists"] or metrics["is_empty"]:
        issues.append(
            "Output STL is empty (0 faces/vertices). Ensure at least one positive 3D solid "
            "exists outside difference()/intersection() and avoid zero-thickness geometry."
        )
    if metrics["volume_mm3"] <= 0:
        issues.append(
            f"Mesh volume is {metrics['volume_mm3']} mm^3. Verify positive outer geometry is not "
            "completely subtracted or collapsed into 2D surfaces."
        )
    if not metrics["is_watertight"]:
        issues.append(
            f"Mesh is NOT watertight (non_manifold_edge_count={metrics['non_manifold_edge_count']}, "
            f"winding_consistent={metrics['is_winding_consistent']}). Fix coplanar faces by "
            "extending every difference() cutter by >=0.5 mm past both faces and overlapping "
            "adjacent union() solids by >=0.5 mm."
        )
    if metrics["body_count"] != 1:
        issues.append(
            f"Expected 1 connected solid body, found {metrics['body_count']}. Ensure all bosses, "
            "ribs, standoffs, gussets, and latches penetrate/overlap the main body by >=0.5 mm "
            "so no geometry floats separately."
        )
    bbox = metrics.get("sorted_bbox_mm", [0.0, 0.0, 0.0])
    detail = " ".join(issues)
    return (
        f"CSG verification failed for '{part_id}' "
        f"(bbox_sorted_mm={bbox}, volume_mm3={metrics['volume_mm3']}, "
        f"body_count={metrics['body_count']}, is_watertight={metrics['is_watertight']}): "
        f"{detail}"
    )


def _set_verify_span_attrs(span: Any, metrics: dict[str, Any]) -> None:
    span.set_attribute("cad.exists", bool(metrics["exists"]))
    span.set_attribute("cad.is_empty", bool(metrics["is_empty"]))
    span.set_attribute("cad.is_watertight", bool(metrics["is_watertight"]))
    span.set_attribute("cad.body_count", int(metrics["body_count"]))
    span.set_attribute("cad.volume_mm3", float(metrics["volume_mm3"]))
    span.set_attribute("cad.face_count", int(metrics["face_count"]))
    span.set_attribute("cad.vertex_count", int(metrics["vertex_count"]))
    span.set_attribute("cad.non_manifold_edges", int(metrics["non_manifold_edge_count"]))
    span.set_attribute("cad.sorted_bbox_mm", str(metrics["sorted_bbox_mm"]))


def _display_path(path: Path) -> str:
    """Return a repo-relative path when possible to avoid leaking local directories."""
    try:
        return str(path.resolve().relative_to(REPO_ROOT))
    except ValueError:
        return str(path)


def _raise_tool_error(
    message: str,
    child_span: Any | None = None,
    cause: Exception | None = None,
    *,
    mode: str | None = None,
) -> None:
    """Raise unmasked ToolError in v3/v4 (marking Sentry mcp.server span error) or ValueError in v2."""
    active_mode = (mode or AGENT_MODE).strip().lower()
    if child_span is not None:
        child_span.status = "error"
    if active_mode in {"v3", "v4"}:
        parent_span = sentry_sdk.get_current_span()
        if parent_span is not None:
            parent_span.status = "error"
            parent_span.set_attribute("mcp.tool.result.is_error", True)
            parent_span.set_attribute("cad.error_message", message[:1000])
        if cause is not None:
            raise ToolError(message) from cause
        raise ToolError(message)
    if cause is not None:
        raise ValueError(message) from cause
    raise ValueError(message)


def validate_expected_bbox(
    safe_part_id: str,
    metrics: dict[str, Any],
    expected_bbox_mm: list[float] | None,
    *,
    span: Any | None = None,
    tolerance_mm: float = BBOX_TOLERANCE_MM,
    mode: str | None = None,
) -> float | None:
    """Validate sorted bounding box against expected_bbox_mm (v4 semantic assertion)."""
    if expected_bbox_mm is None or len(expected_bbox_mm) != 3:
        return None
    try:
        vals = [float(x) for x in expected_bbox_mm]
    except (TypeError, ValueError):
        return None
    if any(v <= 0 for v in vals):
        return None

    target_sorted = sorted(round(v, 3) for v in vals)
    actual_sorted = [round(float(x), 3) for x in metrics.get("sorted_bbox_mm", [0.0, 0.0, 0.0])]
    max_drift_mm = round(max(abs(a - b) for a, b in zip(actual_sorted, target_sorted)), 3)

    if span is not None:
        span.set_attribute("cad.expected_bbox_mm", str(target_sorted))
        span.set_attribute("cad.bbox_drift_mm", max_drift_mm)

    if max_drift_mm > tolerance_mm:
        msg = (
            f"Bounding-box verification failed for '{safe_part_id}': "
            f"sorted_bbox_mm={actual_sorted} misses expected {target_sorted} by "
            f"{max_drift_mm:.2f} mm (tolerance ±{tolerance_mm} mm) — "
            "check for collapsed offset() (e.g. offset(r) where 2*r >= wall thickness), "
            "missing extrusion, or unrotated gussets/features."
        )
        _raise_tool_error(msg, child_span=span, mode=mode)
    return max_drift_mm


async def _verify_compiled_stl(
    safe_part_id: str,
    stl_path: Path,
    expected_bbox_mm: list[float] | None = None,
) -> dict[str, Any]:
    """Run inline trimesh verification for v2/v3/v4 and raise diagnostics on invalid geometry."""
    with sentry_sdk.start_span(
        name="cad.verify",
        attributes={
            "sentry.op": "cad.verify",
            "cad.part_id": safe_part_id,
            "cad.mode": AGENT_MODE,
        },
    ) as verify_span:
        metrics = await asyncio.to_thread(analyze_stl, stl_path, False)
        _set_verify_span_attrs(verify_span, metrics)

        valid = (
            not metrics["is_empty"]
            and metrics["volume_mm3"] > 0
            and metrics["is_watertight"]
            and metrics["body_count"] == 1
        )
        verify_span.set_attribute("cad.verification_passed", valid)
        print(
            f"[cad_mcp] cad.verify part={safe_part_id} trace_id={verify_span.trace_id} "
            f"valid={valid} watertight={metrics['is_watertight']} bodies={metrics['body_count']} "
            f"vol={metrics['volume_mm3']} bbox={metrics['sorted_bbox_mm']}",
            flush=True,
        )

        if not valid:
            _raise_tool_error(_build_csg_diagnostics(safe_part_id, metrics), child_span=verify_span)

        if AGENT_MODE == "v4":
            validate_expected_bbox(
                safe_part_id,
                metrics,
                expected_bbox_mm,
                span=verify_span,
                tolerance_mm=BBOX_TOLERANCE_MM,
            )

        verify_span.status = "ok"
        return metrics


@mcp.tool()
async def compile_scad(
    part_id: str,
    scad_code: str,
    expected_bbox_mm: list[float] | None = None,
) -> dict[str, Any]:
    """Compile OpenSCAD 2021.01 code into an STL file in millimeters.

    Args:
        part_id: Short identifier for the part (alphanumeric, hyphens, underscores).
        scad_code: Complete OpenSCAD source code defining the 3D solid in millimeters.
        expected_bbox_mm: Optional 3-element list of target outer dimensions [X, Y, Z] in mm (checked in v4).
    """
    safe_part_id = _sanitize_part_id(part_id)
    out_dir = ARTIFACTS_DIR / AGENT_MODE
    out_dir.mkdir(parents=True, exist_ok=True)
    scad_path = out_dir / f"{safe_part_id}.scad"
    stl_path = out_dir / f"{safe_part_id}.stl"

    # Remove any stale STL so a failed or empty compile never reads old geometry.
    stl_path.unlink(missing_ok=True)

    fn_clamped = False
    max_fn_seen = 0
    code_to_write = scad_code
    timeout_s = V1_TIMEOUT_S

    if AGENT_MODE in {"v2", "v3", "v4"}:
        code_to_write, fn_clamped, max_fn_seen = _clamp_fn(scad_code, max_fn=V2_MAX_FN)
        timeout_s = V2_TIMEOUT_S

    scad_path.write_text(code_to_write, encoding="utf-8")

    with sentry_sdk.start_span(
        name="openscad.compile",
        attributes={
            "sentry.op": "subprocess.openscad",
            "cad.part_id": safe_part_id,
            "cad.mode": AGENT_MODE,
        },
    ) as compile_span:
        compile_span.set_attribute("openscad.timeout_s", timeout_s)
        compile_span.set_attribute("openscad.fn_clamped", fn_clamped)
        compile_span.set_attribute("openscad.max_fn_seen", max_fn_seen)
        compile_span.set_attribute("openscad.rlimit_as_bytes", RLIMIT_AS_BYTES)

        t0 = time.perf_counter()
        async with _OPENSCAD_SEMAPHORE:
            try:
                proc = await asyncio.to_thread(_run_openscad_sync, scad_path, stl_path, timeout_s)
            except subprocess.TimeoutExpired as exc:
                compile_ms = round((time.perf_counter() - t0) * 1000.0, 2)
                compile_span.set_attribute("openscad.compile_ms", compile_ms)
                compile_span.set_attribute("openscad.timed_out", True)
                print(
                    f"[cad_mcp] compile_scad part={safe_part_id} trace_id={compile_span.trace_id} "
                    f"timeout_s={timeout_s} ms={compile_ms}",
                    flush=True,
                )
                msg = (
                    f"OpenSCAD compilation timed out after {timeout_s}s for '{safe_part_id}'. "
                    "Reduce CGAL complexity: set $fn <= 48 (avoid $fn=128), avoid heavy nested "
                    "minkowski() calls, and use simple hull()/extrude primitives instead."
                )
                _raise_tool_error(msg, child_span=compile_span, cause=exc)

        compile_ms = round((time.perf_counter() - t0) * 1000.0, 2)
        stl_bytes = stl_path.stat().st_size if stl_path.exists() else 0
        compile_span.set_attribute("openscad.compile_ms", compile_ms)
        compile_span.set_attribute("openscad.returncode", int(proc.returncode))
        compile_span.set_attribute("openscad.stl_bytes", int(stl_bytes))

        print(
            f"[cad_mcp] compile_scad part={safe_part_id} trace_id={compile_span.trace_id} "
            f"rc={proc.returncode} ms={compile_ms} stl_bytes={stl_bytes} fn_clamped={fn_clamped}",
            flush=True,
        )

        if proc.returncode != 0:
            stderr_excerpt = (proc.stderr or "").strip()[:1500]
            msg = (
                f"OpenSCAD syntax/compile error (exit {proc.returncode}) for '{safe_part_id}': "
                f"{stderr_excerpt}"
            )
            _raise_tool_error(msg, child_span=compile_span)
        compile_span.status = "ok"

    # V1 baseline: blind 200 OK whenever OpenSCAD exits 0 (even empty/non-manifold/floating).
    if AGENT_MODE == "v1":
        return {
            "status": "ok",
            "part_id": safe_part_id,
            "scad_path": _display_path(scad_path),
            "stl_path": _display_path(stl_path),
            "compile_ms": compile_ms,
            "stl_bytes": stl_bytes,
            "openscad_stderr": (proc.stderr or "").strip()[:500],
        }

    # V2 fixed / V3 unmasked / V4 optimized: inline trimesh verification (+ bbox check in V4).
    metrics = await _verify_compiled_stl(safe_part_id, stl_path, expected_bbox_mm=expected_bbox_mm)
    return {
        "status": "ok",
        "part_id": safe_part_id,
        "scad_path": _display_path(scad_path),
        "stl_path": _display_path(stl_path),
        "compile_ms": compile_ms,
        "fn_clamped": fn_clamped,
        "metrics": metrics,
    }


@mcp.tool()
async def inspect_mesh(part_id: str) -> dict[str, Any]:
    """Inspect geometric properties of a previously compiled STL mesh.

    Args:
        part_id: Part identifier matching a prior compile_scad call.
    """
    safe_part_id = _sanitize_part_id(part_id)
    stl_path = ARTIFACTS_DIR / AGENT_MODE / f"{safe_part_id}.stl"
    include_samples = AGENT_MODE == "v1"

    with sentry_sdk.start_span(
        name="cad.verify",
        attributes={
            "sentry.op": "cad.verify",
            "cad.part_id": safe_part_id,
            "cad.mode": AGENT_MODE,
            "cad.include_samples": include_samples,
        },
    ) as verify_span:
        metrics = await asyncio.to_thread(analyze_stl, stl_path, include_samples)
        _set_verify_span_attrs(verify_span, metrics)
        verify_span.status = "ok" if metrics["exists"] and not metrics["is_empty"] else "error"
        print(
            f"[cad_mcp] inspect_mesh part={safe_part_id} trace_id={verify_span.trace_id} "
            f"samples={include_samples} watertight={metrics['is_watertight']} "
            f"bodies={metrics['body_count']} bbox={metrics['sorted_bbox_mm']}",
            flush=True,
        )

    return {
        "part_id": safe_part_id,
        "mode": AGENT_MODE,
        "metrics": metrics,
    }


def main() -> None:
    print(
        f"[cad_mcp] Starting MCPServer streamable-http on http://{MCP_HOST}:{MCP_PORT}/mcp "
        f"(mode={AGENT_MODE}, release={SENTRY_RELEASE}, sentry_sdk={sentry_sdk.VERSION}, "
        f"artifacts={ARTIFACTS_DIR})",
        flush=True,
    )
    mcp.run(transport="streamable-http", host=MCP_HOST, port=MCP_PORT)


if __name__ == "__main__":
    main()
