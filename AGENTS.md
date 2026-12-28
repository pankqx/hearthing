# For Claude and Codex working in this repository

Read RULES.md before changing anything in `desk/`. Pankaj approves scope and rules.

- Never edit, delete or commit `journal.jsonl`. Never read `.env`.
- Never add code that places an order or connects to a broker's order API.
- Never send raw prices to a model. The brief carries derived figures only.
- A change that can alter a forecast or a score needs a new protocol number and a line in the RULES.md change log. Say so in the pull request.
- A feed or model failure must be visible. Do not fill gaps with estimates or another model.
- Every time-dependent function takes the time as an argument. Test the edge, such as 8:59 and 9:00.
- Standard library only in `desk/`. `live-chart/` has its own tests; run them if you touch it.
- One branch per change. The model that wrote a major change does not review it.

Test: `python3 -m unittest`, and the same inside `live-chart/`.
