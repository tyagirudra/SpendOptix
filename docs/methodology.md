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
