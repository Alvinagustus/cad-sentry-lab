"""CAD Agent runner using AsyncOpenAI (Nebius Token Factory), MCP Streamable HTTP, and Sentry 3.1.0."""

from __future__ import annotations

import hashlib
import json
import os
import time
from typing import Any

import httpx2
import sentry_sdk
from dotenv import load_dotenv
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client
from openai import AsyncOpenAI
from sentry_sdk.ai import set_conversation_id
from sentry_sdk.consts import OP
from sentry_sdk.integrations.httpx2 import Httpx2Integration
from sentry_sdk.integrations.openai import OpenAIIntegration

from agent.prompts import build_system_prompt

load_dotenv()

DEFAULT_MODEL_ID = "deepseek-ai/DeepSeek-V4.1-Flash-1017-fast"

# Verified Nebius Token Factory serverless pricing (USD per 1M tokens, Dec 2026).
NEBIUS_MODEL_RATES_PER_1M: dict[str, dict[str, float]] = {
    DEFAULT_MODEL_ID: {"input": 0.60, "cache_read": 0.012, "output": 2.40},
    "deepseek-ai/DeepSeek-V4.1-Flash-1017": {"input": 0.30, "cache_read": 0.006, "output": 1.20},
}


class TelemetryTracker:
    """Tracks span and USD cost statistics written by the before_send_span hook."""

    def __init__(self) -> None:
        self.reset()

    def reset(self) -> None:
        self.span_count: int = 0
        self.gen_ai_cost_spans: int = 0
        self.tool_spans_with_payload: int = 0
        self.max_tool_output_bytes: int = 0
        self.total_usd_cost: float = 0.0
        self.total_input_cost_usd: float = 0.0
        self.total_cache_read_cost_usd: float = 0.0
        self.total_output_cost_usd: float = 0.0
        self.trace_ids: set[str] = set()
        self.sample_cost_span: dict[str, Any] | None = None

    def record_tool_payload(self, attrs: dict[str, Any]) -> None:
        if attrs.get("sentry.op") != OP.GEN_AI_EXECUTE_TOOL:
            return
        t_in = attrs.get("gen_ai.tool.input")
        t_out = attrs.get("gen_ai.tool.output")
        if isinstance(t_in, str) and t_in and isinstance(t_out, str) and t_out:
            self.tool_spans_with_payload += 1
            out_bytes = len(t_out.encode("utf-8"))
            if out_bytes > self.max_tool_output_bytes:
                self.max_tool_output_bytes = out_bytes

    def snapshot(self) -> dict[str, Any]:
        return {
            "span_count": self.span_count,
            "gen_ai_cost_spans": self.gen_ai_cost_spans,
            "tool_spans_with_payload": self.tool_spans_with_payload,
            "max_tool_output_bytes": self.max_tool_output_bytes,
            "total_usd_cost": round(self.total_usd_cost, 8),
            "total_input_cost_usd": round(self.total_input_cost_usd, 8),
            "total_cache_read_cost_usd": round(self.total_cache_read_cost_usd, 8),
            "total_output_cost_usd": round(self.total_output_cost_usd, 8),
            "trace_ids": sorted(self.trace_ids),
            "sample_cost_span": self.sample_cost_span,
        }


TELEMETRY_TRACKER = TelemetryTracker()
_SENTRY_INITIALIZED = False


def _format_tool_payload_json(raw_text: str, max_bytes: int = 65536) -> str:
    """Return a valid JSON string for tool input/output, capping only if > max_bytes."""
    try:
        json.loads(raw_text)
        payload = raw_text
    except (TypeError, ValueError):
        payload = json.dumps({"text": str(raw_text)}, ensure_ascii=False)

    payload_bytes = len(payload.encode("utf-8"))
    if payload_bytes > max_bytes:
        return json.dumps(
            {
                "truncated": True,
                "original_bytes": payload_bytes,
                "preview": payload[:60000],
            },
            ensure_ascii=False,
        )
    return payload


def _lookup_rate(model_name: str | None) -> dict[str, float]:
    if model_name and model_name in NEBIUS_MODEL_RATES_PER_1M:
        return NEBIUS_MODEL_RATES_PER_1M[model_name]
    if model_name:
        lowered = model_name.lower()
        for key, rate in NEBIUS_MODEL_RATES_PER_1M.items():
            if key.lower() == lowered or key.split("/")[-1].lower() == lowered.split("/")[-1]:
                return rate
    env_model = os.getenv("MODEL_ID", "")
    if env_model in NEBIUS_MODEL_RATES_PER_1M:
        return NEBIUS_MODEL_RATES_PER_1M[env_model]
    return NEBIUS_MODEL_RATES_PER_1M[DEFAULT_MODEL_ID]


def compute_usd_cost(
    model_name: str | None,
    input_tokens: int,
    cache_read_tokens: int,
    output_tokens: int,
) -> tuple[float, float, float, float]:
    """Single source of truth for Nebius USD costs: (input, cache_read, output, total)."""
    rate = _lookup_rate(model_name)
    uncached_in = max(0, input_tokens - cache_read_tokens)
    cost_in = (uncached_in / 1_000_000.0) * rate["input"]
    cost_cache = (cache_read_tokens / 1_000_000.0) * rate["cache_read"]
    cost_out = (output_tokens / 1_000_000.0) * rate["output"]
    return cost_in, cost_cache, cost_out, cost_in + cost_cache + cost_out


def _as_nonneg_int(val: Any) -> int:
    if isinstance(val, bool) or val is None:
        return 0
    if isinstance(val, (int, float)):
        return max(0, int(val))
    try:
        return max(0, int(val))
    except (TypeError, ValueError):
        return 0


def require_env(*keys: str) -> dict[str, str]:
    """Return non-empty env vars or raise a clear RuntimeError pointing to .env.example."""
    missing = [k for k in keys if not (os.getenv(k) or "").strip()]
    if missing:
        joined = ", ".join(missing)
        raise RuntimeError(
            f"Missing required environment variable(s): {joined}. "
            "Copy .env.example to .env and fill in the required keys before running."
        )
    return {k: os.environ[k].strip() for k in keys}


def attach_nebius_costs(span: dict[str, Any], hint: dict[str, Any]) -> dict[str, Any]:
    """before_send_span hook: attach USD gen_ai.cost.* attributes for Nebius models."""
    del hint
    TELEMETRY_TRACKER.span_count += 1
    trace_id = span.get("trace_id")
    if trace_id:
        TELEMETRY_TRACKER.trace_ids.add(str(trace_id))

    attrs = span.get("attributes")
    if not isinstance(attrs, dict):
        return span

    TELEMETRY_TRACKER.record_tool_payload(attrs)

    in_tokens = _as_nonneg_int(attrs.get("gen_ai.usage.input_tokens"))
    out_tokens = _as_nonneg_int(attrs.get("gen_ai.usage.output_tokens"))
    cached_tokens = _as_nonneg_int(attrs.get("gen_ai.usage.cache_read.input_tokens"))
    if in_tokens == 0 and out_tokens == 0 and cached_tokens == 0:
        return span

    model_name = (
        attrs.get("gen_ai.response.model")
        or attrs.get("gen_ai.request.model")
        or os.getenv("MODEL_ID")
    )
    cost_input, cost_cache_read, cost_output, cost_total = compute_usd_cost(
        str(model_name) if model_name else None, in_tokens, cached_tokens, out_tokens
    )

    attrs["gen_ai.cost.cache_read.input_tokens"] = round(cost_cache_read, 8)
    attrs["gen_ai.cost.input_tokens"] = round(cost_input + cost_cache_read, 8)
    attrs["gen_ai.cost.output_tokens"] = round(cost_output, 8)
    attrs["gen_ai.cost.total_tokens"] = round(cost_total, 8)
    span["attributes"] = attrs

    TELEMETRY_TRACKER.gen_ai_cost_spans += 1
    TELEMETRY_TRACKER.total_input_cost_usd += cost_input + cost_cache_read
    TELEMETRY_TRACKER.total_cache_read_cost_usd += cost_cache_read
    TELEMETRY_TRACKER.total_output_cost_usd += cost_output
    TELEMETRY_TRACKER.total_usd_cost += cost_total
    if TELEMETRY_TRACKER.sample_cost_span is None:
        TELEMETRY_TRACKER.sample_cost_span = {
            "name": span.get("name"),
            "trace_id": trace_id,
            "model": model_name,
            "input_tokens": in_tokens,
            "cache_read_tokens": cached_tokens,
            "output_tokens": out_tokens,
            "gen_ai.cost.input_tokens": attrs["gen_ai.cost.input_tokens"],
            "gen_ai.cost.cache_read.input_tokens": attrs["gen_ai.cost.cache_read.input_tokens"],
            "gen_ai.cost.output_tokens": attrs["gen_ai.cost.output_tokens"],
            "gen_ai.cost.total_tokens": attrs["gen_ai.cost.total_tokens"],
        }

    return span


def init_agent_sentry(mode: str, release: str) -> None:
    """Initialize Sentry SDK 3.x once for the agent runner process."""
    global _SENTRY_INITIALIZED
    if _SENTRY_INITIALIZED:
        return

    sentry_sdk.init(
        dsn=os.getenv("SENTRY_DSN"),
        release=release,
        environment=mode,
        traces_sample_rate=1.0,
        integrations=[OpenAIIntegration(), Httpx2Integration()],
        data_collection={
            "gen_ai": {"inputs": True, "outputs": True},
            "mcp": {"inputs": True, "outputs": True},
        },
        before_send_span=attach_nebius_costs,
    )
    _SENTRY_INITIALIZED = True


def prune_history_v2(messages: list[dict[str, Any]], keep_last: int = 2) -> list[dict[str, Any]]:
    """Return a copy of messages keeping only the last `keep_last` tool payloads verbatim."""
    tool_indices = [idx for idx, msg in enumerate(messages) if msg.get("role") == "tool"]
    stale_indices = set(tool_indices[:-keep_last]) if len(tool_indices) > keep_last else set()
    if not stale_indices:
        return [dict(m) for m in messages]

    pruned: list[dict[str, Any]] = []
    for idx, msg in enumerate(messages):
        copied = dict(msg)
        if idx in stale_indices:
            copied["content"] = "[pruned older tool output]"
        pruned.append(copied)
    return pruned


def _mcp_tool_to_openai_schema(tool: Any) -> dict[str, Any]:
    parameters = (
        getattr(tool, "inputSchema", None)
        or getattr(tool, "input_schema", None)
        or {"type": "object", "properties": {}}
    )
    return {
        "type": "function",
        "function": {
            "name": getattr(tool, "name", ""),
            "description": getattr(tool, "description", "") or "",
            "parameters": parameters,
        },
    }


def _extract_mcp_result_text(result: Any) -> tuple[str, bool]:
    is_error = bool(getattr(result, "isError", False) or getattr(result, "is_error", False))
    structured = getattr(result, "structuredContent", None)
    if structured is None:
        structured = getattr(result, "structured_content", None)

    texts = [
        str(getattr(block, "text", None) if getattr(block, "text", None) is not None else block["text"])
        for block in (getattr(result, "content", None) or [])
        if getattr(block, "text", None) is not None or (isinstance(block, dict) and "text" in block)
    ]
    if texts:
        return "\n".join(texts), is_error
    if structured is not None:
        return json.dumps(structured), is_error
    return "", is_error


DUPLICATE_TOOL_BLOCK_MESSAGE = (
    "Duplicate tool call blocked: identical arguments were already compiled in this turn. "
    "Either modify the OpenSCAD geometry to fix any remaining issue or finish your response "
    "without calling compile_scad again."
)


def build_request_messages(
    messages: list[dict[str, Any]],
    mode: str,
    *,
    turn_idx: int = 1,
    step_idx: int = 1,
) -> list[dict[str, Any]]:
    """Build LLM request messages for the active release mode.

    - v1: mutates dynamic system header at index 0 (busts KV cache), keeps full history.
    - v2/v3: prunes tool outputs older than the last 2 tool messages.
    - v4: strictly append-only (preserves Nebius implicit KV prefix cache).
    """
    normalized = mode.strip().lower()
    if normalized == "v1":
        messages[0] = {
            "role": "system",
            "content": build_system_prompt(mode, turn_index=turn_idx, step_index=step_idx),
        }
        return messages
    if normalized == "v4":
        return messages
    return prune_history_v2(messages, keep_last=2)


def _canonical_args_hash(parsed_args: dict[str, Any]) -> str:
    canonical = json.dumps(parsed_args, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


async def _execute_tool_call(
    session: ClientSession,
    tc: Any,
    *,
    conversation_id: str,
    task_id: str,
    part_id: str,
    mode: str,
    turn_idx: int,
    step_idx: int,
    trace_id: str | None,
    seen_tool_hashes: dict[tuple[str, str], str] | None = None,
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Execute one MCP tool call inside a traced gen_ai.execute_tool span."""
    t_name = tc.function.name
    raw_args = tc.function.arguments or "{}"
    try:
        parsed_args = json.loads(raw_args)
        if not isinstance(parsed_args, dict):
            parsed_args = {}
    except json.JSONDecodeError:
        parsed_args = {}

    tool_input_json = _format_tool_payload_json(
        raw_args if raw_args.strip() else json.dumps(parsed_args, ensure_ascii=False)
    )
    tool_t0 = time.perf_counter()
    args_key = (t_name, _canonical_args_hash(parsed_args))
    is_duplicate = (
        mode == "v4" and seen_tool_hashes is not None and args_key in seen_tool_hashes
    )

    with sentry_sdk.start_span(
        name=f"execute_tool {t_name}",
        attributes={
            "sentry.op": OP.GEN_AI_EXECUTE_TOOL,
            "gen_ai.operation.name": "execute_tool",
            "gen_ai.tool.name": t_name,
            "gen_ai.tool.input": tool_input_json,
            "gen_ai.tool.call.arguments": tool_input_json,
            "gen_ai.conversation.id": conversation_id,
            "cad.task_id": task_id,
            "cad.part_id": part_id,
            "cad.mode": mode,
        },
    ) as tool_span:
        if is_duplicate:
            result_text = DUPLICATE_TOOL_BLOCK_MESSAGE
            is_error = True
            tool_span.set_attribute("cad.duplicate_call", True)
        else:
            try:
                result = await session.call_tool(t_name, parsed_args)
                result_text, is_error = _extract_mcp_result_text(result)
            except Exception as exc:
                result_text = f"MCP tool call exception: {type(exc).__name__}: {exc}"
                is_error = True
            if mode == "v4" and seen_tool_hashes is not None:
                seen_tool_hashes[args_key] = result_text

        tool_output_json = _format_tool_payload_json(result_text)
        tool_ms = round((time.perf_counter() - tool_t0) * 1000.0, 2)
        payload_chars = len(result_text)
        is_timeout = "timed out" in result_text.lower()

        tool_span.set_attribute("gen_ai.tool.output", tool_output_json)
        tool_span.set_attribute("gen_ai.tool.call.result", tool_output_json)
        tool_span.set_attribute("mcp.tool.result.is_error", is_error)
        tool_span.set_attribute("cad.tool_payload_chars", payload_chars)
        tool_span.set_attribute("cad.tool_latency_ms", tool_ms)
        tool_span.status = "error" if is_error else "ok"

    event = {
        "turn": turn_idx,
        "step": step_idx,
        "tool": t_name,
        "is_error": is_error,
        "is_timeout": is_timeout,
        "is_duplicate": is_duplicate,
        "latency_ms": tool_ms,
        "payload_chars": payload_chars,
        "input_bytes": len(tool_input_json.encode("utf-8")),
        "output_bytes": len(tool_output_json.encode("utf-8")),
        "trace_id": trace_id,
        "excerpt": result_text[:280],
    }
    tool_msg = {
        "role": "tool",
        "tool_call_id": tc.id,
        "name": t_name,
        "content": result_text,
    }
    return event, tool_msg


async def _run_turn(
    client: AsyncOpenAI,
    session: ClientSession,
    openai_tools: list[dict[str, Any]],
    messages: list[dict[str, Any]],
    *,
    user_prompt: str,
    turn_idx: int,
    mode: str,
    model_id: str,
    conversation_id: str,
    task_id: str,
    part_id: str,
    max_steps_per_turn: int,
) -> tuple[dict[str, Any], list[dict[str, Any]], dict[str, Any]]:
    """Run one conversational turn sequentially and return (turn_summary, tool_events, stats)."""
    turn_start = time.perf_counter()
    messages.append({"role": "user", "content": user_prompt})
    turn_events: list[dict[str, Any]] = []
    seen_tool_hashes: dict[tuple[str, str], str] = {}
    stats = {
        "llm_calls": 0,
        "prompt_tokens": 0,
        "cached_tokens": 0,
        "completion_tokens": 0,
        "total_tokens": 0,
        "cost_usd": 0.0,
    }
    turn_text = ""
    turn_steps = 0
    last_finish_reason: str | None = None

    with sentry_sdk.start_span(
        name=f"invoke_agent cad-agent ({task_id} turn {turn_idx})",
        attributes={
            "sentry.op": OP.GEN_AI_INVOKE_AGENT,
            "gen_ai.operation.name": "invoke_agent",
            "gen_ai.agent.name": "cad-agent",
            "gen_ai.conversation.id": conversation_id,
            "gen_ai.request.model": model_id,
            "cad.task_id": task_id,
            "cad.part_id": part_id,
            "cad.mode": mode,
            "cad.turn_index": turn_idx,
        },
    ) as agent_span:
        turn_trace_id = agent_span.trace_id

        for step_idx in range(1, max_steps_per_turn + 1):
            turn_steps = step_idx
            request_messages = build_request_messages(
                messages, mode, turn_idx=turn_idx, step_idx=step_idx
            )

            response = await client.chat.completions.create(
                model=model_id,
                messages=request_messages,
                tools=openai_tools,
                tool_choice="auto",
                temperature=0.2,
                max_tokens=8192,
                extra_body={"chat_template_kwargs": {"thinking": False}},
            )
            stats["llm_calls"] += 1

            usage = getattr(response, "usage", None)
            if usage is not None:
                p_tok = _as_nonneg_int(getattr(usage, "prompt_tokens", 0))
                c_tok = _as_nonneg_int(getattr(usage, "completion_tokens", 0))
                t_tok = _as_nonneg_int(getattr(usage, "total_tokens", 0))
                p_details = getattr(usage, "prompt_tokens_details", None)
                cached_tok = _as_nonneg_int(
                    getattr(p_details, "cached_tokens", 0) if p_details is not None else 0
                )
                _, _, _, call_cost = compute_usd_cost(model_id, p_tok, cached_tok, c_tok)
                stats["prompt_tokens"] += p_tok
                stats["cached_tokens"] += cached_tok
                stats["completion_tokens"] += c_tok
                stats["total_tokens"] += t_tok or (p_tok + c_tok)
                stats["cost_usd"] += call_cost

            choice = response.choices[0]
            last_finish_reason = choice.finish_reason
            assistant_msg = choice.message
            assistant_content = assistant_msg.content or ""
            tool_calls = list(assistant_msg.tool_calls or [])

            assistant_entry: dict[str, Any] = {"role": "assistant", "content": assistant_content}
            if tool_calls:
                assistant_entry["tool_calls"] = [
                    {
                        "id": tc.id,
                        "type": "function",
                        "function": {"name": tc.function.name, "arguments": tc.function.arguments},
                    }
                    for tc in tool_calls
                ]
            messages.append(assistant_entry)

            if not tool_calls:
                turn_text = assistant_content
                break

            for tc in tool_calls:
                event, tool_msg = await _execute_tool_call(
                    session,
                    tc,
                    conversation_id=conversation_id,
                    task_id=task_id,
                    part_id=part_id,
                    mode=mode,
                    turn_idx=turn_idx,
                    step_idx=step_idx,
                    trace_id=turn_trace_id,
                    seen_tool_hashes=seen_tool_hashes if mode == "v4" else None,
                )
                turn_events.append(event)
                messages.append(tool_msg)
        else:
            turn_text = f"[max_steps_per_turn={max_steps_per_turn} reached]"

        turn_tool_errors = sum(1 for e in turn_events if e["is_error"])
        agent_span.set_attribute("cad.turn_steps", turn_steps)
        agent_span.set_attribute("cad.turn_tool_calls", len(turn_events))
        agent_span.set_attribute("cad.turn_tool_errors", turn_tool_errors)
        agent_span.status = "ok"

    summary = {
        "turn": turn_idx,
        "trace_id": turn_trace_id,
        "steps": turn_steps,
        "tool_calls": len(turn_events),
        "tool_errors": turn_tool_errors,
        "finish_reason": last_finish_reason,
        "duration_s": round(time.perf_counter() - turn_start, 3),
        "assistant_excerpt": turn_text[:500],
    }
    return summary, turn_events, stats


async def run_task(
    task: dict[str, Any],
    mode: str,
    mcp_url: str,
    model_id: str,
    run_tag: str,
    max_steps_per_turn: int = 8,
) -> dict[str, Any]:
    """Run one two-turn benchmark task sequentially against the MCP Streamable HTTP server."""
    task_id = task["id"]
    part_id = task["part_id"]
    conversation_id = f"{mode}-{task_id}-{run_tag}"

    env = require_env("LLM_BASE_URL", "LLM_API_KEY")
    client = AsyncOpenAI(
        base_url=env["LLM_BASE_URL"],
        api_key=env["LLM_API_KEY"],
    )

    task_start = time.perf_counter()
    trace_ids: list[str] = []
    turn_summaries: list[dict[str, Any]] = []
    tool_events: list[dict[str, Any]] = []
    totals = {
        "llm_calls": 0,
        "prompt_tokens": 0,
        "cached_tokens": 0,
        "completion_tokens": 0,
        "total_tokens": 0,
        "cost_usd": 0.0,
    }
    task_error: str | None = None
    messages: list[dict[str, Any]] = [
        {"role": "system", "content": build_system_prompt(mode, turn_index=1, step_index=1)}
    ]

    try:
        with sentry_sdk.isolation_scope() as iso_scope:
            sentry_sdk.new_trace()
            iso_scope.set_user({"id": "benchmark-runner", "username": f"cad-agent-{mode}"})
            iso_scope.set_conversation_id(conversation_id)
            with sentry_sdk.new_scope():
                set_conversation_id(conversation_id)
                async with httpx2.AsyncClient(timeout=httpx2.Timeout(30.0, read=300.0)) as http_client:
                    async with streamable_http_client(mcp_url, http_client=http_client) as (read_s, write_s):
                        async with ClientSession(read_s, write_s) as session:
                            await session.initialize()
                            openai_tools = [
                                _mcp_tool_to_openai_schema(t) for t in (await session.list_tools()).tools
                            ]
                            for turn_idx, user_prompt in enumerate(task["turns"], start=1):
                                summary, events, stats = await _run_turn(
                                    client,
                                    session,
                                    openai_tools,
                                    messages,
                                    user_prompt=user_prompt,
                                    turn_idx=turn_idx,
                                    mode=mode,
                                    model_id=model_id,
                                    conversation_id=conversation_id,
                                    task_id=task_id,
                                    part_id=part_id,
                                    max_steps_per_turn=max_steps_per_turn,
                                )
                                turn_summaries.append(summary)
                                tool_events.extend(events)
                                if summary["trace_id"] and summary["trace_id"] not in trace_ids:
                                    trace_ids.append(summary["trace_id"])
                                for k in totals:
                                    totals[k] += stats[k]
    except Exception as exc:
        task_error = f"{type(exc).__name__}: {exc}"
    finally:
        await client.close()

    prompt_tokens = totals["prompt_tokens"]
    cached_tokens = totals["cached_tokens"]
    cache_hit_pct = round((cached_tokens / prompt_tokens) * 100.0, 2) if prompt_tokens > 0 else 0.0

    return {
        "task_id": task_id,
        "part_id": part_id,
        "conversation_id": conversation_id,
        "mode": mode,
        "model_id": model_id,
        "duration_s": round(time.perf_counter() - task_start, 3),
        "error": task_error,
        "trace_id": trace_ids[0] if trace_ids else None,
        "trace_ids": trace_ids,
        "llm_calls": totals["llm_calls"],
        "tool_calls": len(tool_events),
        "compile_scad_calls": sum(1 for e in tool_events if e["tool"] == "compile_scad"),
        "inspect_mesh_calls": sum(1 for e in tool_events if e["tool"] == "inspect_mesh"),
        "tool_errors": sum(1 for e in tool_events if e["is_error"]),
        "tool_timeouts": sum(1 for e in tool_events if e["is_timeout"]),
        "tool_payload_chars": sum(e["payload_chars"] for e in tool_events),
        "usage": {
            "prompt_tokens": prompt_tokens,
            "cached_tokens": cached_tokens,
            "cache_hit_pct": cache_hit_pct,
            "completion_tokens": totals["completion_tokens"],
            "total_tokens": totals["total_tokens"],
            "estimated_cost_usd": round(totals["cost_usd"], 8),
        },
        "turns": turn_summaries,
        "tool_events": tool_events,
    }
