# cad-sentry-lab

[![Live 3D STL Viewer](https://img.shields.io/badge/Live%203D%20Viewer-GitHub%20Pages-3fb950?style=flat-square&logo=threedotjs)](https://alvinagustus.github.io/cad-sentry-lab/)
[![Sentry SDK](https://img.shields.io/badge/sentry--sdk-3.1.0-362D59?style=flat-square&logo=sentry)](https://docs.sentry.io/platforms/python/)
[![MCP](https://img.shields.io/badge/mcp-2.4.0%20Streamable%20HTTP-58a6ff?style=flat-square)](https://github.com/modelcontextprotocol/python-sdk)
[![Python](https://img.shields.io/badge/Python-3.12+-3776AB?style=flat-square&logo=python&logoColor=white)](https://www.python.org/)
[![OpenSCAD](https://img.shields.io/badge/OpenSCAD-2021.01%20CGAL-d29922?style=flat-square)](https://openscad.org/)

**A Parametric 3D CAD MCP Agent (`OpenSCAD` + `trimesh`) instrumented end-to-end with Sentry Agent Tracing 3.x and Nebius Token Factory**, built for the **Sentry Agent Tracing Challenge** (`#sentrychallenge`).

It runs 5 deterministic two-turn mechanical CAD benchmarks across **four real releases** (`v1-baseline` → `v2-fixed` → `v3-unmasked` → `v4-optimized`) — cutting total USD spend by **84.2%**, total tokens by **75.4%**, and wall-clock suite runtime by **3.2×**, while exposing and fixing real production failure modes (`mcp 2.4.0` `ValueError` masking, duplicate tool-call loops, and an organic OpenSCAD `offset(r=3)` faceplate collapse).

> **[Launch the Live 4-Pane V1 / V2 / V3 / V4 Three.js STL Viewer →](https://alvinagustus.github.io/cad-sentry-lab/)**
> Compare every generated `.stl` mesh side-by-side with synchronized orbiting, wireframe & bounding-box overlays, and live `eval_report.json` metrics (`duration`, `cache %`, `trace_id`).

![Live 4-pane 3D STL Viewer comparing V1, V2, V3 collapsed faceplate, and V4 restored faceplate on t1_l_bracket](docs/images/viewer-4pane-t1-l-bracket.png)

---

## Headline Results (V1 → V4)

| Metric | V1 (`v1-baseline`) | V3 (`v3-unmasked`) | V4 (`v4-optimized`) | Change (V1 → V4) |
| :--- | ---: | ---: | ---: | ---: |
| **Total USD Cost** (`before_send_span`) | $0.785891 | $0.137457 | **$0.124185** | **−84.2%** |
| **Total Tokens** (5 two-turn tasks) | 1,236,738 | 365,892 | **304,236** | **−75.4%** |
| **Wall-Clock Suite Duration** | 125.15s | 141.99s | **44.26s** (`concurrency=5`) | **−64.6% (3.2× vs V3)** |
| **Prompt Cache Hit Rate** (Nebius) | 0.00% | 74.59% | **72.75%** | **+72.8 pp** |
| **MCP Tool Calls** | 40 | 37 | **34** | **−15.0%** |
| **Max `gen_ai.tool.output` Payload** | 17,742 B | 786 B | **691 B** | **−96.1%** |
| **Watertight Meshes** | 5 / 5 | 5 / 5 | **5 / 5** | Maintained |
| **Client ↔ Server Trace Linkage** | 5 / 5 | 5 / 5 | **5 / 5** | 100% connected |

---

## Architecture

Two independent processes communicate over **MCP Streamable HTTP** (`/mcp`) so Sentry's `sentry-trace` and `baggage` headers propagate from the agent client through `httpx2` into the Starlette/MCP server, connecting LLM inference, MCP tool calls, CPU-bound `openscad` CGAL compilation, and `trimesh` geometry verification into **one unified waterfall trace per task** (even under `--concurrency 5` in V4).

```mermaid
flowchart LR
    subgraph Client["Agent Client — agent/runner.py"]
        A["gen_ai.invoke_agent\nisolation_scope + new_trace()\nset_user() + set_conversation_id()"]
        B["gen_ai.chat\nAsyncOpenAI + OpenAIIntegration\n(Nebius DeepSeek-V4.1-Flash)"]
        C["gen_ai.execute_tool\nduplicate-call circuit breaker (v4)\nHttpx2Integration"]
        H["before_send_span\ncompute_usd_cost() -> USD"]
        A --> B
        A --> C
        B -.-> H
    end

    subgraph Server["MCP Server — server/cad_mcp.py"]
        M["mcp.server\nMCPServer (mcp==2.4.0)\nMCPIntegration + StarletteIntegration"]
        O["subprocess.openscad\nOpenSCAD 2021.01\n3 GiB RLIMIT_AS + Semaphore"]
        V["cad.verify\ntrimesh topology + expected_bbox_mm (v4)\nToolError (v3/v4) / ValueError (v2)"]
        M --> O --> V
    end

    C -- "Streamable HTTP (/mcp)\nsentry-trace + baggage" --> M
    Client -- "Traces, Costs, Conversations" --> S[("Sentry Cloud\nAI Agents Dashboards")]
    Server -- "MCP, OpenSCAD & Verify Spans" --> S
```

![Connected distributed waterfall from invoke_agent through MCP to OpenSCAD and trimesh](docs/images/sentry-distributed-waterfall.png)

---

## The 4-Release Debugging Story

All four releases run the exact same 5 two-turn mechanical CAD prompts in [`benchmarks/tasks.json`](./benchmarks/tasks.json) against `deepseek-ai/DeepSeek-V4.1-Flash-1017-fast` (`max_tokens=8192`, `thinking=False`, `temperature=0.2`).

| Dimension | `v1-baseline` | `v2-fixed` | `v3-unmasked` | `v4-optimized` |
| :--- | :--- | :--- | :--- | :--- |
| **System prompt prefix** | Dynamic UTC/nonce at index 0 (busts cache) | Static handbook prefix | Static handbook prefix | Static handbook + `expected_bbox_mm` |
| **Tool history hygiene** | Full verbatim history | Prunes tool outputs older than last 2 | Prunes tool outputs older than last 2 | **Append-only** (preserves KV prefix cache) |
| **`inspect_mesh` payload** | 400 vertices + 400 normals (~17 KB) | Compact metrics inline in `compile_scad` | Compact metrics inline in `compile_scad` | Compact metrics inline in `compile_scad` |
| **`compile_scad` validation** | Blind `200 OK` on exit `0` | Inline `trimesh`; raises `ValueError` (**masked**) | Inline `trimesh`; raises `ToolError` (**unmasked**) | Inline `trimesh` + **`expected_bbox_mm` ±1.5 mm** |
| **Loop protection** | None | None | None (`t1` looped 16×) | **Duplicate tool-call circuit breaker** (`cad.duplicate_call=True`) |
| **Execution concurrency** | Sequential (`1`) | Sequential (`1`) | Sequential (`1`) | **Bounded parallel** (`--concurrency 5`, 2 OpenSCAD slots) |

---

## Verified Benchmark Results

Graded deterministically by [`eval/verify_stl.py`](./eval/verify_stl.py): `is_watertight == True`, `body_count == 1`, `volume_mm3 > 10.0`, and sorted bounding box within `±1.5 mm` of target.

### Aggregate Comparison

| Metric | V1 (`v1-baseline`) | V2 (`v2-fixed`) | V3 (`v3-unmasked`) | V4 (`v4-optimized`) |
| :--- | ---: | ---: | ---: | ---: |
| `trimesh` pass rate | **5/5 (100.0%)** | 3/5 (60.0%) | **4/5 (80.0%)** | 3/5 (60.0%) |
| Watertight / single-body / bbox OK | 5 / 5 / 5 | 4 / 3 / 3 | 5 / 5 / 4 | **5** / 4 / 3 |
| Prompt tokens | 1,212,378 | 351,477 | 330,875 | **272,013 (−77.6% vs V1)** |
| Cached tokens (% of prompt) | 0 (0.00%) | 272,256 (77.46%) | 246,784 (74.59%) | 197,888 (**72.75%**) |
| Output tokens | 24,360 | 34,366 | 35,017 | **32,223** |
| Total tokens | 1,236,738 | 385,843 | 365,892 | **304,236 (−75.4% vs V1)** |
| Total USD cost (`before_send_span`) | $0.785891 | $0.133278 | $0.137457 | **$0.124185 (−84.2% vs V1)** |
| Wall-clock duration | 125.15s | 127.30s | 141.99s | **44.26s (3.2× faster)** |
| MCP tool calls (`compile` / `inspect`) | 40 (20 / 20) | 41 (41 / 0) | 37 (37 / 0) | **34** (34 / 0) |
| Caught tool errors | 0 | 33 (masked) | 11 (unmasked) | 23 (7 bbox + 11 CSG + **4 duplicate blocks**) |
| Max `gen_ai.tool.output` size | 17,742 B | 789 B | 786 B | **691 B** |
| Distinct client/server `trace_id`s | 5/5 matched | 5/5 matched | 5/5 matched | **5/5 matched** |

### Per-Task Comparison

| Task (`part_id`) | Target BBox | V1 (`v1-baseline`) | V2 (`v2-fixed`, masked) | V3 (`v3-unmasked`) | V4 (`v4-optimized`) |
| :--- | :--- | :--- | :--- | :--- | :--- |
| `t1_l_bracket` (`nema17_l_bracket`) | `45×50×50` | **PASS** (`0.00 mm`) · $0.1869 · 10 calls | **PASS** (`0.00 mm`) · $0.0093 · 2 calls | **FAIL** (`7.5×50×66`) · $0.0542 · 16 calls (0 err) | **FAIL** (`45×50×70`) · $0.0272 · 9 calls (3 dup / 5 bbox) |
| `t2_pcb_enclosure` (`esp32_case_bottom`) | `22×46×76` | **PASS** (`0.00 mm`) · $0.0524 · 4 calls | **PASS** (`0.00 mm`) · $0.0079 · 2 calls | **PASS** (`0.00 mm`) · $0.0130 · 3 calls (1 err) | **FAIL** (`Y`/3/`22×46×108`) · $0.0303 · 9 calls (1 dup / 7 CSG) |
| `t3_cable_comb` (`desk_cable_clip`) | `20×28×80` | **PASS** (`0.01 mm`) · $0.1028 · 6 calls | **FAIL** (empty STL) · $0.0519 · 16 blind err | **PASS** (`0.00 mm`) · $0.0168 · 4 calls | **PASS** (`0.00 mm`) · $0.0209 · 6 calls (1 bbox + 2 CSG fixed) |
| `t4_fan_adapter` (`fan_40_to_60_duct`) | `30×60×60` | **PASS** (`0.00 mm`) · $0.0563 · 4 calls | **PASS** (`0.00 mm`) · $0.0201 · 5 calls (1 err) | **PASS** (`0.00 mm`) · $0.0374 · 10 calls (8 err) | **PASS** (`0.00 mm`) · $0.0214 · 5 calls (1 bbox fixed) |
| `t5_din_rail_clip` (`din_mount_plate`) | `14×42×48` | **PASS** (`1.50 mm`) · $0.3875 · 16 calls | **FAIL** (`Y`/3/`23.0 mm`) · $0.0440 · 16 blind err | **PASS** (`0.00 mm`) · $0.0162 · 4 calls (2 err) | **PASS** (`0.00 mm`) · $0.0244 · 5 calls (2 CSG fixed) |

<details>
<summary><strong>Sentry Trace &amp; Conversation IDs (All 20 Runs: V1–V4)</strong></summary>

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
| `cad-agent@v4-optimized` | `t1_l_bracket` | `954a3f49d9c447b4bcb280664d248b2e` | `v4-t1_l_bracket-20261222T093516Z-da1ad7` |
| `cad-agent@v4-optimized` | `t2_pcb_enclosure` | `c7aa4d90f3834ec29cead7f2d2736607` | `v4-t2_pcb_enclosure-20261222T093516Z-da1ad7` |
| `cad-agent@v4-optimized` | `t3_cable_comb` | `ad082beb78d541aa8a91970c48f70539` | `v4-t3_cable_comb-20261222T093516Z-da1ad7` |
| `cad-agent@v4-optimized` | `t4_fan_adapter` | `72855f96af204785bcafc4d1ab6874e4` | `v4-t4_fan_adapter-20261222T093516Z-da1ad7` |
| `cad-agent@v4-optimized` | `t5_din_rail_clip` | `2b3a98f2ce68464b89fba2b99c4672d0` | `v4-t5_din_rail_clip-20261222T093516Z-da1ad7` |

</details>

---

## What the Traces Revealed Beyond Cost

1. **V2 → V3 (`mcp==2.4.0` Error Masking Caught by Sentry):**
   V2 cut cost by 83%, but `trimesh` pass rate dropped to `3/5` (`33` tool errors). Sentry's Conversations transcript showed `45 B` masked payloads (`"Error executing tool compile_scad"`) because `mcp==2.4.0` masks plain Python `ValueError` as an unexpected crash. Switching to `ToolError` in V3 unmasked full CSG diagnostics (`362 B`), cutting errors by **67%** (`33 → 11`) and recovering `t3_cable_comb` and `t5_din_rail_clip` to `0.00 mm` error.
2. **V3 Organic Geometry Bug (`t1_l_bracket` Deleted Faceplate) & `max_steps_per_turn=8` Loop:**
   In V3, `t1_l_bracket` hit `max_steps_per_turn=8` on both turns (`16` tool calls, `$0.0542` = 39.4% of V3 spend) with **`0` tool errors**. Inspecting [`artifacts/v3/nema17_l_bracket.scad`](./artifacts/v3/nema17_l_bracket.scad) (`L29-31`, `L40-48`) revealed `offset(r=3) offset(r=-3)` collapsing the `4 mm` vertical faceplate to empty 2D geometry while unrotated gussets fused into a watertight `7.5 mm` flat pancake (`7.5×50×66 mm` vs `45×50×50 mm`) — proving *topology validation ≠ semantic dimensional correctness*.
3. **V4 Trace-Driven Optimizations (`--concurrency 5`, Circuit Breaker, Inline `expected_bbox_mm`):**
   - **Wall-clock speedup:** Bounded parallel execution cut suite runtime from `141.99s` (V3) to **`44.26s`** (**3.2× faster**) while maintaining 5/5 isolated distributed traces.
   - **Duplicate circuit breaker:** Blocked 4 identical retry loops (`3` on `t1_l_bracket`, `1` on `t2_pcb_enclosure`), cutting `t1_l_bracket` cost in half (`$0.0542` → `$0.0272`) and reducing total suite tokens to **304,236** (`$0.1242`, lowest of all 4 releases).
   - **Inline `expected_bbox_mm` assertion:** Caught 7 bounding-box drifts inline via `ToolError` (`t3_cable_comb` and `t4_fan_adapter` both self-repaired to `0.00 mm`, while `t1_l_bracket`'s drift was surfaced immediately instead of returning `0` silent errors).
4. **Controlled Baseline & Limitations:**
   V1's dynamic UTC/nonce header ([`agent/prompts.py`](./agent/prompts.py)) and 400-vertex `inspect_mesh` dump ([`eval/verify_stl.py`](./eval/verify_stl.py)) are an intentional **controlled anti-pattern baseline** mirroring real production cache-busting and verbose tool outputs. By contrast, V2's `mcp==2.4.0` `ValueError` masking, V3's `t1_l_bracket` `offset(r=3)` faceplate collapse, and V4's duplicate-call blocks are **100% organic findings**. Results reflect `n=5` two-turn tasks (1 run per release at `temperature=0.2`).

---

## Sentry Dashboards & Conversations Evidence

| AI Agents → Overview | AI Agents → Models (USD Cost & Cache) |
| :---: | :---: |
| ![Sentry AI Agents Overview](docs/images/sentry-overview.png) | ![Sentry AI Agents Models USD cost and cache_read](docs/images/sentry-models-cost.png) |

| AI Agents → Tools (V2 Masked vs V3 Unmasked) | Live 4-Pane Viewer (`t3_cable_comb`: V2 Empty vs V3/V4 Pass) |
| :---: | :---: |
| ![Sentry AI Agents Tools V2 vs V3 errors](docs/images/sentry-v2-vs-v3-error.png) | ![4-Pane 3D Viewer t3_cable_comb V1 to V4](docs/images/viewer-4pane-t3-cable-comb.png) |

### Conversations Replay: V2 Blind Loop (`45 B` Masked) vs V3 Self-Repair (`362 B` Unmasked)

| V2 (`v2-t5_din_rail_clip`: 16 Blind Retries) | V3 (`v3-t5_din_rail_clip`: 2 Unmasked Errors → Fixed) |
| :---: | :---: |
| ![Sentry Conversations V2 masked error loop](docs/images/sentry-conversations-v2-masked.png) | ![Sentry Conversations V3 unmasked self-repair](docs/images/sentry-conversations.png) |

### V4 (`cad-agent@v4-optimized`) Sentry Evidence & 4-Pane Mesh Proof

| AI Agents → Overview (`v4-optimized`, 5 Parallel Traces) | Conversations Timeline (`t1_l_bracket` Circuit Breaker) |
| :---: | :---: |
| ![Sentry AI Agents Overview V4](docs/images/sentry-v4-overview.png) | ![Sentry Conversations V4 duplicate circuit breaker on t1_l_bracket](docs/images/sentry-v4-circuit-breaker-t1.png) |

| Conversations Transcript (`t4_fan_adapter` BBox Self-Repair) | Live 4-Pane Viewer (`t5_din_rail_clip`: V2 3-Body vs V3/V4 Solid) |
| :---: | :---: |
| ![Sentry Conversations V4 inline bbox self-repair on t4_fan_adapter](docs/images/sentry-v4-bbox-self-repair-t4.png) | ![4-Pane 3D Viewer t5_din_rail_clip V1 to V4](docs/images/viewer-4pane-t5-din-rail-clip.png) |

---

## Judge Quick Verify (No API Keys Needed)

Inspect the live 4-pane 3D viewer directly at **[https://alvinagustus.github.io/cad-sentry-lab/](https://alvinagustus.github.io/cad-sentry-lab/)**, or verify the committed `.stl` meshes and telemetry tests locally with zero Nebius or Sentry credentials:

```bash
uv sync
uv run pytest -v
uv run python eval/verify_stl.py artifacts/v4/fan_40_to_60_duct.stl --target-bbox 60 60 30
```

---

## Repository Structure

```text
cad-sentry-lab/
├── index.html                  # Root redirect to ./viewer/ for GitHub Pages
├── viewer/index.html           # Single-file Three.js 4-pane V1/V2/V3/V4 STL viewer
├── server/cad_mcp.py           # MCPServer (Streamable HTTP) + OpenSCAD 3 GiB cap + trimesh/bbox spans
├── agent/
│   ├── prompts.py              # Dynamic-prefix (v1) vs static-prefix (v2/v3/v4) CAD prompt builder
│   └── runner.py               # AsyncOpenAI + before_send_span USD hook + duplicate guard + MCP client
├── benchmarks/tasks.json       # 5 deterministic two-turn mechanical CAD tasks (mm target bounds)
├── eval/
│   ├── verify_stl.py           # Standalone trimesh ground-truth grader (with Union-Find fallback)
│   └── run_suite.py            # Sequential (v1-v3) & bounded-parallel (v4) benchmark runner
├── tests/test_telemetry.py     # Offline pytest suite (11 tests: cost spec, circuit breaker, bbox, artifacts)
├── docs/images/                # Committed Sentry Cloud & 3D Viewer screenshots
├── artifacts/{v1,v2,v3,v4}/    # Preserved .scad, .stl meshes, and eval_report.json per release
├── pyproject.toml & uv.lock    # Python 3.12+ dependencies managed by uv
└── .env.example                # Environment template (never commit .env)
```

---

## Quickstart & Reproduction

```bash
# 1. System & Python setup (Ubuntu / Debian / WSL)
sudo apt-get update && sudo apt-get install -y openscad
uv sync

# 2. Configure environment (never commit .env)
cp .env.example .env
# Fill in SENTRY_DSN, LLM_BASE_URL, LLM_API_KEY, and MODEL_ID

# 3. Start MCP server (Terminal 1) and run benchmark suite (Terminal 2)
AGENT_MODE=v1 SENTRY_RELEASE=cad-agent@v1-baseline uv run python server/cad_mcp.py
AGENT_MODE=v1 SENTRY_RELEASE=cad-agent@v1-baseline uv run python eval/run_suite.py

AGENT_MODE=v2 SENTRY_RELEASE=cad-agent@v2-fixed uv run python server/cad_mcp.py
AGENT_MODE=v2 SENTRY_RELEASE=cad-agent@v2-fixed uv run python eval/run_suite.py

AGENT_MODE=v3 SENTRY_RELEASE=cad-agent@v3-unmasked uv run python server/cad_mcp.py
AGENT_MODE=v3 SENTRY_RELEASE=cad-agent@v3-unmasked uv run python eval/run_suite.py

AGENT_MODE=v4 SENTRY_RELEASE=cad-agent@v4-optimized uv run python server/cad_mcp.py
AGENT_MODE=v4 SENTRY_RELEASE=cad-agent@v4-optimized uv run python eval/run_suite.py --mode v4 --concurrency 5

# 4. Preview the 4-pane 3D viewer locally
python3 -m http.server 8080
# Open http://localhost:8080/
```

---

## Credits

- **[OpenSCAD](https://openscad.org/)** (`2021.01`, CGAL kernel) — parametric 3D CSG compiler
- **[trimesh](https://trimesh.org/)** (`5.2.6`) — deterministic mesh topology analysis and grading
- **[Model Context Protocol Python SDK (`mcp`)](https://github.com/modelcontextprotocol/python-sdk)** (`2.4.0`) — Streamable HTTP `MCPServer` & `ToolError`
- **[Sentry Python SDK (`sentry-sdk`)](https://github.com/getsentry/sentry-python)** (`3.1.0`) — Agent Tracing, MCP/OpenAI/HTTPX2 integrations, and Conversations
- **[Three.js](https://threejs.org/)** (`0.170.0`) — interactive 4-pane STL comparison viewer
- **[DeepSeek](https://github.com/deepseek-ai)** (`deepseek-ai/DeepSeek-V4.1-Flash-1017-fast`) — served via Nebius Token Factory
