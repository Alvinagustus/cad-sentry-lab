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
| `viewer-3d-t5-din-rail-clip.png` | Live 3D Viewer (`t5_din_rail_clip`) | Visual proof of V2 broken 3-body red mesh vs V3 solid watertight green mesh (`14.0×42.0×48.0 mm`). |
| `viewer-3d-t3-cable-comb.png` | Live 3D Viewer (`t3_cable_comb`) | Visual proof of V2 missing STL (16 masked errors) vs V3 recovered watertight mesh (`20.0×28.0×80.0 mm`). |
