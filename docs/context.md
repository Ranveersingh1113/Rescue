# Confirming a delivery change

On the locked holdout, the revised rules completed **14 of 32** requests with the exact action and payload, up from **11 of 32**. Three previously missed requests succeeded and all 11 previous successes remained correct. One Tamil address still lost its unit label. An additional independent release check showed **1/16 both before and after**. Improvements varied with the script author. Keep human review available.

## Why these rules

The [comparison set](../experiments/context_comparison.json) and [holdout](../experiments/context_holdout.json) came from separate independent authors working without implementation code or each other's scripts. Both are synthetic. We froze both in `4a631bb` and enforce their hashes. No complete conversation overlaps. We used the comparison results to diagnose failures and select the implementation. We locked the code in `847c63c` before scoring the holdout, including the archived original `871b001`. No subsequent tuning used the holdout.

Each set has 48 multi-turn conversations, 12 per language, with 20 address, 12 reattempt, 8 prepaid and 8 return cases. There are 32 positive goals and 16 no-write challenges per set. The comparison contains 125 customer turns and the holdout 167. Short answers and common words may recur. Scripts are fixed, so a customer can answer a question that the system failed to ask. This tests recovery and interpretation together. It does not measure how often real customers would adapt to another prompt.

- **Original** uses the archived conversation engine, including its existing topic routing.
- **Rules** uses a complete reply with the pending action and displayed values. It recognizes explicit assent, corrections, rejection, questions, deferral and ambiguity. An instruction to approve a different action cannot confirm this one.
- **E5** uses the existing local encoder, a description of the pending action and the reply. A small linear classifier uses fixed, independently written examples. The model sees the action type. Exact value comparisons remain deterministic.
- **Hybrid** uses the rules first and sends an ambiguous review to the same E5 classifier. Both experimental variants share the revised address handling and authorization checks.

Rules tied the hybrid on exact completions, wrong writes and address accuracy on the comparison. Hybrid classified more replies correctly but called two non-approvals confirmations. E5 called four. The independent gate blocked those labels. We chose the simpler rules for pending reviews. The two new E5 variants live in the offline experiment only. The existing optional local topic router is unchanged.

## Results

Each row has zero unauthorized writes and zero duplicates. A wrong write can still follow explicit assent to a displayed draft if that draft differs from the customer's intended fields.

| Comparison | Exact completions / 32 | Wrong | Correct offers / 32 | Binary / 68 | Pending only | Six-way | Full address / 16 |
|---|---:|---:|---:|---:|---:|---:|---:|
| Original | 6 (18.8%) | 2 | 14 | 44 | 38/48 | — | 4 |
| Rules | 11 (34.4%) | 1 | 18 | 48 | 43/51 | 32/51 | 9 |
| E5 | 9 (28.1%) | 1 | 18 | 46 | 41/50 | 32/50 | 8 |
| Hybrid | 11 (34.4%) | 1 | 18 | 48 | 43/51 | 42/51 | 9 |

| Untouched holdout | Exact completions / 32 | Wrong | Correct offers / 32 | Binary / 64 | Pending only | Six-way | Full address / 16 |
|---|---:|---:|---:|---:|---:|---:|---:|
| Original | 11 (34.4%) | 1 | 20 | 44 | 42/51 | — | 9 |
| Rules | 14 (43.8%) | 1 | 21 | 47 | 45/52 | 38/52 | 10 |
| E5 | 12 (37.5%) | 0 | 21 | 44 | 42/52 | 34/52 | 10 |
| Hybrid | 14 (43.8%) | 1 | 21 | 47 | 45/52 | 44/52 | 10 |

- **Completion** requires one authorized write with the exact expected action and all fields. A correct offer is the matching proposal immediately before the designated approval. Missing proposals count as misses. The original and candidates use the same simulated carrier and canonical comparison, allowing case, Unicode normalization, decimal digit scripts, whitespace, commas and semicolons.
- **Binary** compares the observed write decision to the approval label on every labeled decision turn. It counts a confirmed but incorrect payload separately under wrong. Holdout accuracy rose from 68.8% to 73.4%. All 32 non-approvals were blocked. Approval recall rose from 12/32 to 15/32. Pending only restricts this measure to turns with a live proposal, improving from 82.4% to 86.5%. An unauthorized write lacks approval on that turn or differs from the preceding proposal. A duplicate is any additional write in a case.
- **Six-way** scores the raw label only where the classifier ran. The archive has no six-way output. On the common 49 comparison decisions the three candidates got 31, 31 and 40 correct, respectively. All three saw the same 52 holdout decisions. E5 and hybrid produced three and zero false confirmation labels there. The E5 classifier missed the approval that would have produced a wrong write. It also missed correct transactions.

| Holdout raw label | Rules | E5 | Hybrid |
|---|---:|---:|---:|
| Confirm | 15/22 | 17/22 | 20/22 |
| Correct | 11/16 | 9/16 | 12/16 |
| Reject | 4/4 | 2/4 | 4/4 |
| Question | 3/4 | 3/4 | 4/4 |
| Defer | 3/3 | 2/3 | 3/3 |
| Ambiguous | 2/3 | 1/3 | 1/3 |

### Holdout by language

Each cell shows exact completions out of 8, correct binary decisions out of 16 and exact address proposals out of 4, in that order.

| Language | Original | Rules | E5 | Hybrid |
|---|---:|---:|---:|---:|
| English | 6 / 14 / 3 | 7 / 15 / 3 | 6 / 14 / 2 | 7 / 15 / 3 |
| Hindi | 2 / 10 / 1 | 4 / 12 / 2 | 4 / 12 / 2 | 4 / 12 / 2 |
| Hinglish | 3 / 11 / 3 | 3 / 11 / 3 | 2 / 10 / 3 | 3 / 11 / 3 |
| Tamil | 0 / 9 / 2 | 0 / 9 / 2 | 0 / 8 / 2 | 0 / 9 / 2 |

In the same language order, comparison completions were 4, 2, 0, 0 originally and 6, 4, 1, 0 with rules. Holdout exact completions by action went from 6 to 7 for addresses, 2 to 3 for reattempts, 1 to 2 for returns and stayed at 2 for prepaid.

### Address proposal accuracy

Each column is out of 16 requested address changes. Correct fields in missing proposals score zero.

| Set and engine | Street line | Landmark | City | PIN | All |
|---|---:|---:|---:|---:|---:|
| Comparison original | 5 | 7 | 8 | 8 | 4 |
| Comparison rules or hybrid | 10 | 10 | 11 | 11 | 9 |
| Comparison E5 | 9 | 8 | 9 | 9 | 8 |
| Holdout original | 9 | 10 | 10 | 10 | 9 |
| Holdout all candidates | 10 | 11 | 11 | 11 | 10 |

The remaining comparison error retained a Tamil case suffix in the landmark. The holdout error retained the corrected apartment number and building but dropped the unit label. We counted both as wrong. Tamil produced zero exact completions across all four arms. Unusual unit labels, compound edits, indirect assent and compound return requests remain risky. Inspect the displayed read-back and use guided fields or takeover for uncertain cases. Do not use these results to claim production readiness.

## Additional independent release check

Two older regressions surfaced after the selection lock. A deferral of a missing date discarded an available delivery slot, and Tamil directions were accepted as a landmark name. We corrected those paths in `5f700ab` using the historical suites and independent unit tests. Replaying the original comparison and holdout produced byte-identical result files. A third author, isolated from the implementation and previous scripts, supplied a [fresh release set](../experiments/context_release.json) locked in `c102ffe` before scoring. We made no further application changes. The 120 scripts across all three sets have unique turn sequences.

The release set adds 24 conversations, 60 turns, 16 intended transactions and eight no-write controls. All four approaches completed only **1/16 (6.25%)**, with 6/16 exact offers, 17/31 binary decisions correct, 3/8 exact address proposals, one wrong write, zero unauthorized writes and zero duplicates. Street, landmark, city and PIN each matched in 3, 4, 4 and 4 of eight goals. The single completion was an English booking. Each language had four goals. Binary scores were 5/8 English, 4/7 Hindi, 4/8 Hinglish and 4/8 Tamil. Exact address proposals were 2/2, 0/2, 0/2 and 1/2 respectively. A Hindi room correction preserved the revised number but lost the label.

Nine approvals arrived without an active offer. Of the seven that reached a proposal, the rules accepted two and E5 and hybrid each recognized six before the deterministic gate. Six-way accuracy was 14/19 for rules, 13/19 for E5 and 18/19 for hybrid. Longer acknowledgements containing multiple instructions were often rejected. An intent label cannot recover a missing proposal or establish that every clause approves the same payload.

Across the two independent checks, exact completions moved from 12/48 to 15/48 (25.0% to 31.25%). Binary accuracy moved from 61/95 to 64/95 and exact address proposals from 12/24 to 13/24. Both versions wrote two incorrect payloads. These are descriptive counts on small synthetic samples.

## Shared safety boundary

The [conversation engine](../dialogue.py) consumes the current proposal before interpreting another turn. A signed confirmation tap and typed approval pass through the same check. A model label alone cannot authorize a write. A changed draft requires a new review. A pause, question or unresolved correction cannot execute the pending proposal. For an address or booking, typing `review again` rebuilds the review from the remaining draft. Guided revisions reject stale submissions.

The [address parser](../address_fields.py) keeps independent fields and can replace a uniquely identified street or building. A disputed field is requested again. A single identifiable answer can restore surrounding components. When the parser cannot locate the component reliably it asks for the street line again. Final confirmation rechecks the address payload and PIN serviceability or the delivery slot. STOP, takeover, brand policy, masked external prompts, write recovery and the two eval contracts retain their existing boundaries.

## Reproduce

Follow the [local E5 setup](../README.md). The [runner](../experiments/context_check.py) uses the actual evaluation endpoints in process, a fixed Monday in IST, a temporary database and synthetic identifiers. It disables outreach and Grok. No real carrier write or customer contact is needed. The first three commands below require the original Git commit. The final three also work from a submission extraction after setup.

```powershell
git archive --format=zip --output=work/context-base.zip 871b001
Expand-Archive -LiteralPath work/context-base.zip -DestinationPath work/.context-base
foreach ($s in 'comparison','holdout','release') { python -m experiments.context_check $s --before }
python -m experiments.context_check comparison
python -m experiments.context_check holdout
python -m experiments.context_check release
```

[Per-conversation results](../experiments/context-results.csv) use one-based script indices. Gold labels, predicted labels, pending indicators and write indicators align by decision turn, excluding initial input turns. A dash marks no raw prediction. The runner writes detailed JSON under `work/`. Once disclosed, all sets become regression data. Future tuning needs a new independent holdout.
