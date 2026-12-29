# Synthetic validation and benchmarks

Use these reproducible workloads to check financial results, exported
evidence and review files against independent expected results. Run the
commands from the repository root after [setting up the environment](development.md#development-and-verification).
For timings from discovery through HTML and XLSX export, use the
[file workflow benchmark](development.md#file-workflow-benchmark).

[Secondary comparisons](#secondary-comparison-acceptance) ·
[Bounded correspondence](#bounded-correspondence-acceptance) ·
[Analyst review](#analyst-review-scale-acceptance)

## Reconciliation workloads

The seeded generator in [`scripts/synthetic_data.py`](../scripts/synthetic_data.py)
creates reproducible synthetic CSV pairs with different headers and a
two-column key. In the legacy workload, every 100 key groups include 70
equal pairs, 10 small variances, 8 larger variances, 4 A-only, 4 B-only
and 4 ambiguous groups. The files include credits, zeros, sub-cent values,
leading-zero identifiers, shuffled records, quoted commas and newlines,
and Unicode.
Expected counts and totals come from construction plans and integer
ten-thousandths. The generator does not import TallyDiff.

The first command runs the integration test used in CI. The next two run developer benchmarks.

```bash
uv run pytest tests/test_realistic_data.py
uv run python -m scripts.benchmark --memory
uv run python -m scripts.benchmark --groups 50000 --tolerances 0.01 --profile
```

The benchmark defaults to the grouped-detail workload at 1,000, 10,000, and
50,000 **key groups**, comparing both `unique` and `grouped_by_key` with exact
and `0.01` tolerance on the same seeded exports. Every 100 groups include
40 one-to-one exact, 10 small variances, 10 mismatches, 10 one-sided keys,
and 30 multi-row keys. Examples include split totals, credits, zeros,
offsets, large sub-cent amounts and zero-net one-sided groups.
Use `--workload legacy --modes unique`
for the earlier workload, or `--groups 10000 50000 100000 --tolerances 0.01`
for a larger comparison. It separately times CSV generation, header
inspection/mapping/ingestion, reconciliation, exception serialization and
independent verification. It also reports total elapsed time. Verification
checks every key/category, group amounts and
signed deltas, counts, control and tolerated totals, exact source-row accounting,
and exported exception keys against the independent integer construction plans.
This benchmark exercises CSV ingestion. Its timings do not measure XLSX parsing.
No product behavior is changed by these scripts.

`--memory` adds a separate, slower `tracemalloc` pass so instrumentation does
not distort the reported timing pass. Its peak is an estimate of Python
allocations across the fixture and pipeline, including expected results.
It excludes process RSS and native Arrow or browser memory. `--profile` prints
standard-library cProfile cumulative costs from another instrumented pass.

### Generate a pair for Streamlit

```bash
uv run python -m scripts.synthetic_data --groups 10000 --seed 42 --write
```

This writes CSVs and an expected-results summary only under the ignored
`benchmark_output/` directory. Map `Vendor ID` ↔ `Supplier` and
`Invoice Number` ↔ `Invoice Ref`, with `Invoice Amount` ↔ `Gross Amount`.
The summary defaults to tolerance `0.01`. Use `--tolerance 0` for exact mode.
Add `--workload grouped --mode grouped_by_key` to generate the grouped-detail
workload and its grouped expected-results summary. Without `--write`, generation
stays in memory. Do not commit generated files.

### Key normalization

The normalization workload has independently constructed canonical keys and
original source keys, with case, Unicode whitespace, punctuation, ASCII zero
prefixes, and composed-rule variations. Its successful fixtures keep original keys
injective within each source. Separate tests deliberately introduce collisions.
The oracle uses integer construction plans without importing TallyDiff's
normalization or reconciliation implementation. Legacy and grouped workloads
remain available unchanged.

The benchmark runs Unique records and Grouped modes. The second command
writes a smaller pair with the grouped expected results.

```bash
uv run python -m scripts.benchmark --workload normalization --groups 100000 --tolerances 0.01
uv run python -m scripts.synthetic_data --workload normalization --groups 10000 --mode grouped_by_key --write
```

The benchmark prints the normalization flags to use, and its reconciliation
measurement includes normalization and collision preflight. Generated files and
summaries stay under ignored, unpackaged `benchmark_output/`. Do not commit them.

Deterministic v0.4 synthetic validation covers up to **100,000 canonical key
groups**, with **181,258 File A rows** and **182,138 File B rows**, in both Unique
and Grouped modes at tolerance **0.01**. This large stress run uses CSV. Moderate
integration fixtures separately exercise CSV ↔ CSV, CSV ↔ XLSX, XLSX ↔ CSV, and
XLSX ↔ XLSX, version 5 mapping profile round trips, exports, review and collision blocking.
The validation checks every expected key/category, exact amounts and deltas,
control totals, row accounting, original evidence, and complete exception export.
The 100,000-group check uses synthetic data only. It does not set a product
limit. Timings depend on hardware, Python version and workload composition.
No timing threshold is part of CI, and the measurements cannot predict
capacity on another machine.

### Secondary-comparison acceptance

The dedicated `comparison` workload preserves the earlier `legacy`, `grouped`,
and `normalization` workloads. Frozen checks captured from the committed baseline
compare historical CSV bytes, every expected group, and financial/category
summaries across nine seed/scale/shuffle configurations and both modes.

File A has `Vendor ID`, `Invoice Number`, `Department`, `Currency`, `Posting Date`,
and `Amount`. File B has `Supplier`, `Invoice Ref`, `Cost Center`, `Currency Code`,
`Document Date`, and `Gross Amount`. The three ordered comparisons are Department
↔ Cost Center, Currency ↔ Currency Code, and Posting Date ↔ Document Date.
The generator uses only the standard library. Expected money is constructed from
integer ten-thousandths, and expected categories, review partitions, exact sets,
statuses, and source evidence come from construction plans. No TallyDiff engine,
normalization, comparison model, presentation, or export helper supplies expected
answers. AST/import checks and adversarial verifier tests guard that separation.

Normal pytest validation uses **20,000 canonical groups**, **34,600 File A rows**,
and **43,600 File B rows**, with all three secondary fields and tolerance
**0.0100**, in both modes. A 300-group representative workload separately covers
CSV/CSV, CSV/XLSX, XLSX/CSV, and XLSX/XLSX in both modes with equivalent text
evidence. Focused typed-cell cases retain exact numeric/date representation
differences. Formula-looking CSV or literal XLSX text is distinct from a formula
cell. A high-cardinality grouped case checks 1,256 versus 1,257 distinct evidence
values without truncation and accounts for all 2,514 source rows.

Verification checks every ordered finding/category/amount/delta, comparison
mapping/value/status, exception/accepted-tolerance partition, original key/raw
evidence/source row, both financial identities, complete export column/cell order,
JSON arrays, and repeat bytes against the oracle. It also covers physical
shuffle determinism, normalized-key/original-secondary differences, collisions,
v5 configuration round trips, v1–3 migration, filter-independent export, and
unchanged seven-column zero-comparison CSV bytes.

```bash
uv run pytest tests/test_comparison_oracle.py tests/test_comparison_benchmark.py tests/test_realistic_comparisons.py
uv run python -m scripts.benchmark --workload comparison --groups 10000 50000 100000 --tolerances 0.01 --memory
uv run python -m scripts.synthetic_data --workload comparison --groups 10000 --mode grouped_by_key --write
```

The comparison workload's amount mapping is `Amount` ↔ `Gross Amount`.
Its optional generated files stay under ignored `benchmark_output/`. Timings
measure CSV and include independent verification. They do not measure XLSX
parsing, Streamlit/browser rendering, process RSS, or native allocations.
The separate `tracemalloc` pass measures Python allocations across generation,
ingestion, reconciliation, export, and the oracle/verifier. It is deliberately
excluded from the untraced timing pass.

Measured on **CPython 3.14.7, 64-bit AMD64, Windows 10 build 19045**, seed **42**,
tolerance **0.01**, with all **three comparisons** active. All six runs verified
every finding, comparison, source row, financial identity, and complete export
against independent construction. Validation exercised up to **100,000 generated
canonical key groups**, with **173,000 File A rows** and **218,000 File B rows**,
in both modes. Each timing is a single untraced run in this environment.
The table shows seconds for each phase and peak MiB of Python allocations
from a separate full-pipeline `tracemalloc` pass, including the verifier.
The observations provide no capacity or service-level guarantee and set
no CI timing threshold.

| Groups | Mode | A / B rows | Generate | Ingest | Reconcile | Export | Verify | Total | Peak MiB |
| ---: | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 10,000 | Unique | 17,300 / 21,800 | 0.468 | 0.803 | 1.130 | 0.485 | 3.082 | 5.968 | 134.6 |
| 10,000 | Grouped | 17,300 / 21,800 | 0.508 | 0.767 | 1.261 | 0.378 | 3.139 | 6.054 | 122.5 |
| 50,000 | Unique | 86,500 / 109,000 | 3.162 | 4.120 | 6.712 | 2.845 | 15.101 | 31.941 | 684.9 |
| 50,000 | Grouped | 86,500 / 109,000 | 3.754 | 5.258 | 7.004 | 1.746 | 13.511 | 31.274 | 624.0 |
| 100,000 | Unique | 173,000 / 218,000 | 6.508 | 10.843 | 15.131 | 5.820 | 35.164 | 73.466 | 1372.7 |
| 100,000 | Grouped | 173,000 / 218,000 | 6.515 | 9.458 | 11.890 | 3.389 | 29.075 | 60.327 | 1249.8 |

The table measures the complete configured comparison workload. No separate
run measured overhead with comparisons disabled on the same data. Raw benchmark
output stays under ignored `benchmark_output/`, without entering release artifacts.

### Bounded-correspondence acceptance

The dedicated `scripts/subset_oracle.py` workload leaves all four historical
`scripts/synthetic_data.py` recipes and their frozen hashes unchanged. It uses
the asymmetric Amount/Gross Amount schema and the three directional secondary
mappings above. A 32-scenario cycle covers ordinary pairs and missing singletons,
full and residual subsets in both directions, signed credits, zero anchors,
physical duplicates, singleton rivals, offsets, singleton-only and no-exact
solutions, both-multiple and missing duplicated groups, secondary case/whitespace/
blank/Unicode differences, subcent values, and large-value cancellation. Positions
98 and 99 in each 257-group block replace their normal recipe with 12-candidate
and 13-candidate boundary cases. Seeds change exact integer amounts. Optional
physical shuffling assigns source ordinals from the final construction plan.

The independent oracle uses only the standard library. It combines
integer ten-thousandths with signed dynamic-programming sum states,
physical-row bitmasks and multiplicity saturated at two. It retains the
first two witnesses in cardinality then source-row order. Independent
`math.comb` ranks determine examined counts. It never calls
the product's subset enumeration, Decimal summation, classification, normalization,
models or serializers. Known raw/canonical keys support normalization without
using the product normalizer. AST/import/no-float guards enforce this separation.
Four new frozen scale/seed/shuffle configurations preserve CSV SHA-256, full
summaries and complete ordered-truth hashes alongside the historical checks.

`scripts/subset_benchmark.py` runs the product and checks every parent finding,
original source object, row ordinal/key/raw evidence, policy field, status/reason,
selected subset, residual, ordered witness, counter, completeness flag and
secondary comparison. Construction-derived CSV/JSON checks compare the entire
byte sequence, including key order, exact amounts and every nested reference.
Corruption tests attack financial and evidence changes, missing or reordered
witnesses/residuals, incorrect counters, false completeness, omitted inference
review, secondary status, and CSV/JSON fields and ordering.

Normal pytest uses **20,000 groups**, **23,101 File A rows**, **35,428 File B rows**,
seed **42**, shuffle seed **77**, tolerance **0.01**, and all three comparisons.
It verifies **13,795 analyzed groups**, **7,516 inferences**, **377,034 planned and
reserved combinations**, and **370,624 examined combinations**. Separate 257-group
tests cover all four CSV/XLSX combinations with equivalent text evidence, with
normalization both disabled and enabled. Existing numeric/date XLSX conversion,
collision-before-search, profile/UI and package-artifact checks remain active.
Selected formulas and Excel errors still block ingestion. Feature-disabled Unique
and Grouped runs have no analysis, no policy and no subset-search calls.

```bash
uv run pytest tests/test_subset_oracle.py tests/test_subset_benchmark.py tests/test_realistic_one_to_many.py
uv run python -m scripts.subset_oracle --groups 1000 --seed 42 --shuffle-seed 77 --normalized --write
uv run python -m scripts.benchmark --workload subset --groups 10000 50000 100000 --seed 42 --tolerances 0.01 --modes bounded_one_to_many --memory
uv run python -m scripts.benchmark --workload subset_exhaustive --groups 354 --seed 42 --tolerances 0.01 --modes bounded_one_to_many --memory
uv run python -m scripts.benchmark --workload subset_early_ambiguity --groups 354 --seed 42 --tolerances 0.01 --modes bounded_one_to_many --memory
```

The benchmark reports generation, ingestion, reconciliation, export and full
independent verification separately. Each bounded run also measures and verifies
Unique records on the **same ingested objects**. Those baseline times are separate
from the bounded total and share its generation/ingestion. Peak Python allocations
come from a separate full-pipeline `tracemalloc` pass, including verification and
the subsequent same-input baseline. They do not measure process RSS, native
allocations, XLSX ingestion or browser rendering. Calibration workloads have
354 fixed construction groups regardless of the `--groups` argument. They reserve
exactly `244 × 4095 + 511 + 103 × 3 = 1,000,000` combinations, then verify first
failure, sticky exhaustion, candidate-cap/structural precedence and ordinary pairs.
The exhaustive workload completes every reserved examination. The zero-candidate
ambiguity variant reserves the same amount and examines only **696** combinations.

Measured on **CPython 3.14.7, 64-bit AMD64, Windows 10 build 19045**, seed **42**,
tolerance **0.01**, normalization disabled, with all **three comparisons** active.
Every run passed the complete independent verifier and byte-exact export check.
Each timing is a single untraced run in seconds. Peak memory is in MiB
from the separate Python allocation pass described above. These results
provide no capacity or service-level guarantee and set no CI timing threshold.

| Groups | A / B rows | Generate | Ingest | Reconcile | Export | Verify | Total | Peak MiB |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 10,000 | 11,548 / 17,725 | 0.236 | 0.452 | 3.571 | 0.887 | 3.801 | 8.947 | 165.9 |
| 50,000 | 57,754 / 88,599 | 1.245 | 2.435 | 18.614 | 4.526 | 19.743 | 46.563 | 830.6 |
| 100,000 | 115,505 / 177,167 | 2.666 | 4.990 | 26.411 | 8.722 | 33.962 | 76.751 | 1,603.9 |

| Groups | Analyzed | Inferred | Planned | Reserved | Examined |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 10,000 | 6,900 | 3,757 | 188,553 | 188,553 | 186,065 |
| 50,000 | 34,500 | 18,801 | 942,733 | 942,733 | 930,325 |
| 100,000 | 68,995 | 19,939 | 1,881,329 | 996,487 | 983,335 |

| Analysis status | 10,000 groups | 50,000 groups | 100,000 groups |
| --- | ---: | ---: | ---: |
| unique_exact | 3,757 | 18,801 | 19,939 |
| ambiguous | 1,554 | 7,754 | 8,220 |
| no_exact_subset | 310 | 1,550 | 1,645 |
| singleton_only | 310 | 1,550 | 1,645 |
| bound_exceeded | 39 | 195 | 28,243 |
| not_eligible | 930 | 4,650 | 9,303 |

The 100,000-group workload reaches the fixed budget. Its remaining 3,513
combinations cannot reserve the next 4,095-cost search, so exhaustion becomes
sticky even for later cheaper groups. Unsearched groups retain explicit bounds
and every physical row. The lower inference count is expected policy behavior.

The **Unique records** baseline reuses the same ingested data, tolerance
and secondary mappings. It has no subset policy or analysis, and its
planned, reserved and examined counts are all zero.

| Groups | Reconcile | Export | Independent verify |
| ---: | ---: | ---: | ---: |
| 10,000 | 0.812 | 0.454 | 1.969 |
| 50,000 | 4.490 | 2.254 | 9.551 |
| 100,000 | 8.987 | 4.392 | 18.503 |

The original run wrote its raw output to `benchmark_output/v06-task6-subset-*.txt`.
The repository and packages exclude those logs. These timings include configured secondary
comparisons and all source retention, and do not isolate subset arithmetic alone.

The isolated calibration used the same platform and Python version,
seed **42**, tolerance **0.01**, three comparisons, **354 groups**,
**356 A rows** and **3,163 B rows**.

| Workload | Generate | Ingest | Reconcile | Export | Independent verify | Total | Peak MiB |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Completed exhaustive searches | 0.021 | 0.052 | 12.215 | 0.048 | 4.057 | 16.393 | 12.3 |
| Early ambiguity | 0.018 | 0.048 | 0.079 | 0.058 | 0.231 | 0.434 | 13.9 |

Both plan **1,000,006** combinations, reserve **1,000,000**, analyze **353** groups,
and retain three bounded and two structurally ineligible groups. Exhaustive
search examines **1,000,000** combinations, yielding 174 unique inferences
and 174 completed no-exact searches. Early ambiguity examines **696** combinations and retains
348 ambiguous groups, with no accepted inference. Their same-input Unique
baselines respectively measured reconcile/export/verify **0.034/0.017/0.092** and
**0.037/0.019/0.089** seconds, with zero subset work. These observations demonstrate
why reserved work and examined work must be reported separately.

The validation recommendation is to **keep the current 12-candidate /
1,000,000-planned policy**. These measurements establish deterministic bounded
behavior and expose the cost of completed searches. They do not guarantee latency
or large-file capacity. No constants, runtime behavior, package version or release
artifacts were changed for this validation.

### Analyst review scale acceptance

The independent review oracle validates **20,000 deterministic exceptions in
Unique records mode**, one amount-mismatch row per side, with different physical row
orders, all three dispositions, and Unicode/multiline/formula-looking notes.
It checks complete JSON round trips and reviewed CSV against independently
computed keys, annotations, counts, financial cells, and source ordinals. Original
reconciliation evidence and exception CSV bytes remain unchanged.

```bash
uv run --locked pytest tests/test_review_scale.py
uv run --locked python -m scripts.review_benchmark --groups 1000 5000 20000
```

The measurements below cover 20,000 exceptions on **CPython 3.14.7 /
Windows 10.0.19045**. Each workload size ran in a fresh process with
separate untraced timing and `tracemalloc` passes.

| Phase or artifact | Observation |
| --- | ---: |
| Total measured workflow | 16.209 s |
| Result binding | 4.837 s |
| Review-session JSON export | 0.293 s |
| Review-session JSON load | 0.566 s |
| Reviewed CSV export | 0.368 s |
| Independent verification | 7.079 s |
| Review-session JSON | 1,783,807 bytes |
| Reviewed CSV | 1,929,001 bytes |
| Python allocations observed by tracemalloc, peak | 133.38 MiB |

Independent verification, including repeated binding, export and integrity
checks, contributes substantially to the total. The timings exclude process
startup and the separate memory pass. The peak covers **Python allocations
observed by tracemalloc**. It excludes RSS and native memory and cannot
establish general machine capacity. CI sets no performance threshold. The
optional raw output under ignored `benchmark_output/review_v07.json` stays
out of package artifacts.
