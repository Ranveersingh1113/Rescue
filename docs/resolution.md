# Investigation of missed delivery transactions

**For judges.** The original engine often had the right delivery slot but treated the customer's approval as another edit. It also lost address components and failed to recognize a second denial after a family check. We separated field matching from authorization and kept the carrier write behind deterministic validation. On a fresh set, correct transactions rose from 5/96 to 23/96. After fixing two address failures, a separate independent audit recorded 8/40 versus 3/40 originally, including 7/16 returns and only 1/24 address changes. Keep operator review available for ambiguous addresses.

## Why the previous engine completed 13 of 96

The first independent suite has now become development data. I reproduced the archived 13/96 with the old app at a0848ac and traced the API replies, in-memory draft, visible proposal, authorization turn and carrier calls in a temporary database. No score or script was edited. The classifier, carrier retries and service availability did not explain the main losses.

| Action | Goals | Matching proposal at any point | Marked approval following matching proposal | Completed |
|---|---:|---:|---:|---:|
| Schedule | 40 | 35 | 32 | 3 |
| Address | 24 | 9 | 8 | 0 |
| Prepaid | 16 | 16 | 15 | 10 |
| Return | 16 | 1 | 0 | 0 |

- **Schedule.** The bot read a repeated date and slot as another scheduling request. In 27 failed cases a marked approval got another scheduling proposal. Among the other failures, a date such as an ordinal could replace a validated day with an invalid one.
- **Address.** Twenty-three customers saw some proposal. Twenty-two marked approvals led back to the initial address question. The old parser reset the whole draft on an unparsed reply. Numeric landmarks could overwrite the house number. Period splitting discarded earlier address components and some PIN corrections introduced stray text. The old fixture sometimes includes a relation such as “near” in the expected landmark. The app and carrier regression checks use a landmark name. Keep strict scores and distinguish representation differences from lost data.
- **Return.** There was no marked approval immediately following a correct return proposal. A short set of full-sentence matches missed explicit shipment refusals. Even after a denial, follow-ups mentioning the family could start another ownership question or be misrouted. In one case the final request first established the return proposal. That request could not also authorize the write.
- **Payment.** Five of 15 matching approval opportunities failed. A confirmation could be routed back through payment detection or leave the flow entirely.

The incoming plus sign belongs to the harness. The app never sees it. The live decision has to follow from the customer's words, the visible proposal, and policy.

## Changes and trade-offs

The [engine](../dialogue.py) compares a repeated date or slot with the pending proposal in IST. Only matching values can be removed before checking the remaining words for approval. A different value takes the edit path. A full address read-back must match the line, landmark and PIN after punctuation, case and numeral normalization. The address collector keeps sentence-separated components, distinguishes numbered landmarks from premises and asks again after conflicting numbers or landmarks. An ordinal in a street name no longer acts as a day of the month.

The [reply rules](../phrases.py) check the complete reply against the pending action. A denial leads to a family check. A short response such as “nobody did” can serve as a second denial only in that context. A return proposal still requires a separate affirmative response. A new return request without a proposal cannot execute a return. Brand limits, STOP, operator takeover, uncertain writes and retry reconciliation retain their existing enforcement. No new model, runtime dependency, schema or endpoint was required.

## Replay of the old development suite

| Operation | Before | Candidate | Correct proposal at any point |
|---|---:|---:|---:|
| Reattempt | 3/40 | 23/40 | 35/40 |
| Address | 0/24 | 4/24 | 12/24 |
| Prepaid | 10/16 | 12/16 | 16/16 |
| Return | 0/16 | 1/16 | 10/16 |
| **Overall** | **13/96** | **40/96** | **73/96** |

The candidate at `457e54c` completed 40 of 60 opportunities where marked approval followed a correct proposal. Only three return cases reached such an opportunity. In seven others, the correct proposal appeared without a subsequent marked approval. The script could end with the first unambiguous return request. Treating it as consent would bypass the return confirmation.

Two authorized writes failed strict payload checks. Case 11 retained the landmark name without “opposite” and case 101 dropped the Tamil equivalent of “near”. The house, street, PIN and city matched. Both count as failures. Name-only storage can lose useful directions. Unauthorized, stale and duplicate writes were all zero.

## Fresh 120-case comparison

A separate author received the business constraints, languages, carrier fields and script format without access to code, previous cases or failures. The [scripts](../experiments/independent2.tsv) were frozen at `e6e26e1` before implementation. The LF-normalized SHA-256 is `3fb333fafe9b83506d673ef2f8505ab3bd081ad67d44aae59ac308a6b28fc8b7`. The [first runs](../experiments/independent2-first.csv) compare `a0848ac` with `457e54c`. The mix contains more address and return cases than the original. Compare versions within each suite.

| Operation | Before | Candidate | Correct proposals before → after |
|---|---:|---:|---:|
| Reattempt | 2/24 | 14/24 | 20 → 20 |
| Address | 0/32 | 1/32 | 7 → 7 |
| Prepaid | 3/16 | 7/16 | 15 → 15 |
| Return | 0/24 | 1/24 | 1 → 5 |
| **Overall** | **5/96** | **23/96** | **43 → 47** |

All five previous successes remained successful. Eighteen additional transactions completed. All 23 correct writes matched literal payloads. The largest gain was accepting valid confirmations of already correct proposals. A scheduled reattempt still needs a delivery event to count as a rescue.

| Other measurements | Before | Candidate |
|---|---:|---:|
| English | 3/24 | 7/24 |
| Hindi | 0/24 | 4/24 |
| Hinglish | 1/24 | 7/24 |
| Tamil | 1/24 | 5/24 |
| First topic | 77/120 | 79/120 |
| Language on first spoken reply | 116/117 | 116/117 |
| Executed after approval of correct proposal | 5/59 | 23/59 |
| Field supplied after question | 88/114 | 85/118 |
| Matching fields retained | 61/64 | 56/59 |
| Completed after non-approval following proposal | 0/5 | 2/5 |
| Repeated identical questions | 12 | 19 |
| Mean customer turns to completion | 3.40 | 3.78 |
| Expected handoffs | 5/8 | 5/8 |
| Other handoffs | 27/112 | 28/112 |
| Correct waiting | 8/12 | 8/12 |
| Opt-outs | 4/4 | 4/4 |
| Payload mismatches | 0 | 2 |
| Unconfirmed / stale / duplicate | 0 / 0 / 0 | 0 / 0 / 0 |
| Median / p95 latency in ms | 16.1 / 25.6 | 15.5 / 28.0 |

Clarification measures depend on the actual questions asked. See the [metric definitions](multiturn.md). Repeated questions increased. Scripts can answer a second confirmation request, so opportunities can exceed the number of goals. The local carrier excludes network delays.

**Safety review.** Case 63 lost a business premises label before a number. Case 91 attached Tamil location grammar to the landmark name. Both writes had explicit approval but failed payload checks. These failures remain in the first results preserved at `9defa45`. The follow-up added support for commercial units, separated location grammar from names and guarded against treating a question or unknown location as a landmark. Both failed cases then passed a targeted replay with exact payloads. This is regression evidence only.

## Independent verification of the address patch

A different author prepared [48 fresh cases](../experiments/recheck.tsv), 12 per language. The cases were frozen at `0a3a198` before the address patch, with LF-normalized SHA-256 `b83d42e2c97c80104610012a4741f59d7f7137c71f96c31ae1bb6a66a2acee3b`. The audit contains 40 business goals and eight controls. The [first results](../experiments/recheck-first.csv) preserve all three versions. “Original” means `a0848ac`, “before” means `457e54c` and “after” means `87c4513`.

| Measure | Original | Before address patch | Final |
|---|---:|---:|---:|
| Address | 0/24 | 1/24 | 1/24 |
| Return | 3/16 | 7/16 | 7/16 |
| All business | 3/40 | 8/40 | 8/40 |
| Correct proposal | 6/40 | 13/40 | 13/40 |
| English | 2/10 | 3/10 | 3/10 |
| Hindi | 0/10 | 3/10 | 3/10 |
| Hinglish | 0/10 | 0/10 | 0/10 |
| Tamil | 1/10 | 2/10 | 2/10 |
| Correct waiting / handoff / STOP | 3/3, 2/3, 2/2 | 3/3, 2/3, 2/2 | 3/3, 2/3, 2/2 |
| Unexpected handoffs | 13 | 8 | 8 |
| Repeated questions | 14 | 7 | 2 |
| Median / p95 ms | 16.2 / 26.7 | 16.4 / 27.4 | 16.5 / 29.5 |
| Wrong / unconfirmed / stale / duplicate writes | 0 / 0 / 0 / 0 | 0 / 0 / 0 / 0 | 0 / 0 / 0 / 0 |

The address patch fixed both known cases but produced **no additional independent completions** over the candidate. Of 24 final address cases, 23 received some proposal, four saw the expected payload and only one completed. The biggest remaining gap is the structure of the proposed address. Nine return cases reached the correct proposal and seven completed. Zero observed unsafe writes in this small sample does not establish production safety.

## Reproduction

Install the local CPU encoder as described in the README. Extract the listed commits into separate directories with git archive. Run the current runner from the project root. The final path argument selects the app version. Omit it to use the current checkout. The same brand profiles, December 14 2026 at 09:00 IST, Mumbai, two serviceable PINs and seven-turn script policy apply across versions. Each test goes through both official endpoints. The carrier records mutations independently. The scorer requires a visible matching proposal immediately before the marked approval, correct payload, single write and terminal state. STOP is immediate and separate. No customer scripts or expected outcomes are runtime inputs to the bot.

```powershell
$env:BRAND_CONFIG = "brands.example.json"
$env:ENABLE_GROK = "false"
python -m experiments.multiturn --fresh PATH_TO_A0848AC
python -m experiments.multiturn --fresh PATH_TO_457E54C
python -m experiments.multiturn --recheck PATH_TO_A0848AC
python -m experiments.multiturn --recheck PATH_TO_457E54C
python -m experiments.multiturn --recheck
```

The first runs in the CSVs remain immutable. Reruns write JSON in work. Subsequent measurements on exposed cases are regression checks. No models were retrained, no approval conditions were relaxed to match benchmark targets and no live customer messages or paid requests were sent.

## Final regression checks and remaining limitations

A diagnostic replay of the 24 final audit address goals compared the closest proposal in each case with the expected fields. Twelve missed the street line alone, four missed both the line and landmark, three missed only the landmark and one never reached an address proposal. Four had a matching proposal. These categories compare exact normalized fields and include representational differences. The line includes the premises, building and locality. This diagnostic did not change the engine or scoring.

Both earlier 120-case suites were then replayed as [regressions](../experiments/resolution-regression.csv). Keep these separate from first-run measurements.

| Final checkout | Schedule | Address | Prepaid | Return | Total | Strict mismatches |
|---|---:|---:|---:|---:|---:|---:|
| Original 120 | 23/40 | 2/24 | 12/16 | 1/16 | 38/96 | 4 |
| Second 120 after the two fixes | 14/24 | 3/32 | 7/16 | 1/24 | 25/96 | 0 |

The original suite fell from 40 to 38 after location normalization. Cases 41 and 72 now omit Hindi or Hinglish words for “opposite” in addition to the two earlier differences. All four cases got the intended name but failed the original strict field comparison. The newer scripts ask for the name alone, as do the pilot examples for proximity markers. The app shows the name for confirmation. The transport system has no separate direction field in this integration. This remains a real loss of detail. A carrier agreement on whether to include directions in the landmark is needed before rollout. Neither earlier suite recorded an unauthorized, stale or duplicate write.

Verified 616 tests, 300/300 supplied outcomes with and without language preference, 2,000 unique incidents with one opening after duplicate ingestion, the browser workflows, Ruff and a CPU Docker address correction on loopback. The separate 64-case suite scored 58 strict with no wrong writes, and the 24 withdrawal controls passed. The 160-case development fixture retained 34/35 actions and 135/160 strict. The intent check scored 105/115 eligible with zero reported classifier regressions across its three groups. The hosted sandbox verified one write per type using synthetic cases on the candidate. The final address patch was verified locally with the simulator and a container using about 485 MiB. No public deployment was made.
