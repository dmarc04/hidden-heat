---
description: Package a module's outputs for Denise's checkpoint review
---

1. Confirm that every built-in check for this module passed. List each one as pass/fail with the value (e.g., "WBGT max abs diff thermofeel vs PyWBGT = 0.08 °C"). If any check fails, say so and don't present the checkpoint as ready.
2. Produce the review package in outputs/<module>/<version>/checkpoint/:
   - Module 1: error matrix and precision/recall/F1 per path (A/B/C), the area check against county crop reports, and 2–3 sample maps over NAIP.
   - Module 2: bias/RMSE per variable and for WBGT (overall and by hour of day), the time-alignment lag, the flagged-radiation-hour count, the empty-coastal-cell count, and a one-day hourly plot (grid vs station).
   - Module 3: exceedance hours under REL/RAL by zone, the rest-minute gap table, the hand-check test results, and 2 maps.
3. Write a Walkthrough artifact: what was built, the key numbers, known limitations, and 3 questions I should ask myself before approving.
4. Append the process report entry (stage = Checkpoint) and the usage_log.csv row. Leave the "Denise's decision" and quota fields blank for me.
5. Stop. On my approval: update PROJECT_STATE.md, commit locally, and propose the next module. On rejection: log my reasons and return to Plan.
