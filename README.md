# cad-sentry-lab

A **Parametric 3D CAD Agent** (`OpenSCAD 2021.01` + `trimesh` MCP Server) built for the **Sentry Agent Tracing Challenge** (`#sentrychallenge`). It executes 5 deterministic two-turn mechanical CAD benchmarks sequentially across **three releases** (`v1-baseline` → `v2-fixed` → `v3-unmasked`) using **Nebius Token Factory** (`deepseek-ai/DeepSeek-V4.1-Flash-1017-fast`), **`sentry-sdk 3.1.0`**, and **`mcp 2.4.0`** over Streamable HTTP.

Open the interactive 3-pane **V1 vs V2 vs V3 Three.js STL Viewer** at `index.html` (redirects cleanly to [`viewer/`](./viewer/) when served via GitHub Pages or any static HTTP server).

---

## Architecture

```text
+-----------------------------------+        Streamable HTTP (/mcp)         +-----------------------------------+
|  Agent Client (agent/runner.py)   |  ──── sentry-trace + baggage ────►    |  MCP Server (server/cad_mcp.py)   |
|                                   |                                       |                                   |
|  - AsyncOpenAI (Nebius Token Fac) |                                       |  - MCPServer (mcp==2.4.0)         |
|  - OpenAIIntegration              |                                       |  - MCPIntegration                 |
|  - Httpx2Integration              |                                       |  - StarletteIntegration           |
|  - before_send_span (USD costs)   |                                       |  - subprocess: openscad (3 GiB    |
|  - gen_ai.tool.{input,output}     |                                       |    RLIMIT_AS cap, serialized)     |
|  - isolation_scope + new_trace()  |                                       |  - trimesh inline verifier        |
|  - set_conversation_id()          |                                       |  - ToolError unmasked diagnostics |
+-----------------------------------+                                       +-----------------------------------+
                 │                                                                           │
                 └──────────────────────────► Sentry Cloud (Unified Trace) ◄─────────────────┘
```

### Key Observability Highlights
- **Single connected waterfall** per benchmark task (`gen_ai.invoke_agent` → `gen_ai.chat` → `http.client` → `mcp.server` → `subprocess.openscad` / `cad.verify`), with Turn 1 and Turn 2 grouped by `gen_ai.conversation.id`.
- **Real USD cost tracking (`before_send_span`):** Because Nebius uses Hugging Face-style model IDs that may not match Sentry's default catalog, [`agent/runner.py`](./agent/runner.py) computes `gen_ai.cost.{input_tokens,cache_read.input_tokens,output_tokens,total_tokens}` using Nebius Token Factory's per-1M rates for `deepseek-ai/DeepSeek-V4.1-Flash-1017-fast` (`$0.60` input / `$0.012` cache read / `$2.40` output).
- **Tool payload visibility:** Client-side `gen_ai.execute_tool` spans record valid JSON `gen_ai.tool.input` and `gen_ai.tool.output` payloads (truncated cleanly only above 64 KB).
- **3-release debugging story:**
  1. **`v1-baseline`:** Naive dynamic UTC timestamp/nonce system header busts Nebius implicit prefix caching (`0.00%`), `inspect_mesh` dumps 400 sample vertices + 400 normals (`~15–17 KB` per call), and `compile_scad` returns blind `200 OK` on any `openscad` exit `0`.
  2. **`v2-fixed`:** Static prefix caching (`77.46%` cache hit), pruned tool history, `$fn <= 64`, `15s` timeout, and inline `trimesh` validation cut cost by **83.0%** — **but traces caught a real `mcp 2.4.0` regression**: raising Python `ValueError` caused `MCPServer` to mask diagnostics as `"Error executing tool compile_scad"`, so `t3_cable_comb` and `t5_din_rail_clip` looped blindly for 16 tool calls each (`3/5` pass rate).
  3. **`v3-unmasked`:** Raising `ToolError` (`mcp.server.mcpserver.exceptions.ToolError`) and marking both the child and parent `mcp.server` spans as `error` unmasks full actionable OpenSCAD/CSG diagnostics to the LLM, recovering `t3_cable_comb` and `t5_din_rail_clip` (`4/5` pass rate, **5/5 watertight single-body**, **−82.5% USD cost vs V1**).

---

## V1 vs V2 vs V3 Benchmark Results

All 5 two-turn tasks ran sequentially against `deepseek-ai/DeepSeek-V4.1-Flash-1017-fast` (`max_tokens=8192`, `thinking=False`, `temperature=0.2`). Ground-truth grading in [`eval/verify_stl.py`](./eval/verify_stl.py) requires `is_watertight == True`, `body_count == 1`, `volume_mm3 > 10.0`, and sorted bounding box within `±1.5 mm`.

### Aggregate Metrics

| Metric | V1 (`cad-agent@v1-baseline`) | V2 (`cad-agent@v2-fixed`) | V3 (`cad-agent@v3-unmasked`) |
| :--- | ---: | ---: | ---: |
| `trimesh` pass rate | **5/5 (100.0%)** | **3/5 (60.0%)** | **4/5 (80.0%)** |
| Watertight / single-body / bbox OK | 5 / 5 / 5 | 4 / 3 / 3 | **5 / 5** / 4 |
| Prompt tokens | 1,212,378 | 351,477 | **330,875 (−72.7% vs V1)** |
| Cached tokens (% of prompt) | 0 (0.00%) | 272,256 (77.46%) | 246,784 (**74.59%**) |
| Output tokens | 24,360 | 34,366 | 35,017 |
| Total tokens | 1,236,738 | 385,843 | **365,892 (−70.4% vs V1)** |
| Total USD cost (`before_send_span`) | $0.785891 | $0.133278 | **$0.137457 (−82.5% vs V1)** |
| Total duration (s) | 125.15s | 127.30s | 141.99s |
| MCP tool calls (`compile` / `inspect`) | 40 (20 / 20) | 41 (41 / 0) | **37** (37 / 0) |
| Caught tool errors / timeouts | 0 / 0 | 33 / 0 (masked) | **11 / 0 (unmasked)** |
| Max `gen_ai.tool.output` size | 17,742 B | 789 B | 786 B |
| Distinct client/server `trace_id`s | 5/5 matched | 5/5 matched | **5/5 matched** |

### Per-Task Breakdown

| Task (`part_id`) | Target BBox (mm) | V1 (`v1-baseline`) | V2 (`v2-fixed`, masked) | V3 (`v3-unmasked`, `ToolError`) |
| :--- | :--- | :--- | :--- | :--- |
| `t1_l_bracket` (`nema17_l_bracket`) | `45 × 50 × 50` | **PASS** (`Y`/1/`0.00 mm`) · $0.1869 · 0.0% cache · 27.8s · 10 calls (0 err) | **PASS** (`Y`/1/`0.00 mm`) · $0.0093 · 63.9% cache · 9.4s · 2 calls (0 err) | **FAIL** (`Y`/1/`37.50 mm`, bbox `[7.5, 50, 66]`) · $0.0542 · 78.3% cache · 42.3s · 16 calls (0 err) |
| `t2_pcb_enclosure` (`esp32_case_bottom`) | `22 × 46 × 76` | **PASS** (`Y`/1/`0.00 mm`) · $0.0524 · 0.0% cache · 10.1s · 4 calls (0 err) | **PASS** (`Y`/1/`0.00 mm`) · $0.0079 · 78.1% cache · 8.8s · 2 calls (0 err) | **PASS** (`Y`/1/`0.00 mm`) · $0.0130 · 72.6% cache · 10.2s · 3 calls (1 err fixed) |
| `t3_cable_comb` (`desk_cable_clip`) | `20 × 28 × 80` | **PASS** (`Y`/1/`0.01 mm`) · $0.1028 · 0.0% cache · 22.5s · 6 calls (0 err) | **FAIL** (`N`/0/empty STL) · $0.0519 · 75.9% cache · 47.3s · 16 calls (16 blind err) | **PASS** (`Y`/1/`0.00 mm`) · $0.0168 · 69.4% cache · 27.3s · 4 calls (0 err) |
| `t4_fan_adapter` (`fan_40_to_60_duct`) | `30 × 60 × 60` | **PASS** (`Y`/1/`0.00 mm`) · $0.0563 · 0.0% cache · 17.7s · 4 calls (0 err) | **PASS** (`Y`/1/`0.00 mm`) · $0.0201 · 70.4% cache · 31.5s · 5 calls (1 err) | **PASS** (`Y`/1/`0.00 mm`) · $0.0374 · 69.8% cache · 50.3s · 10 calls (8 err fixed) |
| `t5_din_rail_clip` (`din_mount_plate`) | `14 × 42 × 48` | **PASS** (`Y`/1/`1.50 mm`) · $0.3875 · 0.0% cache · 47.0s · 16 calls (0 err) | **FAIL** (`Y`/3/`23.00 mm`) · $0.0440 · 82.7% cache · 30.3s · 16 calls (16 blind err) | **PASS** (`Y`/1/`0.00 mm`) · $0.0162 · 74.3% cache · 11.9s · 4 calls (2 err fixed) |

> **Note on `t1_l_bracket` in V3:** The model produced a watertight single-body mesh with `0` tool errors, but its outer bounding box (`7.5 × 50 × 66 mm`) drifted from the target (`45 × 50 × 50 mm`) because `compile_scad` checks *topology* (manifoldness, single body, positive volume) without target-dimension assertions. Catching that gap required the external `trimesh` ground-truth grader (`eval/verify_stl.py`).

Raw reports and meshes are preserved under [`artifacts/v1/`](./artifacts/v1/), [`artifacts/v2/`](./artifacts/v2/), and [`artifacts/v3/`](./artifacts/v3/).

---

## Reproduction

```bash
# 1. System & Python setup (Ubuntu/Debian/WSL)
sudo apt-get update && sudo apt-get install -y openscad
uv sync

# 2. Configure environment (never commit .env)
cp .env.example .env
# Fill in SENTRY_DSN, LLM_BASE_URL, LLM_API_KEY, and MODEL_ID

# 3. Verify live model ID
curl -s -H "Authorization: Bearer $LLM_API_KEY" "${LLM_BASE_URL%/}/models" | head -c 500

# 4. Run each release (start MCP server in Terminal 1, suite in Terminal 2)
# V1 baseline
AGENT_MODE=v1 SENTRY_RELEASE=cad-agent@v1-baseline uv run python server/cad_mcp.py
AGENT_MODE=v1 SENTRY_RELEASE=cad-agent@v1-baseline uv run python eval/run_suite.py

# V2 fixed (masked ValueError)
AGENT_MODE=v2 SENTRY_RELEASE=cad-agent@v2-fixed uv run python server/cad_mcp.py
AGENT_MODE=v2 SENTRY_RELEASE=cad-agent@v2-fixed uv run python eval/run_suite.py

# V3 unmasked (ToolError diagnostics)
AGENT_MODE=v3 SENTRY_RELEASE=cad-agent@v3-unmasked uv run python server/cad_mcp.py
AGENT_MODE=v3 SENTRY_RELEASE=cad-agent@v3-unmasked uv run python eval/run_suite.py

# 5. Open the 3-pane STL comparison viewer locally
python3 -m http.server 8080
# Browse to http://localhost:8080/
```

---

## Credits

Built with open-source software and open-weight models:
- **[OpenSCAD](https://openscad.org/)** (`2021.01`, CGAL kernel) — parametric 3D CSG compiler
- **[trimesh](https://trimesh.org/)** (`5.2.6`) — mesh topology analysis and deterministic grading
- **[Model Context Protocol Python SDK (`mcp`)](https://github.com/modelcontextprotocol/python-sdk)** (`2.4.0`) — Streamable HTTP `MCPServer` & `ToolError`
- **[Sentry Python SDK (`sentry-sdk`)](https://github.com/getsentry/sentry-python)** (`3.1.0`) — Agent Tracing, MCP/OpenAI/HTTPX2 integrations, and Conversations
- **[Three.js](https://threejs.org/)** (`0.170.0`) — interactive side-by-side STL comparison viewer
- **[DeepSeek](https://github.com/deepseek-ai)** (`deepseek-ai/DeepSeek-V4.1-Flash-1017-fast`) — served via Nebius Token Factory
