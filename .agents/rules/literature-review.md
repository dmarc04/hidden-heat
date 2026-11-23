---
trigger: model_decision
description: Apply when searching for, summarizing, or citing studies, regulations, or dataset documentation for Hidden Heat
---

# Literature review standards

Output goes to docs/LIT_REVIEW.md. First check the existing entries there, and don't add duplicates.

## Scope: tie every search to a decision
Search only for what serves an open decision in PROJECT_STATE.md or a module I'm working on. Current priority gaps:
1. ERA5-Land (and RTMA) bias for temperature, humidity, and radiation in coastal California / marine-layer fog.
2. WBGT field validation in humid, mild, or coastal agriculture (versus desert studies such as Imperial/Coachella).
3. AlphaEarth or embedding-based crop mapping accuracy, especially for strawberries or plastic-mulched crops.
4. Microclimate and heat over plastic mulch / strawberry beds.
5. Strawberry harvest work rates, shift timing, piece-rate effects, and metabolic rate.
6. Heat illness among Central Coast farmworkers; status of Cal/OSHA §3395 revisions (AB 2243).
At most 8 new sources per pass unless I ask for more. Prefer peer-reviewed work, government documents, and dataset documentation.

## Entry format (under 150 words each)
```
### [Short ID] Author(s) (Year). Title. Journal/Publisher.
- Link: DOI or URL (opened: yes/no) | Access: full text / abstract only / paywalled
- Published: YYYY | Data period: YYYY–YYYY | Temporal relevance: current / dated but foundational / superseded by X
- Study area and comparability to the Pajaro/Salinas Central Coast: …
- Method: 1–2 sentences
- Key numbers: 2–4 findings with units
- Supports: Module 1/2/3 or Background → the specific decision it informs
- Limitations: …
```

## Integrity rules (course AI policy: unverified claims count as misconduct)
- Never invent a citation, author, DOI, URL, or number. If you can't open a source, mark it **UNVERIFIED** and don't use its numbers in code or config.
- Quote sparingly. Paraphrase findings and give the page or table for any number.
- When two sources conflict, report both.
- Close each pass with a five-line "What Denise should know" summary and a list of the config values or decisions the new evidence affects.
