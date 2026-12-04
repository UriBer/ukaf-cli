# What the agents spent, and what shipped

ukaf 0.1.0 · sponsor the work: https://github.com/sponsors/UriBer

The export has 12 events. List price is $40.702400. The invoice (on-demand only; Included and Free bill as zero) is $32.800000. 3 features account for $27.852000 list and $31.200000 billed. Overhead is $12.850400 list and $1.600000 billed. Feature totals plus overhead equal the export.

## Adding up to the export

| | Events | Tokens | List price | Billed |
| --- | ---: | ---: | ---: | ---: |
| northwind/widgets#18 Invoice export | 2 | 9215000 | $10.140000 | $7.300000 |
| northwind/widgets#19 Fix the footer year | 1 | 222000 | $0.152000 | $0.000000 |
| northwind/widgets#21 Rewrite billing | 3 | 15480000 | $17.560000 | $23.900000 |
| Overhead / unattributed | 6 | 25361400 | $12.850400 | $1.600000 |
| **Total** | **12** | **50278400** | **$40.702400** | **$32.800000** |

## Features

### northwind/widgets#18 — Invoice export

Invoice export (northwind/widgets#18) is a tier M change: 260 hand-written lines across 2 files (2005 lines in lockfiles or generated files are not counted). Planning ran 2h 0m 0s, development 5h 0m 0s, testing 2h 0m 0s, deploy and acceptance 1h 0m 0s, fixes 0s. Those five intervals meet end to end and add up to 10h 0m 0s.

| Stage | Duration | List price | Billed |
| --- | ---: | ---: | ---: |
| Planning / spec | 2h 0m 0s | $0.000000 | $0.000000 |
| Development | 5h 0m 0s | $10.140000 | $7.300000 |
| Testing / CI | 2h 0m 0s | $0.000000 | $0.000000 |
| Deploy + acceptance | 1h 0m 0s | $0.000000 | $0.000000 |
| Fixes | 0s | $0.000000 | $0.000000 |
| **Total** | **10h 0m 0s** | **$10.140000** | **$7.300000** |

DORA lead time = Testing / CI + Deploy + acceptance = 3h 0m 0s.

### northwind/widgets#19 — Fix the footer year

Fix the footer year (northwind/widgets#19) is a tier S change: 16 hand-written lines across 1 files (0 lines in lockfiles or generated files are not counted). Planning ran 30m 0s, development 30m 0s, testing 20m 0s, deploy and acceptance 20m 0s, fixes 0s. Those five intervals meet end to end and add up to 1h 40m 0s.

| Stage | Duration | List price | Billed |
| --- | ---: | ---: | ---: |
| Planning / spec | 30m 0s | $0.000000 | $0.000000 |
| Development | 30m 0s | $0.152000 | $0.000000 |
| Testing / CI | 20m 0s | $0.000000 | $0.000000 |
| Deploy + acceptance | 20m 0s | $0.000000 | $0.000000 |
| Fixes | 0s | $0.000000 | $0.000000 |
| **Total** | **1h 40m 0s** | **$0.152000** | **$0.000000** |

DORA lead time = Testing / CI + Deploy + acceptance = 40m 0s.

### northwind/widgets#21 — Rewrite billing

Rewrite billing (northwind/widgets#21) is a tier XL change: 1710 hand-written lines across 5 files (8020 lines in lockfiles or generated files are not counted). Planning ran 2h 0m 0s, development 1d 2h 0m 0s, testing 8h 0m 0s, deploy and acceptance 5h 0m 0s, fixes 7h 0m 0s. Those five intervals meet end to end and add up to 2d 0h 0m 0s.

| Stage | Duration | List price | Billed |
| --- | ---: | ---: | ---: |
| Planning / spec | 2h 0m 0s | $0.000000 | $0.000000 |
| Development | 1d 2h 0m 0s | $16.240000 | $21.500000 |
| Testing / CI | 8h 0m 0s | $0.000000 | $0.000000 |
| Deploy + acceptance | 5h 0m 0s | $0.000000 | $0.000000 |
| Fixes | 7h 0m 0s | $1.320000 | $2.400000 |
| **Total** | **2d 0h 0m 0s** | **$17.560000** | **$23.900000** |

DORA lead time = Testing / CI + Deploy + acceptance = 13h 0m 0s.

## Reconciliation: PASS

- [ok] list price: features + overhead = export: $40.702400 == $40.702400
- [ok] billed cost: features + overhead = export: $32.800000 == $32.800000
- [ok] tokens: features + overhead = export: 50278400 == 50278400
- [ok] events: features + overhead = export: 12 == 12
- [ok] list price by model = export: $40.702400 == $40.702400
- [ok] billed cost by model = export: $32.800000 == $32.800000
- [ok] tokens by model = export: 50278400 == 50278400
- [ok] events by model = export: 12 == 12
- [ok] northwind/widgets#18 stage list = feature list: $10.140000 == $10.140000
- [ok] northwind/widgets#18 stage billed = feature billed: $7.300000 == $7.300000
- [ok] northwind/widgets#18 stage tokens = feature tokens: 9215000 == 9215000
- [ok] northwind/widgets#18 stage events = feature events: 2 == 2
- [ok] northwind/widgets#18 stage durations = feature duration: 36000000000 == 36000000000
- [ok] northwind/widgets#18 DORA lead time = testing + deploy: 10800000000 == 10800000000
- [ok] northwind/widgets#18 stages are the five consecutive names: planning → development → testing → deploy → fixes
- [ok] northwind/widgets#19 stage list = feature list: $0.152000 == $0.152000
- [ok] northwind/widgets#19 stage billed = feature billed: $0.000000 == $0.000000
- [ok] northwind/widgets#19 stage tokens = feature tokens: 222000 == 222000
- [ok] northwind/widgets#19 stage events = feature events: 1 == 1
- [ok] northwind/widgets#19 stage durations = feature duration: 6000000000 == 6000000000
- [ok] northwind/widgets#19 DORA lead time = testing + deploy: 2400000000 == 2400000000
- [ok] northwind/widgets#19 stages are the five consecutive names: planning → development → testing → deploy → fixes
- [ok] northwind/widgets#21 stage list = feature list: $17.560000 == $17.560000
- [ok] northwind/widgets#21 stage billed = feature billed: $23.900000 == $23.900000
- [ok] northwind/widgets#21 stage tokens = feature tokens: 15480000 == 15480000
- [ok] northwind/widgets#21 stage events = feature events: 3 == 3
- [ok] northwind/widgets#21 stage durations = feature duration: 172800000000 == 172800000000
- [ok] northwind/widgets#21 DORA lead time = testing + deploy: 46800000000 == 46800000000
- [ok] northwind/widgets#21 stages are the five consecutive names: planning → development → testing → deploy → fixes
- [ok] list price by tier + overhead = export: $40.702400 == $40.702400
- [ok] billed cost by tier + overhead = export: $32.800000 == $32.800000
- [ok] every shipped lead time is testing + deploy: median lead time 10800000000 µs over 3 changes

## Delivery (DORA)

- Deploy frequency: 0.70 / week (successful production deployments).
- Lead time (median of testing + deploy): 3h 0m 0s.
- Change failure rate: 1/3 (33%).
- Time to restore (median fixes stage on failed changes): 7h 0m 0s.

## Cost by complexity

The tier is the higher of the two gates. Hand-written lines are additions plus deletions on files that are not lockfiles or generated. S: under 50 lines and at most 3 files. M: 50–299 lines or 4–10 files. L: 300–999 lines or 11–30 files. XL: 1000 lines or more, or 31 files or more.

| Tier | Features | SLOC | List price | Billed |
| --- | ---: | ---: | ---: | ---: |
| S | 1 | 16 | $0.152000 | $0.000000 |
| M | 1 | 260 | $10.140000 | $7.300000 |
| L | 0 | 0 | $0.000000 | $0.000000 |
| XL | 1 | 1710 | $17.560000 | $23.900000 |

## What to change

### 1. Turn off Fast mode for cloud agents (model picker: Fast = off) and rerun those jobs at the standard rate.

- Evidence: 69% of list cost was Fast (grok-4.7-high-fast), 6 events, list $27.95 of $40.70. On-demand billed on those rows was $31.45. Fast list price on the rate card is the published fast rate; the counterfactual re-prices the same tokens at the matching non-fast model.
- Impact: Saves about $15.75/month billed and $14.00/month of list price.

### 2. Stop on-demand runs that are not attached to a pull request (set their on-demand cap to $0, or run them only inside the included pool).

- Evidence: 3 on-demand events with no pull request billed $1.60 (5% of billed). Models: grok-4.7-high-fast, grok-bot-automation.
- Impact: Saves about $1.60/month billed if those runs stop.

### 3. Block merge while required CI is red, and name an owner who reverts a bad production deploy the same day.

- Evidence: 1 of 3 shipped changes failed (33%): northwind/widgets#21. Median time to restore, which is the fixes stage, was 7h 0m 0s.
- Impact: Holding the failure rate at 15% would avoid about 231 minutes/month of restore time at this deploy rate (successful production deployments).

### 4. Cache the dependency install in CI and skip jobs that already passed on the same SHA. Start with northwind/widgets#21, where testing was 8h 0m 0s.

- Evidence: Median testing stage is 2h 0m 0s and that is 67% of median lead time (3h 0m 0s, which is testing + deploy) across 3 features.
- Impact: A 30% shorter testing stage is about 36 minutes per feature, 108 minutes/month at this feature rate.


## How the numbers were made

- Included and Free rows have billed cost 0. Their list price still comes from the pricing table.
- List price is rounded half-even to a micro-dollar on each event, then summed. The total is the sum of the rows, not a re-price of the totals.
- Fast savings assume the invoice scales with list price: billed saving = billed × (list − non-fast list) / list, per event.
- Bot and Auto skus with no published rate are priced as Grok 4.7 standard. See the pricing file.
- The fixes stage is only time after acceptance (a revert, a restore, or a later commit). Rework before the first green CI stays inside testing.
- DORA lead time equals the testing stage plus the deploy stage. It is not a separate overlapping window.
- These model ids were missing from the pricing table and used the default rate: jev-1.14.0.
- The prompt threshold basis counts uncached input and cache write and includes cache read.
- Long-context list price range $40.702400–$67.059600 USD. Per-request input length is unknown for 7 usage rows. The upper bound prices all tokens in the affected usage at long-context rates.

---

ukaf 0.1.0 · sponsor the work: https://github.com/sponsors/UriBer
