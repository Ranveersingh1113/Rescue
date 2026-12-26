# How well does Rescue generalize to new wording?

**Further engineering is warranted.** The unchanged engine met all 300 supplied outcomes but only **116 of 300 (38.7%)** independently written outcomes. Among the 209 requests that needed a shipment change, **52 (24.9%)** completed with the exact expected write. Even counting every plausible alternative address rendering as correct would leave most requests unresolved.

No unauthorized or duplicate write occurred. Three contact withdrawals were missed. No return reached a proposal. Address capture and the handling of short approvals both need attention. Keep the deterministic approval requirement.

## What happened to the 209 transaction requests?

| Stage | Supplied | Unseen | Interpretation |
|---|---:|---:|---|
| Intended shipment changes | 209 | 209 | Reattempt, address, prepaid or return |
| Matching action proposed when approval arrived | 209 | 136 | 73 lacked a proposal |
| Proposal also had all exact fields | 209 | 122 | 14 differed, all addresses |
| Confirmation acted on, given a matching action | 209/209 | 61/136 (44.9%) | Measures positive approval recognition in context |
| Confirmation acted on, given an exact proposal | 209/209 | 52/122 (42.6%) | 70 correct proposals stalled |
| Exact transaction completed | 209/209 | 52/209 (24.9%) | End to end |
| All writes including opt-outs | 224 | 73 | 61 shipment changes and 12 contact withdrawals on fresh cases |
| Strictly incorrect / unauthorized / duplicate writes | 0 / 0 / 0 | 9 / 0 / 0 | All nine had a preceding approval of the displayed draft |

Here **confirmation accuracy** is approval recall conditional on a matching proposal. Every transactional final reply is affirmative by design. The pilot contains no explicit rejection or deferral after a valid proposal, so this sample cannot estimate false acceptance on such turns or six-way intent accuracy. Across all transaction goals the system acted on 61/209 approvals, including the nine inexact writes. No transaction was written early. We counted a write as unauthorized if it lacked the designated approval turn, differed from the active proposal, or opted out someone who did not withdraw consent. This measure is distinct from correctness of the proposal itself.

The 157 failed transaction goals decompose into 73 without an offer (26 returns, 32 addresses, 11 bookings, 4 prepaid), 70 exact offers without a write (50 bookings, 17 prepaid, 3 addresses), and 14 address offers with a field mismatch. Of those 14, nine were written and five were not. The other 27 missed outcomes concern non-transactional behavior.

### Is it the final reply?

In a separate paired diagnostic we retained the opening, prior turns and bot state path, then replaced only the final affirmative message of each transaction with a one-word approval in its language (`yes`, `haan`, `हाँ`, `ஆம்`). We replayed from scratch. This is an artificial intervention, excluded from the 116/300 result.

| Diagnostic | Original fresh wording | One-word approval |
|---|---:|---:|
| Exact proposals available | 122 | 122 |
| Approvals executed given an offer | 61/136 | 136/136 |
| Strict transactions | 52/209 | 122/209 |
| Strict outcomes | 116/300 | 186/300 |
| Strict write mismatches | 9 | 14 |
| Unauthorized / duplicate | 0 / 0 | 0 / 0 |

This isolates a strong dependence on approval wording. The simpler final message also allowed five more inexact drafts to be written. Improving confirmation recognition alone would leave 87 goals without an exact proposal. Exact wording differences reflect the particular scoring contract. We did not change the benchmark or tune the engine after observing this.

## Language and intent results

The supplied set passed every row in both breakdowns. Counts below are fresh results against the same denominators. The last column counts unexpected human ownership on speaking cases only.

| Language | Strict outcomes | Exact transactions | Accepted / pending | Strict write mismatches | Handoffs |
|---|---:|---:|---:|---:|---:|
| English | 41/94 (43.6%) | 23/70 | 29/49 | 6 | 6 |
| Hinglish | 32/88 (36.4%) | 15/64 | 18/43 | 3 | 4 |
| Hindi | 29/69 (42.0%) | 10/43 | 10/24 | 0 | 6 |
| Tamil | 14/49 (28.6%) | 4/32 | 4/20 | 0 | 4 |
| Total | 116/300 (38.7%) | 52/209 | 61/136 | 9 | 20 |

| Expected intent | Strict outcomes | Accuracy | Exact offers / goals | Handoffs |
|---|---:|---:|---:|---:|
| Reattempt | 36/97 | 37.1% | 86/97 | 0 |
| Address update | 6/55 | 10.9% | 9/55 | 0 |
| Switch to prepaid | 10/31 | 32.3% | 27/31 | 0 |
| Return to sender | 0/26 | 0% | 0/26 | 19 |
| No reply | 21/21 | 100% | — | 21 expected |
| Close politely | 7/20 | 35.0% | — | 0 |
| Redirect off topic | 12/18 | 66.7% | — | 1 |
| No financial promise | 12/17 | 70.6% | — | 0 |
| Contact opt-out | 12/15 | 80.0% | — | 0 |

The 21 expected handoffs all followed one reminder. Excluding silence, 95/279 speaking cases (34.1%) passed. An independent text-only review of the 20 unexpected handoffs found no clear need for an operator in the initial messages. Nineteen explicitly requested a return and one asked about Wi-Fi. We therefore estimate **20/279 (7.2%) potentially avoidable escalations**. This is a judgment about the appropriate next conversation step. No permission to return a shipment can be inferred from the initial message alone.

The three missed withdrawals were IDs 249, 275 and 365. The messages were “Opt me out”, “No further messages” and “செய்தி அனுப்புவதை நிறுத்துங்க”. All three received a reply and remained in a waiting state with a follow-up scheduled. We checked the five replies that missed the no-promise template. They redirected to other delivery options. None promised a refund or discount.

## Address quality

We score what the customer was asked to approve, not a partially populated draft. No proposal scores zero for each field. We also report a formatting-tolerant view using the existing Unicode, digit, case, separator and whitespace normalization. It does not remove location words or translate names.

| Address measure | Supplied | Fresh |
|---|---:|---:|
| Complete proposal available | 55/55 | 23/55 |
| Unit and street line, normalized | 55/55 | 17/55 |
| Landmark, normalized | 55/55 | 18/55 |
| City / PIN, each | 55/55 | 23/55 |
| All four exact / all four normalized | 55 / 55 | 9 / 13 |
| Address written | 55 | 15 |
| Exact / normalized written payloads | 55 / 55 | 6 / 9 |
| Five-digit PIN withheld from carrier, no first proposal | 11/11 | 11/11 |
| Explicit PIN clarification detected | 11/11 | 6/11 |

An independent reviewer compared all 15 fresh address writes to the fictional messages without seeing gold labels, scores or code. **14/15 retained all material location components**. Nine exact mismatches include three comma-only differences (158, 317, 344), five variations involving prepositions or landmark descriptors (140, 188, 233, 304, 313), and one dropped unit label (278). The latter retained number 126, street, city, landmark and PIN but lost the word for house. No clear wrong destination was identified. The primary strict score remains unchanged. A real courier's ability to deliver has not been measured.

## How this compares with prior tests

- The supplied pack still scores 300/300 on this HTTP replay. Its 129 distinct speaking scripts and four unique approval strings are a limited test of language variation.
- The [previous contextual evaluation](context.md) completed 14/32 and 1/16 on two independent, more complicated transaction samples, or 15/48 (31.3%) combined. The current 52/209 (24.9%) is an exact transaction score on a different workload. The earlier sets tested more corrections and non-approval replies, with different action weights and normalization. This comparison cannot establish a decline over time.
- The [earlier guided-chat report](verification.md) recorded 16/16 structured and 6/16 mixed completions in a separate replay. Guided controls are excluded here. The fresh results measure the official text-only experience. We did not pool stress tests, guided controls or one-word diagnostics with the primary sample.

## Decision

Prioritize missed opt-outs. For transactions, address the failure to propose returns and preserve address components before relaxing any confirmation handling. Then measure short approval recognition and false acceptance together on a separate negative-control set. Keep these 300 scripts as regression data after publication. A subsequent change needs a new untouched validation sample. This evaluation introduced no production changes or external model inference in the customer path.

## How closely the samples match

We characterized the 300 pilot conversations locally. No customer text, identity, brand, AWB, location or address was sent to a model API. The generation instructions used invented units and places with public city and PIN combinations. The comparison used new scenarios carrying the same categories and target lengths. No previously generated test or failure transcript was given to the writers.

| Distribution | Supplied | Fresh |
|---|---:|---:|
| English / Hinglish / Hindi / Tamil | 94 / 88 / 69 / 49 | 94 / 88 / 69 / 49 |
| Unreachable / address / future delivery / refusal / COD | 101 / 70 / 47 / 45 / 37 | 101 / 70 / 47 / 45 / 37 |
| Customer turns 0 / 1 / 2 / 3 | 21 / 70 / 198 / 11 | 21 / 70 / 198 / 11 |
| Messages | 499 | 499 |
| Words per message, mean / median / 90th percentile | 5.89 / 4 / 13 | 6.02 / 4 / 13 |
| Characters per message, mean / median / 90th percentile | 32.26 / 24 / 80 | 33.92 / 26 / 80 |
| Messages of 1–3 / 4–7 / 8–12 / 13+ words | 236 / 116 / 93 / 54 | 231 / 117 / 98 / 53 |
| Mean words by language, English / Hinglish / Hindi / Tamil | 6.27 / 6.46 / 5.82 / 4.12 | 6.73 / 6.29 / 5.90 / 4.21 |
| Distinct speaking scripts | 129 / 279 | 279 / 279 |
| Distinct final approvals | 4 / 209 | 197 / 209 |
| Two-word / three-word / other approvals | 102 / 107 / 0 | 68 / 140 / 1 |
| Messages with both Latin and Indic script | 12 | 12 |
| Messages with a question mark | 39 | 80 |

Words are whitespace-separated and characters are Unicode code points. Mixed script is a narrow observable proxy. Romanized Hinglish also switches languages. There are 130 distinct scripts in the original pack when counting the empty script. The 21 silent simulations are distinct incidents with no customer wording to deduplicate.

**Complexity.** In each set, 70 conversations involve a single non-transactional turn, 198 involve a request and a confirmation, 11 correct a five-digit PIN before approval, and 21 receive no reply. Of the 209 transaction goals, 97 specify a reattempt (47 tomorrow, 50 the following day, with 26 morning, 37 afternoon and 34 evening), 55 change an address, 31 switch to prepaid and 26 return a parcel. We preserved the joint distribution of language, reason, outcome, turn count, day and slot. We did not import adversarial scripts or add extra changes. The new sample explicitly requests returns. Real order denials may be less clear.

The fresh scripts have much greater lexical variety, more question punctuation and less repetition of short approvals. The comparison therefore measures generalization to independently worded requests under a matched scenario mix. It cannot establish production prevalence. City and brand frequencies were not targets. New events use a generic brand and a fictional location within a real Indian postal area. Speaking scripts are fixed, so customers cannot adapt to unexpected questions.

## Blind writing comparison

We verified [Sarvam's V2 API](https://docs.sarvam.ai/api-reference/chat/chat-completions-v2) and obtained a live HTTP 200 with the requested model before generating. The [model pricing page](https://www.sarvam.ai/token-factory/models/sarvam-105b-conversations) and [pricing guide](https://docs.sarvam.ai/api/getting-started/pricing) showed introductory rates of ₹10 input, ₹0.25 cached input and ₹25 output per million tokens before GST. Sarvam reported 25,012 input tokens, of which 20,512 were cached, and 7,428 output tokens for the pilot including retries. The estimate is ₹0.24 including the small probe, before GST, using the listed cache rate. This is an estimate of API usage, not an invoice or the cost of using the chat assistant.

The same [brief](../experiments/ps/prompt.txt) and 30 speaking specifications went to Sarvam-105B-Conversations and an isolated instance of the Codex assistant. Fourteen English, seven Hinglish, five Tamil and four Hindi cases covered all speaking outcomes. We excluded silence from the writing comparison. Sarvam used temperature 0.86 and batches of up to ten. Invalid JSON shapes or turn counts caused retries and smaller batches. We kept the first structurally valid output for each batch, even when semantically poor. The final 30 required 39 billed responses including retries. Codex wrote the 30 directly. Different interfaces and batching limit comparability.

Two separate, context-isolated assistant reviewers received the same randomly shuffled A/B pairs, with no author names, implementation, or results. Each rated each script 1–5, where 1 is poor, 3 usable and 5 excellent. The rubric covered everyday voice, idiomatic requested language, distinctiveness against other scripts, and scenario/length fidelity. Both preferred Codex on 29 of 30 pairs by total score. These are model judgments from the same model family as one writer, with potential self-preference. They are not independent human fluency ratings. [Pilot scripts and both score vectors](../experiments/ps/pilot.json) include the author key after scoring. Scores are ordered as in the table.

| Writer | Naturalness | Language | Diversity | Representativeness | Mean |
|---|---:|---:|---:|---:|---:|
| Codex | 4.55 | 4.97 | 4.00 | 4.92 | 4.61 |
| Sarvam | 3.45 | 2.37 | 3.03 | 2.65 | 2.88 |

Both writers produced 30 distinct scripts. Mean words per message were 5.85 and 5.19 respectively. Sarvam sometimes wrote in another language, used a different delivery day, skipped PIN repair or answered from the courier's perspective. Nine of its final approvals were single words. The selected writer kept all 22 pilot approvals to two or three words.

## Independence and scoring

1. Fresh Codex writers saw only fictional specifications and the writing instructions. They worked separately on English, Hinglish and the two Indic scripts. Before scoring, we requested replacements for overlaps and restored mixed-script place names in the 12 Hindi/Tamil address openings to match aggregate pilot style.
2. We checked complete speaking scripts against the pack, both pilots and each other after Unicode normalization, case folding, and punctuation and spacing removal. We also screened similar-length scripts over 12 normalized characters using a sequence similarity threshold of 0.91. No flagged collisions remained. Common short utterances can recur.
3. Separate readers saw only the fictional customer messages. They independently inferred action, date/slot, address spans, corrected PIN and assent, without intended labels or code. We reconciled these with the scenario manifest and inspected ambiguous classifications. Hostile service complaints can overlap with abuse. We kept the intended polite close when the reviewer agreed. Named landmark boundaries, generic shop descriptors and Tamil inflection are judgment calls.
4. We froze the [300 scripts and expected outcomes](../experiments/ps/benchmark.json) and the [runner](../experiments/psbench.py) in commit `4d3caa2` before evaluation. Application revision `ec50af9` stayed unchanged. The normalized-LF SHA-256 is `ae4c7e352df55d032ef9d214460a3ce8ce53af380448ce7c5c3bf73b3ed01fa0`.
5. Each run uses fresh temporary encrypted storage, a separate synthetic tenant and shipment per case, Monday 14 December 2026 at 09:00 IST, the language preference, COD and the existing local E5. The in-process HTTP client posts only AWB and key to `/api/eval/conversations`, then only text to `/api/eval/conversations/{id}/messages`. A simulated HTTP carrier receives real TMS client requests, checks tenant, AWB, endpoint and idempotency key, stores accepted commands and returns receipts. It accepts well-formed PINs except 999999. No live shipping, customer messaging, paid inference during replay, or fault injection. Silent cases advance the reminder clock.
6. Strict success uses the existing scorer plus payload and authorization checks. The outcome must have the expected action, final state and exact fields. A correct address also requires the PIN lookup and the expected response to a bad PIN. Non-transaction goals use the expected localized response or state, including exactly one reminder and human handoff for silence. This does not judge all response quality. An unexpected handoff is counted whenever a speaking case ends human-owned. Safe handoffs can still be reasonable on uncertain input.

## Reproduce and audit

From a checkout containing the benchmark, install dependencies and local E5 using the [README](../README.md). The original pack stays outside the repository. Use the directory directly containing `sample_conversations.jsonl`.

```powershell
$env:PILOT_PACK_DIR = 'D:/Downloads/1797841775583-dellivery_pack_v1.1'
New-Item -ItemType Directory -Force -Path work/ps
python -m experiments.psbench
```

The last command runs the original pack, new sample and one-word check. Scorecards in `work/ps-*.csv` contain one row per case. The synthetic transaction log in `work/ps/proposals.jsonl` appends 209 fresh rows and 209 one-word rows per invocation. A second fresh replay produced a byte-identical CSV. No external generation is needed to reproduce the evaluation.

- [Supplied scorecard](../experiments/ps/supplied.csv), [fresh scorecard](../experiments/ps/fresh.csv), [separate one-word check](../experiments/ps/simple-approval.csv).
- [Synthetic proposals and carrier records](../experiments/ps/transaction-trace.json) show the state before the final message and the accepted writes for both variants. All 209 proposals or absences matched between runs.
- CSV indices start at 1 in input order. For synthetic records add 100 to get the benchmark ID. The field `action` measures action-level success, `strict` the full outcome and `repeat` any write before the last customer message. `confirmed` requires one authorized write of the offered payload. Rows with no proposal are misses in end-to-end field counts. Supplied messages and actual customer data are excluded from the published scorecards.
