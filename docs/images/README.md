# Sentry & 3D Viewer Evidence Capture Checklist

Drop the captured screenshots/GIF into this directory using the exact filenames below so `README.md` renders them automatically:

| Filename | Where to Capture | What to Highlight |
| :--- | :--- | :--- |
| `sentry-models-cost.png` | Sentry → **Dashboards → AI Agents → Models** (`deepseek-ai/DeepSeek-V4.1-Flash-1017-fast`) | Real USD spend from `before_send_span` (`$0.7859` V1 → `$0.1375` V3) and `cache_read.input_tokens` jumping from `0%` to `74.59%`. |
| `sentry-v2-vs-v3-error.png` | Sentry → **Dashboards → AI Agents → Tools / MCP Insights** | V2's `33` masked `"Error executing tool compile_scad"` failures vs. V3's `11` unmasked `ToolError` CSG diagnostics. |
| `sentry-distributed-waterfall.png` | Sentry → **Trace Detail** (`171c353148ef4188b0bfb872b53848e4`, V3 `t5_din_rail_clip`) | Single connected waterfall: `gen_ai.invoke_agent` → `gen_ai.chat` → `http.client` → `mcp.server` → `subprocess.openscad` → `cad.verify`. |
| `sentry-conversations.png` | Sentry → **AI Agents → Conversations** (`v3-t5_din_rail_clip-20261222T035125Z-de60bb`) | Two-turn conversation replay showing the model reading an unmasked `ToolError` and self-repairing to `0.00 mm` error. |
| `viewer-3pane-comparison.gif` | Live 3D Viewer (`https://alvinagustus.github.io/cad-sentry-lab/`) | Short recording orbiting `t5_din_rail_clip` or `t3_cable_comb` (V2 failure vs V3 recovery) and `t1_l_bracket` (V3 missing faceplate). |
