"""Offline verification smoke tests for telemetry hooks, history pruning, and artifact integrity."""

from __future__ import annotations

import asyncio
import json
from pathlib import Path
from types import SimpleNamespace

import pytest
import sentry_sdk
from mcp.server.mcpserver.exceptions import ToolError

from agent.runner import (
    DEFAULT_MODEL_ID,
    DUPLICATE_TOOL_BLOCK_MESSAGE,
    TELEMETRY_TRACKER,
    _execute_tool_call,
    attach_nebius_costs,
    build_request_messages,
    compute_usd_cost,
    prune_history_v2,
    require_env,
)
from server.cad_mcp import validate_expected_bbox

REPO_ROOT = Path(__file__).resolve().parent.parent


def test_compute_usd_cost_and_attach_nebius_costs_spec_compliance() -> None:
    """Verify gen_ai.cost.input_tokens includes cache-read cost per Sentry Model Costs spec."""
    TELEMETRY_TRACKER.reset()
    in_tok = 10_000
    cached_tok = 7_500
    out_tok = 2_000

    cost_in, cost_cache, cost_out, cost_total = compute_usd_cost(
        DEFAULT_MODEL_ID, in_tok, cached_tok, out_tok
    )
    assert cost_in > 0
    assert cost_cache > 0
    assert cost_out > 0
    assert pytest.approx(cost_total, rel=1e-9) == cost_in + cost_cache + cost_out

    span = {
        "name": f"chat {DEFAULT_MODEL_ID}",
        "trace_id": "11111111111111111111111111111111",
        "attributes": {
            "gen_ai.request.model": DEFAULT_MODEL_ID,
            "gen_ai.usage.input_tokens": in_tok,
            "gen_ai.usage.cache_read.input_tokens": cached_tok,
            "gen_ai.usage.output_tokens": out_tok,
        },
    }
    updated = attach_nebius_costs(span, {})
    attrs = updated["attributes"]

    assert attrs["gen_ai.cost.cache_read.input_tokens"] == round(cost_cache, 8)
    assert attrs["gen_ai.cost.input_tokens"] == round(cost_in + cost_cache, 8)
    assert attrs["gen_ai.cost.output_tokens"] == round(cost_out, 8)
    assert attrs["gen_ai.cost.total_tokens"] == round(cost_in + cost_cache + cost_out, 8)
    assert TELEMETRY_TRACKER.gen_ai_cost_spans == 1


def test_attach_nebius_costs_ignores_zero_token_spans() -> None:
    """Spans without token usage must pass through untouched without cost attributes."""
    TELEMETRY_TRACKER.reset()
    span = {
        "name": "execute_tool compile_scad",
        "trace_id": "22222222222222222222222222222222",
        "attributes": {
            "sentry.op": "gen_ai.execute_tool",
            "gen_ai.tool.name": "compile_scad",
            "gen_ai.tool.input": '{"part_id":"test"}',
            "gen_ai.tool.output": '{"status":"ok"}',
        },
    }
    updated = attach_nebius_costs(span, {})
    assert "gen_ai.cost.total_tokens" not in updated["attributes"]
    assert "gen_ai.cost.input_tokens" not in updated["attributes"]
    assert TELEMETRY_TRACKER.gen_ai_cost_spans == 0
    assert TELEMETRY_TRACKER.tool_spans_with_payload == 1


def test_prune_history_v2_keeps_only_last_two_tool_messages() -> None:
    """Older tool outputs are replaced with a stub while last 2 tool outputs stay verbatim."""
    messages = [
        {"role": "system", "content": "static system prompt"},
        {"role": "user", "content": "turn 1"},
        {"role": "tool", "name": "compile_scad", "content": "tool-1-payload"},
        {"role": "tool", "name": "compile_scad", "content": "tool-2-payload"},
        {"role": "assistant", "content": "turn 1 done"},
        {"role": "user", "content": "turn 2"},
        {"role": "tool", "name": "compile_scad", "content": "tool-3-payload"},
        {"role": "tool", "name": "compile_scad", "content": "tool-4-payload"},
    ]
    pruned = prune_history_v2(messages, keep_last=2)

    assert pruned[0]["content"] == "static system prompt"
    assert pruned[2]["content"] == "[pruned older tool output]"
    assert pruned[3]["content"] == "[pruned older tool output]"
    assert pruned[6]["content"] == "tool-3-payload"
    assert pruned[7]["content"] == "tool-4-payload"
    # Original list must not be mutated
    assert messages[2]["content"] == "tool-1-payload"


def test_require_env_raises_clear_runtime_error(monkeypatch: pytest.MonkeyPatch) -> None:
    """Missing env keys raise a clear RuntimeError referencing .env.example."""
    monkeypatch.delenv("CAD_SENTRY_TEST_MISSING_KEY", raising=False)
    with pytest.raises(RuntimeError, match=r"CAD_SENTRY_TEST_MISSING_KEY.*\.env\.example"):
        require_env("CAD_SENTRY_TEST_MISSING_KEY")


@pytest.mark.parametrize(
    ("mode", "expected_stl_count", "absent_parts"),
    [
        ("v1", 5, set()),
        ("v2", 4, {"desk_cable_clip"}),
        ("v3", 5, set()),
        ("v4", 5, set()),
    ],
)
def test_committed_artifacts_integrity(
    mode: str, expected_stl_count: int, absent_parts: set[str]
) -> None:
    """All committed eval_report.json files parse cleanly and match STL presence on disk."""
    mode_dir = REPO_ROOT / "artifacts" / mode
    report_path = mode_dir / "eval_report.json"
    assert report_path.exists(), f"Missing {report_path}"

    report = json.loads(report_path.read_text(encoding="utf-8"))
    tasks = report["tasks"]
    assert len(tasks) == 5

    stl_present = 0
    for task in tasks:
        part_id = task["part_id"]
        stl_path = mode_dir / f"{part_id}.stl"
        reported_exists = bool(task["grade"]["metrics"]["exists"])

        if part_id in absent_parts:
            assert not stl_path.exists()
            assert reported_exists is False
        else:
            assert stl_path.exists() and stl_path.stat().st_size > 0
            assert reported_exists is True
            stl_present += 1

    assert stl_present == expected_stl_count


def test_v4_append_only_messages_preserves_older_tool_outputs() -> None:
    """v4 keeps messages strictly append-only (no mutation of older tool messages)."""
    messages = [
        {"role": "system", "content": "static system prompt"},
        {"role": "user", "content": "turn 1"},
        {"role": "tool", "name": "compile_scad", "content": "tool-1-payload"},
        {"role": "tool", "name": "compile_scad", "content": "tool-2-payload"},
        {"role": "tool", "name": "compile_scad", "content": "tool-3-payload"},
    ]
    v4_msgs = build_request_messages(messages, mode="v4")
    v3_msgs = build_request_messages(messages, mode="v3")

    assert v4_msgs[2]["content"] == "tool-1-payload"
    assert v4_msgs[3]["content"] == "tool-2-payload"
    assert v4_msgs[4]["content"] == "tool-3-payload"
    assert v3_msgs[2]["content"] == "[pruned older tool output]"


def test_v4_expected_bbox_validation_raises_and_passes() -> None:
    """v4 semantic bbox check raises ToolError when drift > 1.5 mm and passes when <= 1.5 mm."""
    class _DummySpan:
        def __init__(self) -> None:
            self.attrs: dict[str, object] = {}
            self.status: str | None = None

        def set_attribute(self, k: str, v: object) -> None:
            self.attrs[k] = v

    # Drift 37.5 mm (reproduces V3 t1_l_bracket collapsed faceplate) -> ToolError
    bad_span = _DummySpan()
    with pytest.raises(ToolError, match=r"misses expected \[45\.0, 50\.0, 50\.0\] by 37\.50 mm"):
        validate_expected_bbox(
            "nema17_l_bracket",
            {"sorted_bbox_mm": [7.5, 50.0, 66.0]},
            [50, 50, 45],
            span=bad_span,
            mode="v4",
        )
    assert bad_span.status == "error"
    assert bad_span.attrs["cad.bbox_drift_mm"] == 37.5

    # Drift 0.5 mm (within ±1.5 mm) -> passes
    ok_span = _DummySpan()
    drift = validate_expected_bbox(
        "nema17_l_bracket",
        {"sorted_bbox_mm": [45.0, 49.5, 50.0]},
        [50, 50, 45],
        span=ok_span,
        mode="v4",
    )
    assert drift == 0.5
    assert ok_span.status is None
    assert ok_span.attrs["cad.expected_bbox_mm"] == "[45.0, 50.0, 50.0]"


def test_v4_duplicate_tool_call_circuit_breaker(monkeypatch: pytest.MonkeyPatch) -> None:
    """Identical tool args in the same turn are blocked in v4 with cad.duplicate_call=True."""
    captured_spans: list[dict[str, object]] = []

    class _FakeSpan:
        def __init__(self, name: str, attributes: dict[str, object] | None = None) -> None:
            self.name = name
            self.attrs = dict(attributes or {})
            self.status: str | None = None

        def __enter__(self) -> "_FakeSpan":
            return self

        def __exit__(self, *args: object) -> None:
            captured_spans.append({"name": self.name, "status": self.status, "attrs": self.attrs})

        def set_attribute(self, k: str, v: object) -> None:
            self.attrs[k] = v

    monkeypatch.setattr(
        sentry_sdk,
        "start_span",
        lambda name, attributes=None, **kw: _FakeSpan(name, attributes),
    )

    class _FakeSession:
        def __init__(self) -> None:
            self.calls = 0

        async def call_tool(self, name: str, args: dict[str, object]) -> object:
            self.calls += 1
            return SimpleNamespace(
                is_error=False,
                content=[SimpleNamespace(text='{"status":"ok"}')],
                structured_content=None,
            )

    session = _FakeSession()
    seen: dict[tuple[str, str], str] = {}

    tc1 = SimpleNamespace(
        id="call_1",
        function=SimpleNamespace(name="compile_scad", arguments='{"part_id":"p1","scad_code":"cube(10);"}'),
    )
    # Different key order, identical canonical payload
    tc2 = SimpleNamespace(
        id="call_2",
        function=SimpleNamespace(name="compile_scad", arguments='{"scad_code":"cube(10);","part_id":"p1"}'),
    )

    ev1, msg1 = asyncio.run(
        _execute_tool_call(
            session,  # type: ignore[arg-type]
            tc1,
            conversation_id="conv-v4",
            task_id="t1",
            part_id="p1",
            mode="v4",
            turn_idx=1,
            step_idx=1,
            trace_id="aaaa",
            seen_tool_hashes=seen,
        )
    )
    ev2, msg2 = asyncio.run(
        _execute_tool_call(
            session,  # type: ignore[arg-type]
            tc2,
            conversation_id="conv-v4",
            task_id="t1",
            part_id="p1",
            mode="v4",
            turn_idx=1,
            step_idx=2,
            trace_id="aaaa",
            seen_tool_hashes=seen,
        )
    )

    assert session.calls == 1
    assert ev1["is_duplicate"] is False and ev1["is_error"] is False
    assert ev2["is_duplicate"] is True and ev2["is_error"] is True
    assert msg2["content"] == DUPLICATE_TOOL_BLOCK_MESSAGE
    assert captured_spans[1]["status"] == "error"
    assert captured_spans[1]["attrs"]["cad.duplicate_call"] is True
    assert captured_spans[1]["attrs"]["mcp.tool.result.is_error"] is True

