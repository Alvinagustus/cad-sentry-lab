"""Offline verification smoke tests for telemetry hooks, history pruning, and artifact integrity."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from agent.runner import (
    DEFAULT_MODEL_ID,
    TELEMETRY_TRACKER,
    attach_nebius_costs,
    compute_usd_cost,
    prune_history_v2,
    require_env,
)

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
