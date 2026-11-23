MODULE 3: COMPARE HEAT RULES (Specify step) · prototype season 2022

Inputs: fields_2022 (M1), wbgt_cells_2022 + weather_cells_2022 + cell_lookup_2022 (M2), and config.module3_rules. Before you start, confirm that the shift window, M_rest, and the zone method are set in config.yaml. If any is still TODO, stop and ask me (give sourced options for each).

Expected outputs (outputs/m3_rules/v001/):
- hourly_rules_2022.parquet: per cell × working hour, with WBGT, REL/RAL for moderate and heavy work, exceed flags, WBGT rest minutes, and §3395 rest minutes (nominal and net)
- gap table by zone and year: exceedance hours (REL, RAL), mean and max rest-minute gap per worker-day, heavy as primary and moderate as sensitivity, acreage-weighted
- sensitivity table: shift −1 h / default / +1 h
- 2 maps: exceedance hours per cell (heavy, REL) and mean daily rest-minute gap by zone

Steps the plan must cover (TDD §4.2 and §5.1):
1. Join fields to cells; weight by strawberry acreage. 2. Filter to working hours in local time. 3. REL/RAL from the equations; assert the expected values in config. 4. Rest minutes with the time-weighted method in config; unit-test 5+ hand cases including the edges (WBGT below the limit → 0 rest; WBGT so high that f = 0 → 60). 5. §3395 baseline from hourly air temperature ≥ 95 °F (convert units explicitly), nominal and net. 6. Gap per worker-day; aggregate by cell, zone, and year. 7. Zones by the method in config. 8. Maps and tables.

Constraints: rule thresholds come only from config, so an AB 2243 rule block can be swapped in. Fully vectorized pandas/xarray.

Checks before the checkpoint: the REL/RAL assertions pass; hand-case tests pass exactly; the totals reconcile (sum over cells = zone totals); every number in the tables traces to a file.

Show me the Implementation Plan and wait for approval.
