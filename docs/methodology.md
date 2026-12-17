# SpendOptix data methodology

## Source rows and canonical entities
`data/raw/inventory.csv` is preserved unchanged. Its 30 source rows contain
`property_name`, `type`, `cpm_inr`, and `monthly_users`; no source organization,
measurement date, methodology, or definitions are supplied.

Each row receives a source row ID and retains its source name and existing
inventory row ID. A candidate canonical entity ID groups rows using normalized
name tokens for JioHotstar, ZEE5, JioTV+, and Aaj Tak. This produces 26
candidate entities from 30 rows. The groups are marked **Potential overlap**:
they are not claims of duplicate inventory, confirmed ownership, or audience
independence. Other relationships are **Unknown**, not assumed Independent.
All 30 source rows remain visible, exportable, and auditable.

Reach is never summed across related or unknown entities. In this dataset,
audience metrics are unavailable, so combined reach is returned as `null`.

## Audience metric handling
`monthly_users` is copied without alteration to `reported_monthly_users` and
retained under the legacy `monthly_users` API field. Since the source defines
neither the metric nor geography or date, it is labeled **Unknown metric**,
**Unknown geography**, and **Unverified**. It must not be described as India
MAU, downloads, unique visitors, or planning reach.

No gender, age, household-income, or metro distributions are in the source.
Those fields are `null`; they are not generated from category or property
names. Audience filters that need those measurements cannot produce a
substantiated match. The UI and API show no numeric audience reach.

## Taxonomy and inventory quality
Only the source `type` value is retained as the environment label, and even it
is marked as not independently verified. Platform, media format, geography,
categories, languages, and affinities are `Unknown` or unavailable because the
CSV provides no supporting evidence. The filter vocabulary remains available,
but a value does not imply that any property supports it.

Video quality is separate from media type. Existing project references remain
attached to five **Candidate** rows; they were not independently revalidated
during this pass and do not establish inventory-wide Premium status. The other
25 rows are **Unverified**. No row is marked verified Premium.

Advertising eligibility is **Unverified** for all rows because the source
does not document ad availability, restrictions, age suitability, or
publisher approval. Consequently, no row is currently planning-eligible.
Budget planning refuses to allocate unverified rows.

## CPM and floor CPM
The source CPM is preserved. Its source, date, placement, gross/net basis, and
quote status are unknown, so CPM quality is **Unverified** unless a repeated
cluster is flagged. Eight rows share an exact ₹70 CPM; the cluster is labeled
**Outlier** for source verification, not because a market-rate benchmark was
assumed. Other repeated source values are noted as flags but are not changed.

Floor CPM is a retained legacy estimate: the supplied CPM multiplied by the
original property/type heuristic factor. It is labeled **Estimated**, is
capped at the supplied CPM, and is not a publisher quote or clearing price.

## Data quality score
The 100-point score uses these weighted components:

| Component | Maximum |
| --- | ---: |
| Audience metric reliability | 20 |
| Audience source quality | 15 |
| Geographic relevance | 10 |
| Taxonomy confidence | 15 |
| Pricing confidence | 15 |
| Advertising eligibility | 10 |
| Data freshness | 5 |
| Entity duplication/overlap risk | 10 |

Each component includes its score and a reason. Missing evidence earns zero.
The source CPM’s presence earns 2 of 15 pricing points, without implying
validity. Current records therefore score 2/100 and are labeled **Insufficient
evidence**. A score describes evidence completeness, not guaranteed accuracy.

## Filtering and planning
Selections within one filter dimension use OR; different dimensions use AND.
Unverified taxonomy does not match a requested specific value. Demographic
filters cannot match because their distributions are absent. Filters are
never relaxed automatically.

The inventory endpoint reports source rows separately from planning-eligible
rows. Average CPM is calculated only for planning-eligible rows with supported
CPMs. Combined reach is available only when audience metrics are verified and
cross-property independence is documented; otherwise it is `null`.

`GET /api/candidates` returns the original loaded source rows as a separate
exploratory view, with a warning and per-record limitations derived from the
existing evidence fields. Exploratory relevance labels use supplied inventory
type, existing Candidate video evidence, supplied CPM bounds, relationship
status, and the active campaign filters. They are investigation cues, not
verified matches. The response includes source-row and candidate-entity counts
and supports sorting by name, type, supplied CPM, estimated floor CPM, or
relevance. Evidence status distinguishes source-provided, estimated,
unverified, unknown, and potential-overlap fields.

The endpoint does not filter source rows, relax campaign filters, change
planning eligibility, or create campaign matches. The UI presents this view
only after an explicit user action and provides a return to the
campaign-filtered results.

Budget allocations require advertising eligibility and a supported CPM.
Allocations are split in integer paise so the total reconciles to the input
budget. Audience totals remain unavailable unless metrics and overlap are
supported.

## Known limitations
- No publisher or measurement sources, audience metric definitions, dates, or
  geographic definitions were included in the source CSV.
- No property is confirmed Eligible, Restricted, or Not suitable; all are
  Unverified rather than guessed.
- Candidate video references are inherited from the earlier project and have
  not been independently rechecked here.
- The repeated ₹70 CPM cluster is suspicious but its cause is unknown.
- The candidate entity groups are name-based and require publisher/supply-path
  confirmation.
- Replacing Unknown fields requires documented evidence and a source/as-of
  date; this implementation intentionally does not fabricate alternatives.

## Synthetic demo dataset
`data/demo/inventory.json` contains six fictional records. It is not created by
the real CSV transformation and is loaded only by `/api/demo/*` routes. Every
audience count and segment, CPM, floor CPM, platform, environment, category,
language, premium tier, and advertising-eligibility value is a synthetic
assumption. The demo loader marks these values as `Synthetic assumption` and
rejects malformed or duplicate IDs.

The demo demonstrates how filter, interpretation, export, and allocation
workflows behave; it does not simulate market data. A demo allocation uses an
equal budget split and computes illustrative impressions as allocated budget
divided by the synthetic CPM, multiplied by 1,000. It does not report combined
or unique reach. Audience estimates are shown per record only because audience
overlap is unknown. Every demo CSV row includes the demo label and limitations.

The demo and real paths have distinct inventory, analyze, plan, options, and
export endpoints. The demo is not merged into `/api/health`, `/api/inventory`,
`/api/candidates`, `/api/ai/plan`, or `/api/export`. Demo eligibility is a
workflow-only assumption and never changes the real `is_planning_eligible`
rule.

## Zero-results evidence summary
Real inventory responses include a summary of source records evaluated,
records matching all supplied filters, planning-eligible matches, and records
excluded from planning. The response separately counts known mismatches
against supplied source values and records with missing or unverified evidence
for selected filters.

For example, a supplied CPM number can be compared numerically with a requested
cap, but that comparison does not verify the price. A taxonomy label can be
present in the source while the taxonomy itself remains unverified. Such cases
are described as evidence gaps, not verified campaign matches. Counts can
overlap across different fields; the response says so and returns the original
filters unchanged.

Evidence-gap entries identify what is missing and what kind of evidence would
help resolve it. Core planning gaps also call out unsupported CPM and
unverified advertising eligibility. Audience measurement is identified as
necessary to report reach, not as a requirement for a CPM-only allocation.
Record-level diagnostics are included for explicit review; they do not
automatically relax filters or make a record eligible.

## Browser-local shortlist
The shortlist uses localStorage in the user's browser. Stable source-record IDs
prevent repeated additions, and `real:` and `demo:` keys keep fictional demo
records distinct from real source rows. Saved entries are snapshots for later
review and do not change filters, planning eligibility, API data, or exports.
The interface surfaces storage or invalid-data errors rather than silently
discarding them. Clearing browser storage removes the shortlist.
