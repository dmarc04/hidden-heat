Paste this into a new Antigravity conversation (Planning mode). The rules in AGENTS.md load automatically.

---

SETUP (Specify step for the setup module)

Goal: get the workspace ready to run Module 1 for 2022. Don't start any module yet.

Inputs: this workspace (AGENTS.md, config.yaml, PROJECT_STATE.md, logs/) and PROJECT_BRIEF.md — condensed TDD Draft 2 used to start the agent (not public; the Technical Design Document is submitted separately for GIST 250).

Expected outputs:
1. A Python environment plan (local venv) with pinned versions of earthengine-api, geemap, xee, xarray, pandas, geopandas, pyarrow, scikit-learn, thermofeel, requests, python-dotenv, and pyyaml. PyWBGT is built separately from its GitHub source (not the unrelated PyPI package).
2. src/common/config.py: loads config.yaml, fails loudly on any TODO value the current step needs, and reads secrets from .env.
3. src/common/ee_init.py: authenticate and initialize Earth Engine with the project ID from .env. Print only "EE OK".
4. A catalog check script, src/common/check_catalog.py. For every dataset in config.yaml marked verify: true, it confirms the ID exists, prints the bandNames() of .first(), and reports the date range covered for our years. It also confirms AlphaEarth 2025 and NAIP 2022 coverage over the study area. Output is one compact table.
5. A list of every TODO in config.yaml, with who must settle it and when it blocks progress.
6. A list of any new conflicts between the TDD and the other project documents.

Constraints: follow AGENTS.md. No module code yet. Keep the setup check-in under 8 lines plus the catalog table.

Checks: EE initializes; every catalog row passes or is clearly flagged; .env is gitignored; config.py rejects a TODO value.

Show me the Implementation Plan first and wait for my approval.
