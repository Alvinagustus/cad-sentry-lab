# Sentry & 3D Viewer Evidence Screenshots

All committed screenshots in this directory were captured directly from Sentry Cloud and the live GitHub Pages Three.js STL viewer (`https://alvinagustus.github.io/cad-sentry-lab/`):

| Filename | Source View | What It Proves |
| :--- | :--- | :--- |
| `sentry-overview.png` | Sentry → **Dashboards → AI Agents → Overview** | Multi-release runs (`v1-baseline`, `v2-fixed`, `v3-unmasked`), token/cost drop, and trace summary table. |
| `sentry-models-cost.png` | Sentry → **Dashboards → AI Agents → Models** | Real USD spend from `before_send_span` (`$1.35` cumulative across runs) and `519,040` cached input tokens. |
| `sentry-v2-vs-v3-error.png` | Sentry → **Dashboards → AI Agents → Tools** | `compile_scad` error spike dropping sharply from V2 (`33` masked errors) to V3 (`11` unmasked errors). |
| `sentry-distributed-waterfall.png` | Sentry → **Trace Detail** (`171c353148ef4188b0bfb872b53848e4`) | Full connected distributed waterfall: `gen_ai.invoke_agent` → `gen_ai.chat` → `http.client` → `http.server` → `mcp.server` → `subprocess.openscad` → `cad.verify`. |
| `sentry-conversations-v2-masked.png` | Sentry → **AI Agents → Conversations** (`v2-t5_din_rail_clip-...`) | V2 `45 B` masked `"Error executing tool compile_scad"` causing 16 blind retries. |
| `sentry-conversations.png` | Sentry → **AI Agents → Conversations** (`v3-t5_din_rail_clip-...`) | V3 `362 B` unmasked `ToolError` CSG diagnostic enabling the model to self-repair to `0.00 mm` error. |
| `sentry-v4-overview.png` | Sentry → **Dashboards → AI Agents → Overview** (`cad-agent@v4-optimized`) | V4 summary: 42 LLM calls, 304,236 tokens, 34 tool calls, `~$0.124` cost, and all 5 parallel trace IDs. |
| `sentry-v4-circuit-breaker-t1.png` | Sentry → **AI Agents → Conversations** (`v4-t1_l_bracket-...`) | Timeline view showing `cad-agent-v4` user label, `$0.0272` cost, and duplicate tool-call circuit breaker blocking identical retries in `0.08ms`. |
| `sentry-v4-bbox-self-repair-t4.png` | Sentry → **AI Agents → Conversations** (`v4-t4_fan_adapter-...`) | Transcript view showing inline `expected_bbox_mm` `ToolError` (`2.00 mm` drift) followed by model self-repair to `60.0×60.0×30.0 mm`. |
| `viewer-4pane-t1-l-bracket.png` | Live 4-Pane 3D Viewer (`t1_l_bracket`) | V1/V2 full L-bracket, V3 collapsed flat pancake (`7.5×50.0×66.0 mm`, `0` err), and V4 restored vertical faceplate (`45.0×50.0×70.0 mm`). |
| `viewer-4pane-t3-cable-comb.png` | Live 4-Pane 3D Viewer (`t3_cable_comb`) | V1/V3/V4 solid watertight meshes vs V2 clean empty-state (`16` masked `compile_scad` errors). |
| `viewer-4pane-t5-din-rail-clip.png` | Live 4-Pane 3D Viewer (`t5_din_rail_clip`) | V2 broken 3-body red mesh vs V1/V3/V4 solid watertight meshes (`14.0×42.0×48.0 mm`). |
