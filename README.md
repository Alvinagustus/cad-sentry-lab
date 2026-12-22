# cad-sentry-lab

[![Live 3D STL Viewer](https://img.shields.io/badge/Live%203D%20Viewer-GitHub%20Pages-3fb950?style=flat-square&logo=threedotjs)](https://alvinagustus.github.io/cad-sentry-lab/)
[![Sentry SDK](https://img.shields.io/badge/sentry--sdk-3.1.0-362D59?style=flat-square&logo=sentry)](https://docs.sentry.io/platforms/python/)
[![MCP](https://img.shields.io/badge/mcp-2.4.0%20Streamable%20HTTP-58a6ff?style=flat-square)](https://github.com/modelcontextprotocol/python-sdk)
[![Python](https://img.shields.io/badge/Python-3.12+-3776AB?style=flat-square&logo=python&logoColor=white)](https://www.python.org/)
[![OpenSCAD](https://img.shields.io/badge/OpenSCAD-2021.01%20CGAL-d29922?style=flat-square)](https://openscad.org/)

**A Parametric 3D CAD MCP Agent (`OpenSCAD` + `trimesh`) instrumented end-to-end with Sentry Agent Tracing 3.x and Nebius Token Factory**, built for the **Sentry Agent Tracing Challenge** (`#sentrychallenge`).

It runs 5 deterministic two-turn mechanical CAD benchmarks sequentially across **three real releases** (`v1-baseline` → `v2-fixed` → `v3-unmasked`) — capturing not only an **82.5% cost reduction**, but also a genuine `mcp 2.4.0` error-masking regression caught via Sentry traces and fixed in V3.

> **[Launch the Live 3-Pane V1 vs V2 vs V3 Three.js STL Viewer →](https://alvinagustus.github.io/cad-sentry-lab/)**
> Compare every generated `.stl` mesh side-by-side with synchronized orbiting, wireframe & bounding-box overlays, and live `eval_report.json` metrics. Try switching to **`t3_cable_comb`** or **`t5_din_rail_clip`** to see V2's masked-error failure next to V3's self-repaired mesh, and **`t1_l_bracket`** to see V3's watertight-but-misdimensioned finding.

---

## Headline Results (V1 → V3)

| Metric | V1 (`v1-baseline`) | V3 (`v3-unmasked`) | Change |
| :--- | ---: | ---: | ---: |
| **Total USD Cost** (`before_send_span`) | $0.785891 | **$0.137457** | **−82.5%** |
| **Total Tokens** (5 two-turn tasks) | 1,236,738 | **365,892** | **−70.4%** |
| **Prompt Cache Hit Rate** (Nebius) | 0.00% | **74.59%** | **+74.6 pp** |
| **Max `gen_ai.tool.output` Payload** | 17,742 B | **786 B** | **−95.6%** |
| **Watertight Single-Body Meshes** | 5 / 5 | **5 / 5** | Maintained |
| **Client ↔ Server Trace Linkage** | 5 / 5 | **5 / 5** | 100% connected |

---

## Architecture

Two independent processes communicate over **MCP Streamable HTTP** (`/mcp`) so Sentry's `sentry-trace` and `baggage` headers propagate from the agent client through `httpx2` into the Starlette/MCP server, connecting LLM inference, MCP tool calls, CPU-bound `openscad` CGAL compilation, and `trimesh` geometry verification into **one unified waterfall trace per task**.

```mermaid
flowchart LR
    subgraph Client["Agent Client — agent/runner.py"]
        A["gen_ai.invoke_agent\nisolation_scope + new_trace()"]
        B["gen_ai.chat\nAsyncOpenAI + OpenAIIntegration\n(Nebius DeepSeek-V4.1-Flash)"]
        C["gen_ai.execute_tool\ngen_ai.tool.{input,output}\nHttpx2Integration"]
        H["before_send_span\ncompute_usd_cost() -> USD"]
        A --> B
        A --> C
        B -.-> H
    end

    subgraph Server["MCP Server — server/cad_mcp.py"]
        M["mcp.server\nMCPServer (mcp==2.4.0)\nMCPIntegration + StarletteIntegration"]
        O["subprocess.openscad\nOpenSCAD 2021.01\n3 GiB RLIMIT_AS + asyncio.Lock"]
        V["cad.verify\ntrimesh inline topology check\nToolError (v3) / ValueError (v2)"]
        M --> O --> V
    end

    C -- "Streamable HTTP (/mcp)\nsentry-trace + baggage" --> M
    Client -- "Traces, Costs, Conversations" --> S[("Sentry Cloud\nAI Agents Dashboards")]
    Server -- "MCP, OpenSCAD & Verify Spans" --> S
```

---

## The 3-Release Debugging Story

All three releases run the exact same 5 two-turn mechanical CAD prompts in [`benchmarks/tasks.json`](./benchmarks/tasks.json) against `deepseek-ai/DeepSeek-V4.1-Flash-1017-fast` (`max_tokens=8192`, `thinking=False`, `temperature=0.2`). No crashes are planted or mocked.

| Dimension | `v1-baseline` | `v2-fixed` | `v3-unmasked` |
| :--- | :--- | :--- | :--- |
| **System prompt prefix** | Dynamic UTC timestamp + turn/step/nonce at index 0 (busts cache) | Pure static engineering handbook prefix | Pure static engineering handbook prefix |
| **Tool history hygiene** | Keeps all prior tool outputs verbatim | Prunes tool payloads older than last 2 tool messages | Prunes tool payloads older than last 2 tool messages |
| **`inspect_mesh` payload** | Includes 400 sample vertices + 400 face normals (~15–17 KB) | Compact metrics only; `compile_scad` returns metrics inline | Compact metrics only; `compile_scad` returns metrics inline |
| **`$fn` & compile timeout** | Unclamped `$fn`; 60s timeout | Clamped `$fn <= 64`; 15s timeout | Clamped `$fn <= 64`; 15s timeout |
| **`compile_scad` validation** | Blind `200 OK` on any `openscad` exit `0` | Inline `trimesh` check; raises `ValueError` | Inline `trimesh` check; raises `ToolError` |
| **Error visibility to LLM** | Silent failures | **Masked** by `mcp 2.4.0` as `"Error executing tool compile_scad"` | **Unmasked** actionable CSG/syntax diagnostics + `mcp.server` span `status="error"` |

### Two Authentic Engineering Findings

1. **V2 → V3 (`mcp 2.4.0` Error Masking Caught by Traces):**
   V2 immediately cut total USD spend by **83.0%**, but its `trimesh` pass rate dropped from `5/5` to `3/5` (`33` tool errors). Inspecting client-side `gen_ai.tool.output` spans in Sentry revealed the root cause: `mcp==2.4.0`'s `MCPServer` treats plain `ValueError` as an unexpected crash and masks the message to `"Error executing tool compile_scad"`. Blind to why compilation failed, `t3_cable_comb` and `t5_din_rail_clip` burned all 16 tool calls retrying blindly. Switching to `mcp.server.mcpserver.exceptions.ToolError` in **V3** unmasked the full OpenSCAD/CSG diagnostics, cutting tool errors by **67%** (`33` → `11`), achieving **5/5 watertight single-body meshes**, and recovering `t3_cable_comb` and `t5_din_rail_clip` to `0.00 mm` bbox error.

2. **V3 `t1_l_bracket` (Topology Pass ≠ Dimensional Correctness):**
   In V3, `t1_l_bracket` exited with `0` tool errors and a valid watertight single-body mesh (`is_watertight=True`, `body_count=1`), yet failed the external deterministic grader ([`eval/verify_stl.py`](./eval/verify_stl.py)) because its bounding box drifted to `7.5 × 50 × 66 mm` instead of `45 × 50 × 50 mm`. Because `compile_scad` enforces *topological* invariants without knowing task-specific target dimensions, only an external ground-truth evaluator catches semantic geometry drift.

---

## Verified Benchmark Results

Graded deterministically by [`eval/verify_stl.py`](./eval/verify_stl.py): `is_watertight == True`, `body_count == 1`, `volume_mm3 > 10.0`, and sorted bounding box within `±1.5 mm` of target.

### Aggregate Comparison

| Metric | V1 (`cad-agent@v1-baseline`) | V2 (`cad-agent@v2-fixed`) | V3 (`cad-agent@v3-unmasked`) |
| :--- | ---: | ---: | ---: |
| `trimesh` pass rate | **5/5 (100.0%)** | 3/5 (60.0%) | **4/5 (80.0%)** |
| Watertight / single-body / bbox OK | 5 / 5 / 5 | 4 / 3 / 3 | **5 / 5** / 4 |
| Prompt tokens | 1,212,378 | 351,477 | **330,875 (−72.7% vs V1)** |
| Cached tokens (% of prompt) | 0 (0.00%) | 272,256 (77.46%) | 246,784 (**74.59%**) |
| Output tokens | 24,360 | 34,366 | 35,017 |
| Total tokens | 1,236,738 | 385,843 | **365,892 (−70.4% vs V1)** |
| Total USD cost (`before_send_span`) | $0.785891 | $0.133278 | **$0.137457 (−82.5% vs V1)** |
| Total duration | 125.15s | 127.30s | 141.99s |
| MCP tool calls (`compile` / `inspect`) | 40 (20 / 20) | 41 (41 / 0) | **37** (37 / 0) |
| Caught tool errors / timeouts | 0 / 0 | 33 / 0 (masked) | **11 / 0 (unmasked)** |
| Max `gen_ai.tool.output` size | 17,742 B | 789 B | **786 B** |
| Distinct client/server `trace_id`s | 5/5 matched | 5/5 matched | **5/5 matched** |

### Per-Task Comparison

| Task (`part_id`) | Target BBox (mm) | V1 (`v1-baseline`) | V2 (`v2-fixed`, masked) | V3 (`v3-unmasked`, `ToolError`) |
| :--- | :--- | :--- | :--- | :--- |
| `t1_l_bracket` (`nema17_l_bracket`) | `45 × 50 × 50` | **PASS** (`Y`/1/`0.00 mm`) · $0.1869 · 0.0% cache · 27.8s · 10 calls | **PASS** (`Y`/1/`0.00 mm`) · $0.0093 · 63.9% cache · 9.4s · 2 calls | **FAIL** (`Y`/1/`37.50 mm`, `7.5×50×66`) · $0.0542 · 78.3% cache · 42.3s · 16 calls |
| `t2_pcb_enclosure` (`esp32_case_bottom`) | `22 × 46 × 76` | **PASS** (`Y`/1/`0.00 mm`) · $0.0524 · 0.0% cache · 10.1s · 4 calls | **PASS** (`Y`/1/`0.00 mm`) · $0.0079 · 78.1% cache · 8.8s · 2 calls | **PASS** (`Y`/1/`0.00 mm`) · $0.0130 · 72.6% cache · 10.2s · 3 calls (1 err fixed) |
| `t3_cable_comb` (`desk_cable_clip`) | `20 × 28 × 80` | **PASS** (`Y`/1/`0.01 mm`) · $0.1028 · 0.0% cache · 22.5s · 6 calls | **FAIL** (`N`/0/empty STL) · $0.0519 · 75.9% cache · 47.3s · 16 calls (16 blind err) | **PASS** (`Y`/1/`0.00 mm`) · $0.0168 · 69.4% cache · 27.3s · 4 calls |
| `t4_fan_adapter` (`fan_40_to_60_duct`) | `30 × 60 × 60` | **PASS** (`Y`/1/`0.00 mm`) · $0.0563 · 0.0% cache · 17.7s · 4 calls | **PASS** (`Y`/1/`0.00 mm`) · $0.0201 · 70.4% cache · 31.5s · 5 calls (1 err) | **PASS** (`Y`/1/`0.00 mm`) · $0.0374 · 69.8% cache · 50.3s · 10 calls (8 err fixed) |
| `t5_din_rail_clip` (`din_mount_plate`) | `14 × 42 × 48` | **PASS** (`Y`/1/`1.50 mm`) · $0.3875 · 0.0% cache · 47.0s · 16 calls | **FAIL** (`Y`/3/`23.00 mm`) · $0.0440 · 82.7% cache · 30.3s · 16 calls (16 blind err) | **PASS** (`Y`/1/`0.00 mm`) · $0.0162 · 74.3% cache · 11.9s · 4 calls (2 err fixed) |

<details>
<summary><strong>Sentry Trace &amp; Conversation IDs (All 15 Runs)</strong></summary>

| Release | Task | `trace_id` (client == server) | `conversation_id` |
| :--- | :--- | :--- | :--- |
| `cad-agent@v1-baseline` | `t1_l_bracket` | `37366c83504b4140bd640ac43c5c4c92` | `v1-t1_l_bracket-20261222T034124Z-7cab61` |
| `cad-agent@v1-baseline` | `t2_pcb_enclosure` | `1daaa8f69f1c4b46b7eae0181d5a7911` | `v1-t2_pcb_enclosure-20261222T034124Z-7cab61` |
| `cad-agent@v1-baseline` | `t3_cable_comb` | `b6d37ac0e3414073bebdebb14a90baa1` | `v1-t3_cable_comb-20261222T034124Z-7cab61` |
| `cad-agent@v1-baseline` | `t4_fan_adapter` | `c33c8ba6ec204b0f902ed0afc4ae9773` | `v1-t4_fan_adapter-20261222T034124Z-7cab61` |
| `cad-agent@v1-baseline` | `t5_din_rail_clip` | `a376292433a84bd9a746be9891de1af4` | `v1-t5_din_rail_clip-20261222T034124Z-7cab61` |
| `cad-agent@v2-fixed` | `t1_l_bracket` | `485b7785d4874f5597419df6a2784265` | `v2-t1_l_bracket-20261222T034350Z-aa4d5f` |
| `cad-agent@v2-fixed` | `t2_pcb_enclosure` | `324dd19897534ee9a50e2d652f176fcc` | `v2-t2_pcb_enclosure-20261222T034350Z-aa4d5f` |
| `cad-agent@v2-fixed` | `t3_cable_comb` | `d99505cf32e644b6832de78a37c68227` | `v2-t3_cable_comb-20261222T034350Z-aa4d5f` |
| `cad-agent@v2-fixed` | `t4_fan_adapter` | `db9a03904a714bdc856a3883166cb60e` | `v2-t4_fan_adapter-20261222T034350Z-aa4d5f` |
| `cad-agent@v2-fixed` | `t5_din_rail_clip` | `b0f98159e5a541d2accdfcff4fc7cc52` | `v2-t5_din_rail_clip-20261222T034350Z-aa4d5f` |
| `cad-agent@v3-unmasked` | `t1_l_bracket` | `40fca77962ab49b180d6d4408bcc3fe1` | `v3-t1_l_bracket-20261222T035125Z-de60bb` |
| `cad-agent@v3-unmasked` | `t2_pcb_enclosure` | `f91346fcdfa848c3a2923ead8753af8d` | `v3-t2_pcb_enclosure-20261222T035125Z-de60bb` |
| `cad-agent@v3-unmasked` | `t3_cable_comb` | `60bd57e8e3ed4cfcae3819175a99b8ba` | `v3-t3_cable_comb-20261222T035125Z-de60bb` |
| `cad-agent@v3-unmasked` | `t4_fan_adapter` | `20ead18b355a4bcbae83ec0506c99d8f` | `v3-t4_fan_adapter-20261222T035125Z-de60bb` |
| `cad-agent@v3-unmasked` | `t5_din_rail_clip` | `171c353148ef4188b0bfb872b53848e4` | `v3-t5_din_rail_clip-20261222T035125Z-de60bb` |

</details>

---

## What the Traces Revealed Beyond Cost

- **Latency (`+13.5%`, `125.15s` → `141.99s`) & Output Tokens (`+43.7%`, `24,360` → `35,017`):**
  V3 spent more wall-clock time and output tokens than V1 despite cutting total tokens by **70.4%** and cost by **82.5%**. The trace breakdown shows why: two tasks drove most of V3's runtime — `t1_l_bracket` (`16` tool calls, `42.3s`) and `t4_fan_adapter` (`10` tool calls, `50.3s`, including `7` consecutive unmasked CSG retries before self-repairing on step 8). This highlights a real engineering trade-off: V1's blind `200 OK` returns fast without checking geometry, whereas V3's inline verification trades extra retry latency for **5/5 watertight single-body meshes**.
- **The `max_steps_per_turn=8` Loop & Organic V3 `t1_l_bracket` Geometry Bug:**
  In V3, `t1_l_bracket` hit `max_steps_per_turn=8` on **both** Turn 1 and Turn 2 with `0` tool errors, repeating identical payloads (`$0.0542`, **39.4%** of V3 total spend). Inspecting [`artifacts/v3/nema17_l_bracket.scad`](./artifacts/v3/nema17_l_bracket.scad) (`L29-31`, `L40-48`) reveals a 100% organic OpenSCAD geometry bug: `rounded_rect(bracket_w, plate_t, corner_r)` runs `offset(r=3) offset(r=-3)` on a `4 mm` thick plate (`plate_t = 4`, where `2 * r = 6 > 4`), collapsing the entire `45 mm` vertical faceplate into empty 2D geometry while the unrotated triangular gussets fuse cleanly onto the base plate — producing a **100% watertight, single-body, 0-tool-error `7.5 mm` flat pancake** (`7.5 × 50 × 66 mm` vs target `45 × 50 × 50 mm`). This proves that *topology validation ≠ semantic dimensional correctness*.
- **Controlled Baseline & Limitations Note:**
  To make the benchmark reproducible and transparent, V1's dynamic UTC/nonce header ([`agent/prompts.py`](./agent/prompts.py)) and 400-vertex `inspect_mesh` dump ([`eval/verify_stl.py`](./eval/verify_stl.py)) are an intentional **controlled anti-pattern baseline** mirroring real production cache-busting and verbose tool payloads. By contrast, the V2 → V3 `mcp==2.4.0` `ValueError` error-masking regression and the V3 `t1_l_bracket` faceplate collapse are **100% organic findings** discovered through Sentry traces. All results reflect `n=5` two-turn tasks (1 sequential run per release at `temperature=0.2`).

---

## Sentry Conversations & Screenshots

Every benchmark task calls `sentry_sdk.ai.set_conversation_id(f"{mode}-{task_id}-{run_tag}")` inside an isolated `sentry_sdk.isolation_scope()` + `sentry_sdk.new_trace()`, grouping Turn 1 (initial CAD generation) and Turn 2 (parametric refinement) into a single replayable session in **Sentry → AI Agents → Conversations**.

See [`docs/images/README.md`](./docs/images/README.md) for the exact capture checklist matching these slots:

| View | Artifact Slot |
| :--- | :--- |
| **AI Agents → Models (USD Cost & Cache Hit)** | ![Sentry Models USD cost and cache_read growth](docs/images/sentry-models-cost.png) |
| **AI Agents → Tools (V2 Masked vs V3 Unmasked Errors)** | ![Sentry Tools V2 masked vs V3 unmasked errors](docs/images/sentry-v2-vs-v3-error.png) |
| **Distributed Waterfall (Client → MCP → OpenSCAD → trimesh)** | ![Sentry distributed trace waterfall](docs/images/sentry-distributed-waterfall.png) |
| **AI Agents → Conversations (2-Turn Self-Repair Replay)** | ![Sentry Conversations 2-turn replay](docs/images/sentry-conversations.png) |
| **3-Pane Three.js STL Comparison (V1 vs V2 vs V3)** | ![3-pane V1 vs V2 vs V3 STL viewer](docs/images/viewer-3pane-comparison.gif) |

---

## Judge Quick Verify (No API Keys Needed)

Inspect the live 3-pane 3D viewer directly at **[https://alvinagustus.github.io/cad-sentry-lab/](https://alvinagustus.github.io/cad-sentry-lab/)**, or verify the committed `.stl` meshes and telemetry tests locally with zero Nebius or Sentry credentials:

```bash
uv sync
uv run pytest
uv run python eval/verify_stl.py artifacts/v3/din_mount_plate.stl --target-bbox 48 42 14
```

---

## Repository Structure

```text
cad-sentry-lab/
├── index.html                  # Root redirect to ./viewer/ for GitHub Pages
├── viewer/index.html           # Single-file Three.js 3-pane V1 vs V2 vs V3 STL viewer
├── server/cad_mcp.py           # MCPServer (Streamable HTTP) + OpenSCAD 3 GiB cap + trimesh spans
├── agent/
│   ├── prompts.py              # Dynamic-prefix (v1) vs static-prefix (v2/v3) CAD prompt builder
│   └── runner.py               # AsyncOpenAI + before_send_span USD hook + MCP Streamable HTTP client
├── benchmarks/tasks.json       # 5 deterministic two-turn mechanical CAD tasks (mm target bounds)
├── eval/
│   ├── verify_stl.py           # Standalone trimesh ground-truth grader (with Union-Find fallback)
│   └── run_suite.py            # Sequential benchmark runner -> artifacts/<mode>/eval_report.json
├── tests/test_telemetry.py     # Offline pytest suite (cost hook, pruning, artifact integrity)
├── docs/images/README.md       # Screenshot capture checklist for Sentry & 3D viewer evidence
├── artifacts/{v1,v2,v3}/       # Preserved .scad, .stl meshes, and eval_report.json per release
├── pyproject.toml & uv.lock    # Python 3.12+ dependencies managed by uv
└── .env.example                # Environment template (never commit .env)
```

---

## Quickstart & Reproduction

### 1. Install Dependencies (Ubuntu / Debian / WSL)

```bash
sudo apt-get update && sudo apt-get install -y openscad
uv sync
```

### 2. Configure Environment

```bash
cp .env.example .env
# Edit .env with your SENTRY_DSN, LLM_BASE_URL, LLM_API_KEY, and MODEL_ID
```

Verify your live Nebius model ID before running:

```bash
curl -s -H "Authorization: Bearer $LLM_API_KEY" "${LLM_BASE_URL%/}/models" | head -c 500
```

### 3. Run Benchmarks (V1 / V2 / V3)

Start the MCP server in **Terminal 1** and run the sequential benchmark suite in **Terminal 2** with matching `AGENT_MODE` and `SENTRY_RELEASE` so client and server spans share the same release tag:

```bash
# V1 baseline
AGENT_MODE=v1 SENTRY_RELEASE=cad-agent@v1-baseline uv run python server/cad_mcp.py
AGENT_MODE=v1 SENTRY_RELEASE=cad-agent@v1-baseline uv run python eval/run_suite.py

# V2 fixed (masked ValueError)
AGENT_MODE=v2 SENTRY_RELEASE=cad-agent@v2-fixed uv run python server/cad_mcp.py
AGENT_MODE=v2 SENTRY_RELEASE=cad-agent@v2-fixed uv run python eval/run_suite.py

# V3 unmasked (ToolError diagnostics)
AGENT_MODE=v3 SENTRY_RELEASE=cad-agent@v3-unmasked uv run python server/cad_mcp.py
AGENT_MODE=v3 SENTRY_RELEASE=cad-agent@v3-unmasked uv run python eval/run_suite.py
```

Run a single task or grade any `.stl` directly:

```bash
AGENT_MODE=v3 uv run python eval/run_suite.py --task t5_din_rail_clip
uv run python eval/verify_stl.py artifacts/v3/din_mount_plate.stl --target-bbox 48 42 14
```

### 4. Preview the 3D Viewer Locally

```bash
python3 -m http.server 8080
# Open http://localhost:8080/
```

---

## Implementation Notes (`sentry-sdk 3.1.0` + `mcp 2.4.0`)

- **SDK 3.x spans & scopes:** Uses `sentry_sdk.start_span(name=..., attributes={"sentry.op": ...})`, `span.set_attribute(...)`, `span.status = "ok" | "error"`, `Httpx2Integration()`, `MCPIntegration()` (no kwargs), and `sentry_sdk.ai.set_conversation_id(...)`.
- **Clean per-task isolation:** Each benchmark task runs inside `sentry_sdk.isolation_scope()` + `sentry_sdk.new_trace()` so Turn 1 and Turn 2 share one connected trace while all 5 tasks stay isolated in Sentry Traces and Conversations.
- **Nebius USD cost hook:** `attach_nebius_costs` (`before_send_span`) uses `compute_usd_cost()` with Nebius's per-1M rates for `deepseek-ai/DeepSeek-V4.1-Flash-1017-fast` (`$0.60` input / `$0.012` cache read / `$2.40` output) so Sentry's **AI Agents → Models** dashboard reports real USD spend instead of `$0.00`.
- **Subprocess safety:** Every `openscad` call runs serialized behind an `asyncio.Lock()` with a `3 GiB` `RLIMIT_AS` memory cap (`preexec_fn`).

---

## Credits

- **[OpenSCAD](https://openscad.org/)** (`2021.01`, CGAL kernel) — parametric 3D CSG compiler
- **[trimesh](https://trimesh.org/)** (`5.2.6`) — deterministic mesh topology analysis and grading
- **[Model Context Protocol Python SDK (`mcp`)](https://github.com/modelcontextprotocol/python-sdk)** (`2.4.0`) — Streamable HTTP `MCPServer` & `ToolError`
- **[Sentry Python SDK (`sentry-sdk`)](https://github.com/getsentry/sentry-python)** (`3.1.0`) — Agent Tracing, MCP/OpenAI/HTTPX2 integrations, and Conversations
- **[Three.js](https://threejs.org/)** (`0.170.0`) — interactive 3-pane STL comparison viewer
- **[DeepSeek](https://github.com/deepseek-ai)** (`deepseek-ai/DeepSeek-V4.1-Flash-1017-fast`) — served via Nebius Token Factory
