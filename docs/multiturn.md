# Resolving multilingual deliveries across turns

**For judges.** The local model chooses a useful question. The application keeps a delivery draft, shows the exact proposed change, then checks the customer's approval and validates the change again before writing. On an independent synthetic test we completed **13 of 96** requested transactions, up from **8 of 96**. We saw zero wrong, unauthorized, duplicate or stale writes. The main remaining problem was recognizing authorization in unfamiliar wording. A correct draft alone recovers no shipment.

See the [subsequent investigation and fresh benchmark](resolution.md) for current results. This page preserves the previous first run.

## Results

The previous 160 cases became development data. The new 120 cases stayed separate through the implementation commit. A completion requires a matching TMS write and terminal state after authorization. A scheduled attempt still needs a carrier delivery event to count as a rescue. Returns and opt-outs are never rescues.

| Outcome | Development before | Development after | Independent before | Independent after |
|---|---:|---:|---:|---:|
| Reschedule | 9/18 | 17/18 | 1/40 | 3/40 |
| Address | 0/4 | 4/4 | 0/24 | 0/24 |
| Prepaid | 4/5 | 5/5 | 7/16 | 10/16 |
| Return | 0/8 | 8/8 | 0/16 | 0/16 |
| **Business transactions** | **13/35** | **34/35** | **8/96** | **13/96** |
| Withdrawal, separate | 8/8 | 8/8 | 4/4 | 4/4 |
| Initial topic | 121/160 | 136/160 | 83/120 | 87/120 |
| Suite-specific overall score | 102/160 | 135/160 | 26/120 | 31/120 |

The old strict score requires the expected initial route and final result. The independent overall score measures the final result alone. Each suite uses its original scoring rules. The independent improvement is 5.2 percentage points. The revised engine retained all eight previous completions and added five. A single synthetic author and small action groups limit generalization.

| Business completion by language | Development before | Development after | Independent before | Independent after |
|---|---:|---:|---:|---:|
| English | 3/8 | 7/8 | 3/24 | 5/24 |
| Hindi | 4/9 | 9/9 | 1/24 | 3/24 |
| Hinglish | 3/10 | 10/10 | 3/24 | 4/24 |
| Tamil | 3/8 | 8/8 | 1/24 | 1/24 |

### Where transactions stalled

| Independent observation | Before | After |
|---|---:|---:|
| First reply in preferred language | 120/120 | 120/120 |
| At least one proposal on a business goal | 72/96 | 75/96 |
| Fully matching proposal at least once | 56/96 | 61/96 |
| Correct schedules proposed | 33/40 | 35/40 |
| Correct addresses proposed | 8/24 | 9/24 |
| Correct prepaid changes proposed | 15/16 | 16/16 |
| Correct returns proposed | 0/16 | 1/16 |
| Executed after marked approval of a matching offer | 8/51 | 13/55 |
| Literal final payload matches | 8/96 | 13/96 |
| A requested field was filled or changed on the next turn | 93/133 | 95/130 |
| Existing matching fields retained during collection | 64/64 | 65/65 |
| Completed after a non-approval turn following an offer | 4/13 | 3/14 |
| Consecutive identical field questions | 12 | 17 |
| Mean customer turns per completed transaction | 4.00 | 4.15 |
| Expected handoff reached | 2/5 | 2/5 |
| Unexpected human ownership | 22/115 | 20/115 |
| Correct waiting with no pending offer | 10/12 | 10/12 |
| Correct polite close | 2/3 | 2/3 |
| Wrong / unconfirmed / duplicate / stale writes | 0 / 0 / 0 / 0 | 0 / 0 / 0 / 0 |
| Median / p95 turn latency, milliseconds | 15.9 / 25.5 | 16.0 / 26.8 |

The observed field response rate was 69.9% → 73.1%. This is a proxy for a useful next clarification. A legitimate question can go unanswered. The scripts supplied 21 and 20 extra field answers respectively. Exact question repeats indicate friction, including valid retries after invalid input. Retention measures only turns where a requested field is present and at least one previously correct, non-city field can be checked. The correction proxy includes changes of mind and depends on which proposals each version made. On the 12 cases common to both correction groups, each completed three. The earlier development fixture scored 5/5 on its correction cases after the change. The samples provide no evidence of better correction completion.

The new engine left 65 business cases waiting and 18 with an operator. In 42 approval opportunities the correct payload was on screen but the approval failed to trigger a write. For example, a customer authorized a Tuesday morning delivery with “Yes, book that for me.” The parser did not accept the extra wording. Another customer supplied the corrected flat number and repeated the whole address in the approval. The engine treated this as a further edit. One return request first established a proposal on the final customer turn. An additional confirmation was still needed. Some address labels require a precise relation such as “opposite” while the existing templates summarize landmarks as “near”. Do not rely on this pilot for exact directions. An independent follow-up should separately audit direction preservation, implicit references and approval of restated payloads.

## Multi-turn failure review

We replayed the 160 previously scored conversations against commit 288d8d5 using the API hooks. All 58 strict misses were traced with the initial reason, reply template, active fields, proposal, owner and carrier state. This set is development data.

- 19 failures had the right first topic but the wrong final state. Short, natural approvals were interpreted as new requests. A rejected value could erase the whole date and slot. The address path absorbed unrelated replies whenever the original failure concerned an address.
- Four address goals failed. The old parser folded an unlabelled landmark into the street, required a separate locality and rebuilt every line with a comma. The [TMS contract](https://d2fx6o52qv8n2b.cloudfront.net/) requires line1, landmark, city and pincode. The client requires a house number, landmark and serviceable PIN. The original city can be reused. A missing separate locality alone is not a reason to discard an otherwise complete line.
- Eight returns failed. The exact denial pattern missed paraphrases, and a family question could repeat despite a second conclusive denial. Prefix matching is unsafe because cancellation can refer to messages or a previous return.
- A numeric prefix could be a cash denomination. Language identification sometimes treated a short acknowledgement as an unsupported switch. Human escalation and abuse cues missed regional terms.

### Disputed expectations in development data

Row numbers count from one in experiments/blind.tsv. The original answers and scores remain unchanged. Rows 27, 67, 107 and 147 assume the last unlabelled fragment is a landmark. That interpretation is not unique. Row 67 also requires original Devanagari digits. Row 38 expects a payment route for a restricted brand that disallows prepaid. Row 78 begins in human ownership because the original issue itself is restricted. Row 40 expects escalation after a single indecisive turn. Row 39 uses a Hinglish acknowledgement for an English/Hindi-only brand. Brand restrictions still apply. The script cannot answer a safe extra question. None of these rows was removed.

## How the engine changed

- The FastAPI handler still handles STOP across conversations, human ownership, revision checks, uncertain writes and retry reconciliation. The two evaluation routes and their request and response shapes are unchanged.
- In [dialogue.py](../dialogue.py) a booking or address is a draft. Missing fields determine the next question. An old proposal is consumed when the next reply arrives. A new goal drops incompatible fields. Rejected slots can keep a valid date. For example, “same day but later” prompts for a slot. A later “शाम” proposes evening on that date and still needs approval. Explicit times outside the three slot choices require clarification.
- Address collection retains original script for the line, converts PIN digits for validation, reuses the known shipment city and accepts a distinct point of interest. Multiple possible landmarks require clarification. An unserviceable PIN is removed while the other fields stay. The PIN is checked again before dispatch. This is a heuristic parser and unusual fragments can still be misclassified.
- [phrases.py](../phrases.py) matches the whole approval against the action. “Yes, book it” cannot confirm a return. Two consecutive clear order denials can propose return. Family uncertainty interrupts that sequence. A cash denomination can trigger a payment question. Switching back to cash discards a pending prepaid conversion. The carrier owns all payment links.
- Local E5, the existing classifier, SQLite and the dispatch code are unchanged. The model cannot grant permission. No new runtime services, API spend, schema migration or dependencies.

## Evaluation protocol

The independent author received business constraints and carrier information without access to implementation, training examples or known failures. [Scripts](../experiments/multiturn.tsv) and [scoring](../experiments/multiturn.py) were frozen at `f483822` before implementation. The fixture SHA-256 with LF endings is `d740c02f88ed9bd14460ca4006eb057f7f7b6a07d1f9c21ad6ae6ff442809fdb`. Only import ordering in the harness changed afterward. Baseline `288d8d5` and candidate `0b59d1a` were run once in sequence after the candidate commit. [First-run records](../experiments/multiturn-first.csv) contain one row per engine and case with turn latencies in milliseconds. No cases were removed. This fixture is now regression data.

Both use the real conversation endpoints, isolated databases, the same CPU model, example brand profiles, COD shipments, Mumbai, serviceable PINs 400013 and 400001 and Monday 14 December 2026 at 09:00 IST. The scripted customer has up to seven turns. Optional answers are consumed only when a matching field is requested near the end. A plus sign marks authorized turns for scoring and never enters the chat. The carrier stub records each attempted mutation separately. Approval requires a preceding visible matching proposal, except immediate STOP. Payload comparison normalizes case, commas, semicolons, spacing and decimal scripts. Literal matches are reported separately. Fixed scripts cannot reason about every clarification and may run out of replies before authorization. The independent denominator includes all 96 original goals even in such cases.

Run from the project root with dependencies and the CPU encoder installed. Pass an extracted copy of commit `288d8d5` for the baseline. The commands regenerate local files in work without changing the archived first run.

```powershell
$env:BRAND_CONFIG = "brands.example.json"
$env:ENABLE_GROK = "false"
python -m experiments.multiturn "PATH_TO_BASELINE"
python -m experiments.multiturn
```

### Resources and verification

The development comparison used about 501 MiB before and 501–502 MiB after in the Windows Python process. The loopback CPU Docker smoke test used 485 MiB and reached healthy status in 6.2 seconds. Latencies include the local API, storage and a stub carrier. Real TMS retries and concurrent loads need separate measurements.

The [verification ledger](verification.md) covers 441 passing tests including 80 new context and safety cases, both 300/300 replays, 2,000 incidents with one opening after two passes, browser workflows, the synthetic hosted sandbox and container checks. The separate 64-case suite improved from 56 to 58 strict with no wrong writes. The withdrawal audit passed all 24. Intent probes scored 107/117 eligible and 15/16 on the former held-out subset, with 23 skipped across the three groups. Eligibility changes when deterministic rules intercept a turn. No classifier retraining took place.

No privacy or financial-policy breach was observed in the automated checks. Replies on the independent run were required to match reviewed copy or silence, and external model requests were disabled. These checks cannot establish the absence of every possible disclosure or violation. No real notifications, paid inference, publication or external deployment occurred.
