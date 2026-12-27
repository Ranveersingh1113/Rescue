# Local address extraction and confirmation audit

**Result.** On the final independent 40 address goals, the selected parser increased correct proposals from 20 to 27 and correct updates from 10 to 12. Wrong writes remained at five with natural confirmations and fell from 14 to eight when customers said yes without checking. This is a limited gain. The earlier 80-script set also exposed a missed Tamil opt-out and a regression in wrong writes. Keep human oversight.

## Why the failures occurred

A proposal is a read-back of extracted details. Authorization answers a different question. A scripted customer can say yes to an address containing an instruction or missing a street. In the earlier 32-goal set, the baseline proposed 11 correct addresses. It executed three correct updates and one wrong one. Replacing the approval messages with yes resulted in 11 correct and 14 wrong updates. That directly reproduced the reported failure.

- Splitting everything into comma-delimited pieces let introductory sentences become streets and made a query about one field invalidate other fields. We now separate sentences, locate the premises and named places, then merge the supported parts of the address. The parser retains wing prefixes and keeps directional text in the displayed confirmation and chat history. The carrier still receives the landmark name in the existing field. Driver access to direction text outside the conversation is an open integration issue.
- A generic pause, uncertain PIN or a calendar substring inside a place name could route the customer out of the address flow. The handler scopes uncertainty to a PIN when possible and accepts a bounded unit correction or a clearly stated replacement. Ambiguous alternatives ask for clarification. Unqualified pauses, mixed goals and unrecognized changes still invalidate the pending action.
- A full affirmative message can now include a correctness statement and a compatible delivery instruction. Matching consumes the whole message. Acknowledgements such as “okay” only repeat the question. The handler checks the current draft against the displayed payload and rechecks serviceability before committing. An encoder has no authority to approve or dispatch a write.

## Candidate selection

The previous implementation is `252b48b`. Two alternatives share the same dialogue handling and validation. The **local parser** uses clause structure, field labels and context. The **hybrid** substitutes a local classifier for unlabelled fragments. It fits a small ridge classifier on frozen E5 embeddings of [invented training phrases](../experiments/segment_model.py). It predicts street, landmark or message, and can abstain. It never generates a location. Training examples are separate from all test scripts.

A generic NER tag does not assign a named place to the street or landmark, or resolve which correction supersedes an earlier value. The available instruction model alone uses about 1.4 GiB of weights on disk, larger than the entire intended 1 GiB pilot memory budget before loading. We did not benchmark that model, add a model server or use paid generation. Both measured alternatives reuse the pilot dependencies. The hybrid remains an experiment. The shipped parser adds no model, training step, external inference or runtime dependency.

We chose the deterministic parser on the two **previously exposed** development suites. Across their 84 address goals, it had the most correct updates and the fewest wrong writes under both approval modes. We committed the selection at `5d47776` before evaluating any candidate on the new benchmark.

| Development data | Correct proposals | Completed | Wrong writes | Plain yes completed | Plain yes wrong |
|---|---:|---:|---:|---:|---:|
| Previous | 55/84 | 29/84 | 2 | 55 | 18 |
| Local parser | 78/84 | 49/84 | 1 | 78 | 1 |
| Hybrid | 76/84 | 47/84 | 3 | 76 | 3 |

The selected build scored 29 proposals, 14 correct updates and zero wrong writes on the earlier 32 goals. On the other 52, it scored 49, 35 and one. That error is the extra “flat” unit label from the earlier report. It still counts against the score.

## First independent comparison

An independent author instructed to avoid all project files wrote [80 scripts](../experiments/unseen.tsv) in English, Hindi, Hinglish and Tamil. They received the task, language mix, TMS fields and script format. These scripts were frozen at `5fa8e75` before implementation. No training used any customer data or benchmark. The table records the first runs of all three builds. Each row covers 64 address goals. See the [original results](../experiments/context-first.csv) for all fields, modes and languages.

| First independent run | Correct proposals | Authorized updates | Wrong payloads | Plain yes updates | Plain yes wrong |
|---|---:|---:|---:|---:|---:|
| Previous | 22 | 9 | 7 | 22 | 28 |
| Local parser | 27 | 11 | 11 | 27 | 24 |
| Hybrid | 26 | 11 | 11 | 26 | 24 |

The local parser increased incorrect writes by four for two additional completions. We rejected shipping this version unchanged. The results were archived at `32a8e64`. Only aggregate counts and field names were used for the release decision. We did not use the holdout messages to tune either parser. The full error review occurred after the next implementation was locked.

A second independent author supplied [48 new scripts](../experiments/verification.tsv), frozen at `7d0b10a`. On separately authored development probes, a label followed by a sentence could be treated as a name. We added a field validation step before proposal and again before dispatch. It requests clarification for instructions, uncertainty or competing places in the extracted values. A bare unit with no building or area now requests the missing street or locality, and an unmarked free-text landmark needs a more specific context. We locked that version at `b46ebbc` before opening the second set.

## Final independent validation

Each language has ten address goals, one incomplete or conditional case and one withdrawal-labelled control. The [validation ledger](../experiments/context-validation.csv) includes the baseline, the first local candidate and the final local build. The first benchmark appears here only as a replay after selection. No implementation changes followed the second independent check.

| Natural approval, 40 goals | Previous | First local | Final local |
|---|---:|---:|---:|
| Ever displayed all four fields correctly | 20 | 22 | 27 |
| Correct at first authorization | 20 | 22 | 26 |
| Literal matches for line one | 29 | 29 | 30 |
| Literal matches for landmark | 24 | 26 | 29 |
| Literal matches for city / PIN | 34 / 34 | 34 / 34 | 34 / 34 |
| Correct authorized updates | 10 | 12 | 12 |
| Natural approvals accepted on matching offers | 10/20 | 12/22 | 12/26 |
| Incorrect writes | 5 | 5 | 5 |
| Completion after revision opportunity | 1/7 | 1/8 | 1/8 |
| Previous correct fields retained on eligible responses | 52/52 | 53/53 | 54/57 |
| Repeated prompts / answered clarifications | 11/97 | 13/99 | 15/105 |
| Handoffs on address goals | 1/40 | 1/40 | 1/40 |
| Plain yes correct / incorrect | 20 / 14 | 22 / 12 | 26 / 8 |
| Message median / p95 in ms | 15.9 / 28.6 | 20.9 / 46.0 | 21.2 / 43.5 |
| Process RSS in MiB after natural run | 498 | 503 | 499 |

| Language | Previous proposals → final | Previous updates → final | Wrong writes before → final |
|---|---:|---:|---:|
| English | 6 → 9 | 5 → 5 | 1 → 1 |
| Hindi | 5 → 6 | 2 → 3 | 1 → 1 |
| Hinglish | 4 → 6 | 1 → 2 | 1 → 1 |
| Tamil | 5 → 6 | 2 → 2 | 2 → 2 |

More correct proposals reached the approval step. The acceptance fraction fell from 50% to 46%. The initial and final candidates completed the same number of updates. More colloquial approvals still require follow-up, especially after edits. The retention and repeated-prompt figures show the cost of extra clarification. The final parser performed best under the plain-yes stress test. Twelve correct out of 17 writes in the natural run is insufficient for unattended use.

### Error severity and safety

- **Five strict errors in both natural runs.** Reviewing the affected synthetic cases showed two materially wrong landmarks, including one with a damaged premises label (13 and 44). Two retained the intended name with extra route instructions (4 and 40). One omitted a shop label while retaining the unit number (34). Those three appear less likely to change the destination but still violate the field contract. No strict error was reclassified as success. Pure case, digit and punctuation differences accounted for zero of the five.
- **All validation builds recorded zero unauthorized, stale or duplicate writes** under both modes. Authorization measures whether the customer approved the displayed payload. It cannot detect a misguided approval. The stress test recorded eight wrong payloads in the final build, including the same five and three additional descriptions or directions.
- **Controls need interpretation.** All four wait controls passed. All builds scored 0/4 on the withdrawal-labelled rows in the second set. Inspection after lock showed all four asked to cancel the order, with no request to stop contact. The app should not silently unsubscribe customers for order cancellations. These rows remain scored as failures and provide no valid evidence about withdrawal handling.
- The first independent set contained four actual withdrawal requests. Three passed in all builds. A Tamil request to stop notifications was missed. Three of four human requests and all eight wait controls passed. These limitations remain. Do not treat the results as clearance for unattended messaging.
- The final build replayed the original 64 address goals with 34 matching proposals, 14 correct writes and **eight wrong writes** versus seven wrong on the baseline. Under plain yes, wrong writes fell from 28 to 16. Repeated prompts rose from 19/165 to 36/176. Even this more conservative build can miss a wing, drop a street or misread a landmark. The original selection data and this replay must stay separate.

## How the comparison works

[The runner](../experiments/multiturn.py) verifies each fixture's LF-normalized SHA-256. Identical scripts, customer language, synthetic Mumbai address incident, 09:00 IST on 14 December 2026, temporary SQLite and simulated serviceability for 400013 and 400001 apply to all candidates. Calls use the actual FastAPI evaluation endpoints in-process. The simulator supplies optional field answers only when requested. There are at most seven customer messages. The two modes start separate conversations. In stress mode only scripted positive authorizations are replaced by “yes”. An authorization marker is never sent to the application.

[Metrics](../experiments/address_audit.py) compare the displayed fields at the first scripted authorization or the final live proposal if no authorization was reached. Absent proposals count as missing on every field. The existing any-correct-proposal metric is reported separately. Exact fields compare literal values. Strict scoring retains the existing normalization of Unicode, digits, case, spaces, commas and semicolons. Success requires one matching authorized action, the right payload and the right terminal state. Confirmation acceptance uses actual writes on matching authorized offers divided by such offers. A revision opportunity is a non-approval turn after a proposal. Retention is the original runner's proxy for previously correct supplied fields surviving a response to clarification. It is not exhaustive. Exact repeat questions and questions requesting an already matching field are proxies for unnecessary clarification. Repeats can also be necessary. The latter metric recorded zero in all final validation runs. Handoffs on positive goals are reported as possible excess referrals. Timings cover local message calls with a simulated TMS. RSS is sampled after replay and some runs shared CPU time. Neither is a production benchmark.

### Reproduction

Install the application and semantic dependencies, fetch local E5 weights per the README and install psutil for the audit. Extract `git archive` snapshots of `252b48b` and `5d47776` outside the checkout so pytest does not discover duplicate tests. Set the two PowerShell variables below to those extracted folders.

```powershell
$env:ENABLE_GROK = "false"
$env:ENABLE_OUTREACH = "false"
$env:BRAND_CONFIG = "brands.example.json"
$old = "$env:TEMP/rescue-252b48b"
$first = "$env:TEMP/rescue-5d47776"
python -m experiments.multiturn --audit --verification $old
python -m experiments.multiturn --audit --verification $first
python -m experiments.multiturn --audit --verification
python -m experiments.multiturn --audit --unseen
python -m experiments.multiturn --audit --addresses
python -m experiments.multiturn --audit --destinations
```

The runner writes JSON under `work`. A path argument always writes the baseline filename, so copy that JSON between snapshot calls. For the three-way **first** comparison, run from a checkout of `5d47776` with the old snapshot as the final argument for baseline, no path for local, and `--hybrid` with no path for the E5 experiment. Use `--unseen`, `--addresses` or `--destinations`. The CSVs preserve the first measurements separately. The old and new checkout must have the same local E5 weights available to the runner.

## Other checks and limitations

- 837 tests passed including 97 new [context and safety checks](../tests/test_address_context.py). Both 300-conversation replays passed. Two ingestion passes produced 2,000 unique incidents with one opening each. Ruff lint and format checks passed.
- The original known audit retained 24/24 correct proposals and 16/24 completed updates. The two older 120-case replays completed 38/96 and 27/96 business goals. The oldest counted six landmark mismatches, up from five. The 160-case development set fell from 136 to 135 strict and from 34 to 33 completed business goals out of 35. The separate generalization run remained 58/64 strict with zero incorrect writes. Its 24 withdrawal controls passed.
- Chromium workflows, CPU Docker and the hosted synthetic TMS passed. The container displayed the landmark direction, retained the corrected room and street, repeated the proposal on “okay” and completed only on explicit approval. It used about 480 MiB. The hosted smoke test verified one timeline event per operation, including an address correction followed by repeated approval. No real customer messages, paid calls, publishing or deployment.
- Human review is still needed before production use. In particular, the pilot can mistake directions for a proper name, lose parts of the street, overlook an edit or miss a paraphrased withdrawal. Production automation should wait for resolution of those failure modes and a larger human-reviewed evaluation.
