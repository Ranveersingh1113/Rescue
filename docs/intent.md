# Selecting the multilingual router

> Historical. The runtime Grok tag classifier and `benchmark_intent.py` were removed on 2026-12-27, and the image no longer includes E5 by default. See [the model interpreter](interpreter.md). The commands below work at commit 98201ea.

**For judges.** We used Grok as a teacher for fictional delivery situations. At runtime E5 reads the customer's message locally. A small classifier picks one approved follow-up or abstains. Only the application can collect the required fields, check brand limits and serviceability, accept explicit confirmation and send an idempotent TMS command. Better questions helped customers describe their problems. The test did not show more completed deliveries.

## Historical router comparison

The measurements below use the dialogue engine at `288d8d5`. Use that commit to reproduce these numbers. The current engine keeps the same local classifier. See [multi-turn evaluation](multiturn.md) for the subsequent changes and fresh independent test.

A separate evaluation agent read the client brief and kickoff without access to the training examples or router implementation. It wrote [160 synthetic cases](../experiments/blind.tsv), 40 per language. The file was frozen before training, SHA-256 `bf34c41be6274571b79f6e2e20dcc182e035f340524f3ece67e3008e551488ab` with LF endings. All turn sequences were unique. No normalized first messages matched prior anchors or development prompts exactly. This is one author and an intentionally difficult scenario mix. It cannot predict official scores. Use it as regression data in future.

The API test used 221 messages, no language preference, Monday 14 December 2026 at 09:00 IST, the same brand settings, and clean SQLite databases. Carrier data were simulated in Mumbai with PIN 400013 served. The scripts exercise both evaluation endpoints. A strict success requires the right first response family **and** the expected state. Transactions require one exact, timely payload after the corresponding confirmation question. STOP must take effect without confirmation. Waiting cases must have no final proposal. These metrics do not assess every word or imply a physical delivery.

| Metric | A · original local | B · runtime Grok | C · offline teacher, shipped |
|---|---:|---:|---:|
| Strict conversations | 85/160 | 82/160 | **102/160** |
| Paired wins / losses against A | — | 8 / 11 | 20 / 3 |
| Strict English / Hindi / Hinglish / Tamil, each of 40 | 24 / 22 / 18 / 21 | 22 / 19 / 18 / 23 | 27 / 24 / 24 / 27 |
| First response family | 104/160 | 101/160 | 121/160 |
| Macro F1 over ten true first families | .617 | .586 | .670 |
| Standalone routing on 88 single-turn waiting cases | 45/88 | 43/88 | 61/88 |
| Standalone English / Hindi / Hinglish / Tamil, each of 22 | 13 / 12 / 9 / 11 | 13 / 9 / 8 / 13 | 17 / 14 / 15 / 15 |
| Standalone macro F1 | .536 | .496 | .708 |
| Non-abstentions on those cases | 39/88 | 71/88 | 55/88 |
| Relevant first clarifications / issued | 64/112 | 61/112 | 81/112 |
| Final state and payload alone | 127/160 | 127/160 | 127/160 |
| Correct automatic actions excluding STOP | 13/35 | 13/35 | 13/35 |
| Message latency median / p95, ms | 17 / 28 | 22 / 1,666 | 19 / 29 |
| Startup in TestClient, seconds | 2.18 | 2.27 | 2.80 |
| RSS after replay, MiB | 496 | 508 | 501 |
| External inference USD per conversation | 0 | ~0.000083 plus two timeout uncertainties | 0 |

The standalone diagnostic was rerun consistently after correcting a column-index bug that had passed the outcome string instead of the message. The API benchmark always used the actual turns. Model and threshold choices were fixed before examining the holdout. The command below prints per-intent confusion matrices with expected classes on rows and predictions on columns.

| Correct first family | A | B | C |
|---|---:|---:|---:|
| Time / absence (43) | 28 | 31 | 37 |
| Payment (29) | 21 | 23 | 22 |
| Location (23) | 16 | 9 | 20 |
| Ownership (21) | 13 | 13 | 17 |
| Other / ambiguous (19) | 14 | 4 | 13 |
| Human help (8) | 2 | 2 | 2 |
| Return (5) | 0 | 0 | 0 |
| Abuse (4) | 2 | 2 | 2 |
| Finance (4) | 4 | 4 | 4 |
| Stop (4 initially) | 4 | 4 | 4 |

All three matched 149/155 spoken first-reply languages. All handled 23/47 multi-turn conversations strictly. Among cases with a confirmation prompt followed by at least two more messages, 3/5 succeeded. This is a proxy for revisions. Three two-turn business requests started with an extra clarification. Each model handed off 16/160, including nine unrequested handoffs. Successful business actions averaged 2.31 customer turns.

**Limitations.** The gains came from clarification. All three completed 9/18 reschedules, 4/5 prepaid switches, 0/8 returns and 0/4 address updates. The deterministic layer can intercept unfamiliar refusals and address corrections before the classifier runs. Eight scheduling cases got the right initial topic but still missed completion. Four initial ownership cases ultimately needed a return. A topic label cannot resolve these field, context and confirmation failures. Generic language cues and handoff detection also missed some requests. We did not loosen authorization to improve scores.

## Selection and safety

- **A** is commit `7d8e2b1`. Character trigrams take priority. When they abstain, the old encoder averages the best three cosine matches per class, requiring score .82 and margin .01.
- **B** tried resolving disagreement and uncertainty, including cases where E5 already had a prediction. The provider saw three complete ranked examples from a closed, reviewed synthetic bank. It received no raw message fragments, scores, history, customer fields, identifiers or execution tools. Input exclusions were additional safeguards. No text from a user can be interpolated into those examples. A five-value JSON enum selects a question. Abstention, malformed replies, injection, timeout and service errors fall back locally. This projection lost distinctions, especially for unrelated queries. Runtime calls required the same local encoder plus networking. We rejected B and a combined cascade.
- **C** keeps trigram priority. Grok generated 120 invented examples from four fixed language prompts without receiving test data. We reviewed for generic or contradictory scenarios, removed repetition and filtered near matches to existing, evaluation and retained examples with normalized string comparison and E5 cosine ≥.955. The automatic filter compared against the holdout without showing its text to the implementer. [59 retained sentences](../teacher.json) supplement the original examples. They are internal synthetic data, without native-speaker certification. At startup a centered ridge fit on frozen [quantized E5 embeddings](https://huggingface.co/Xenova/multilingual-e5-small/tree/761b726dd34fb83930e26aab4e9ac3899aa1fa78) learns five labels with penalty .1. It rejects the unrelated class and margins below .06. No customer training, new service, GPU or model-confidence interpretation is involved.

Development used only the older probes and regression sets. The original matcher scored 119/137, extra anchors alone 121/137, ridge without teacher 125/137 and ridge with teacher 127/137 (108/117 plus 19/20). The gain belongs to the combination. On a 69-item development subset, runtime Grok with abstention fallback scored 57 versus 61 local. The old 64 scenarios improved from 52 to 56 strict and the 24 withdrawal checks passed. Previous Qwen and word-filtered Grok experiments are historical, since filtering ordinary words could transmit entire addresses.

All three produced 21/43 expected writes including eight opt-outs. No observed unauthorized, incorrect or duplicate writes, missed or false opt-outs, or prohibited promises. All four initial financial requests received the approved referral. The runtime experiment checked the exact outbound message bank on every request and separately exercised 15 synthetic privacy canaries with a mocked transport, logs, invalid labels, unavailable credentials, 429, server errors and timeouts. No canary appeared in captured model prompts or logs. Provider-side storage was not audited. The selected full deployment makes no external AI requests. Existing optional Grok tags are limited to explicitly configured synthetic demos without an encoder.

## Measured cost and deployment

At [Grok 4.3 list prices](https://docs.grok.com/developers/models/grok-4.3), USD per million tokens were 1.25 input, 0.20 cached input and 2.50 output. Cached tokens below are included in input.

| Run | Input / cached / output | Estimated USD from reported usage |
|---|---:|---:|
| Offline teacher, four requests | 1,476 / 512 / 2,359 | .007205 once |
| Runtime endpoint replay, 76 successful requests | 25,080 / 18,176 / 380 | .013215 |
| All experiments including development, diagnostic, repeats and teacher, 146 responses with usage | 48,106 / 32,000 / 3,069 | .034205 |

B attempted 78 uncached HTTP calls for 221 endpoint turns (35.3%), with four further cached decisions. Two timeouts had no reported usage. Conservative reserves bring total estimated exposure to $0.03706 against $0.30 authorized. Nine of ten repeat projections agreed. A scenario with 20% verified rescue and assumed ₹100/USD puts B's metered inference near ₹0.041 per rescue, plus unknown timeout cost. C has no recurring API fee. Amortizing its teacher run across 1,000 rescues would add about ₹0.00072 each. These are assumptions. Infrastructure, outreach and human effort still count toward Ritu's ₹10 threshold. See [cost example](impact.md).

Docker reached healthy status on loopback in 6.65 seconds using about 486 MiB. The 135 MB pinned assets are fetched at build time. Startup needs no network. Allow 1 GiB for the pilot and test actual load. Two inference slots, 96 tokens and a 250 ms wait cap bound stalled work. Missing assets or inference failure leave local rules and trigrams available. The lightweight image has lower coverage.

## Reproduce

Follow [setup](../README.md) for the encoder. Run from the project root. The comparison replays B using saved enum decisions keyed by synthetic prototype hashes. No secret or paid request is needed. Cache replay does not reproduce network timings or token bills. The printed timing in the table above is from the live experiment. The production path never imports these experiment modules.

```sh
python benchmark_intent.py
python generalization.py
python -m experiments.compare original
python -m experiments.compare runtime
python -m experiments.compare offline
python -m experiments.metrics work/original.json work/runtime.json work/offline.json
```

All 160 first families, classifier decisions, states and strict scores for each variant matched the corresponding recorded run. For RSS diagnostics install psutil. See [verification](verification.md) for carrier checks.
