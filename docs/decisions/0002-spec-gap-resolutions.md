# ADR 0002: Resolving gaps between the SRS and the research results

- Status: accepted; the SRS should be updated to match
- Date: 2026-12-20
- Sources: SRS (25 Nov 2026), Status Report (3 Dec 2026), Phase 2 labelling guide

A review of the SRS against the 3 December status report and the labelling guide
found six inconsistencies. This record states what the code does about each one.

## 1. The stop rule uses the median remaining time, in hours

**Gap.** SRS §6.5 defines R(k) as the *expected* remaining time, in days. The research
switched to the *median*, because the mean was dominated by PRs left idle for
weeks. It also states the rule in hours ("reassign after round 3 if a person needs
8 hours, after round 5 if a day").

**Decision.** R(k) is the median remaining time in hours. The priors hold one R(k)
curve per task type (`remaining_median_hours`). The rule recommends reassigning at
the first round where R(k) ≥ H. H defaults to the fallback path's median × 8 hours
per day, and the user can override it for each task.

## 2. M is the median of a lognormal; the fit tolerance is 10%

**Gap.** SRS §6.2 sets μ = ln M, which makes M the *median*, while PERT reads M as
the *most likely* value (the mode). A lognormal reproduces O and P exactly only
when M = √(O·P), so NFR-02's "three-point fits reproduce the inputs" cannot hold
for asymmetric inputs. Even the SRS's own example misses: fallback (2, 3, 5) is
off by 5.1%.

**Decision.** Keep the SRS formula: M is exactly the median, and O and P are the
5th and 95th percentiles. The library emits `AsymmetricEstimateWarning` when O or P
is reproduced worse than 10%, and the app shows that warning. NFR-02's fit target
becomes: *M exact; O and P within 10%, or else a visible warning*. The
closed-form-versus-simulation targets (1% for the mean, 5% for the variance) are
unchanged and tested.

## 3. Seven task types, matching the labelling guide

**Gap.** FR-05 lists five types: bug fix, feature, docs, refactor and test. The
Phase 2 labelling guide uses seven, adding *maintenance* and *other*.

**Decision.** `TaskType` has seven values: fix, feature, docs, refactor, test,
maintenance and other. Common aliases are accepted ("bug fix" → fix,
"chore" → maintenance). Priors must cover all seven.

## 4. Silent merges: deferred to v0.2, recorded now

**Gap.** 41% of merged PRs had no human review. The v0.2 queue model in SRS §6.4
step 4 sends every agent-path task through a reviewer queue.

**Decision.** v0.1 has no queues, so this has no effect yet. When FR-10 is built,
the priors gain a per-type `p_review`. Only agent-path draws that need review join
a queue; the rest are reported as their own path, as a quality risk rather than a
fast success (Paper Plan, last reviewer objection).

## 5. The CSV gains optional classic-PERT and actual-time columns

**Gap.** The Task entity (SRS §7.1) has an optional classic PERT O/M/P, and FR-13
fixes finished tasks at their actual time. The §7.2 CSV has columns for neither.

**Decision.** The 14 SRS columns are unchanged and still accepted on their own.
Four optional columns are added: `pert_o, pert_m, pert_p` and `actual`.
`depends_on` takes ids separated by `;`.

## 6. Default priors are dated placeholders until the notebooks are in

**Gap.** Models fitted on 2025 data overestimate 2026 durations (drift), and the
fitted values from notebooks nb03–nb05 are not yet available to the tool.

**Decision.** `src/aipert/data/priors.json` holds `placeholder: true` values with a
source and date. The app shows a warning banner while `placeholder` is true, and
every forecast export records the priors' source and date (NFR-04). Before v0.1,
replace the file with the nb03 path fits and the nb04 stop-rule curve.

## Smaller choices

- **Within-path spread.** `Task.sd()` includes the spread within each lognormal
  path as well as the between-path term, as SRS §4 says the tool does. The SRS §4
  table counts the between-path term only. With σ = 0 the library reproduces that
  table exactly; this is tested.
- **Rework rounds (FR-13).** Rounds drive stop-rule alerts only. They do not change
  `p` in v0.1, because that would need a fitted continuation curve (RQ3) that the
  tool does not have yet.
- **Calendar.** A forecast of *d* working days ends on working day ⌈d⌉, counting the
  start day as day 1. The working week is Mon–Fri or Sun–Thu.
