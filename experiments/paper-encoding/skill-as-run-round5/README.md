The two skills exactly as the round-5 agents read them (2026-12-04). Encoders, tracers and reviewers were
pointed here, not at skills/.

Changes from round 4 (skill-as-run-round4/):
- paper-to-scientific-accounts: scores without a point estimate, spans of estimates (`interval_kind:
  ESTIMATE_RANGE`), approximate bounds (`value_approximate`), settings with two bounds; a MODEL account kind;
  section 8 traces every figure and table of the paper (`display` items) to its source data or labels it
  (`source_data_status`: NO_SOURCE_DATA, NOT_OPEN, ON_REQUEST), locates values in workbook cells, formatted
  cells and log lines, recomputes numbers derived from several cells (`ValueDerivation`), and records a
  pipeline run by its definition file (`Pipeline`, CWL ports checked). Level 2 now needs every input open.
- review-paper-accounts: the paper-level criteria are judged over the encoding's scope however much of the
  paper it covers (round 4's skip rule removed).
