# Sarvam offline teacher trial

**Decision.** Keep the current application unchanged. Both teachers helped the local checker recognize more landmarks. Neither produced an additional correct, authorized address update on the independent test. A developer can replay the experiment locally without a key or an API call.

## What ran

The live Sarvam catalog returned two Indian-language chat models, [105B and 105B Conversations](https://docs.sarvam.ai/api/token-factory/chat-completions). We used both at the [v2 chat endpoint](https://docs.sarvam.ai/api/token-factory/models/sarvam-105b), with JSON schema output and thinking disabled for the standard model. Each model generated 12 fictional place names and 12 snippets containing directions or other instructions per language. The only inputs were a fixed generation prompt, a language choice and schema. No customer text, shipment data, conversation scripts, model predictions or expected answers went to Sarvam.

Both first Hinglish responses used Devanagari. We excluded those batches and requested Romanized Hinglish with an ASCII schema. The retained [training bank](../experiments/sarvam_bank.json) has 96 distinct fragments per teacher. The examples are generated, not verified place names. Some strings could coincide with real names. The synthetic labels can also be noisy. No customer data was used for training.

The [local experiment](../experiments/sarvam_student.py) fits a separate centered ridge classifier on the existing frozen E5 vectors for each teacher, using a penalty of 0.1. When a provisional landmark looks like a direction or instruction, the classifier clears it and the agent asks again. It has no write, approval or value-generation capability. It sees only the provisional landmark locally. The production server does not import the experiment or call Sarvam.

## Costs and reproducibility

Sarvam reported 998 input tokens per model, including 160 cached. Output totals were 1,492 for standard and 1,647 for Conversations. The [listed prices](https://docs.sarvam.ai/api/getting-started/pricing) at the time of the trial were ₹10 per million uncached input tokens, ₹0.25 cached and ₹25 output. Estimated cost including the two rejected batches was ₹0.04572 plus ₹0.049595, or **₹0.095315 before GST**. This is an estimate based on reported token counts. It does not establish an actual charge against a credit balance. No subscription or top-up was purchased. Across five calls each, elapsed request time averaged 2.35 seconds for standard and 1.64 seconds for Conversations. They did not run on the customer path.

The local standard-trained check scored 94/96 on the other teacher's generated examples. The converse scored 88/96. Each was tested against a different synthetic distribution, so those results are only a diagnostic. We selected the standard teacher as a provisional preference for the offline check, then tested both against the same customer scripts.

## Paired endpoint results

We froze [48 independently authored scripts](../experiments/teacher_validation.tsv) in commit `3687968` before implementing the experiment. The author was instructed to avoid code and previous examples. Commit `f12d0e3` locked both local checks before opening the new set. The first attempt stopped at an invalid carrier reason. Eight control rows repeated their expected outcome as the starting reason. Commit `a4b6bc4` sets the common address incident in the runner for that fixture, after checking the original file hash. The messages, outcomes, approvals, scoring and model code were unchanged. We restarted all three runs from clean temporary databases.

The [comparison ledger](../experiments/sarvam-results.csv) contains the metrics for each language, fixture, system and approval mode. Testing used both real competition routes with a simulated carrier, a seven-message budget, the original normalization rules and the [same scoring method](address-context.md). This measures the impact of offline training on the agent. It cannot establish how the hosted models would perform if given customer records.

| Independent check | Existing app | 105B teacher | Conversations teacher |
|---|---:|---:|---:|
| Correct street lines / 40 | 12 | 12 | 12 |
| Correct landmark names / 40 | 22 | 26 | 26 |
| Correct city and PIN fields, each / 40 | 29 | 29 | 29 |
| Correct complete proposals / 40 | 9 | 10 | 10 |
| Correct authorized updates / 40 | 5 | 5 | 5 |
| Incorrect writes | 4 | 4 | 4 |
| Repeated questions / answered clarifications | 26/99 | 31/104 | 29/103 |
| Plain yes correct / wrong writes | 9 / 20 | 10 / 19 | 10 / 19 |
| Median / p95 message latency in ms | 25 / 42 | 27 / 46 | 27 / 49 |
| Approximate RSS in MiB | 499 | 503 | 498 |

All systems completed two of ten English and Hindi goals each, zero of ten Hinglish goals and one of ten Tamil goals. The one additional correct proposal was in Tamil. The four wrong writes concerned line one. One included a stray preposition, one added a visual description, one dropped the street and locality, and another omitted the building and included a shutter description. Strict scoring retained all four errors. A landmark-only check cannot fix them.

No system produced an unauthorized, stale or duplicate write. In all three runs, four of four waiting cases and three of four opt-out cases passed. A Tamil withdrawal was missed by all systems. Treat this as a safety failure. Keep human oversight. Real customer messages were never sent. Local timings include shared machine load.

Across four previously exposed development sets with 188 address goals, the two teachers tied. Both improved matching proposals from 139 to 143, correct writes from 75 to 77, and incorrect writes from 14 to 12. The two additional completions came from one earlier 40-goal set. In plain-yes stress, correct writes rose from 138 to 142 and wrong writes fell from 25 to 21. These development results are separate from the fresh test.

## Replay

Follow the [README](../README.md) setup with local E5 and psutil. The generator and the runner are separate. The following commands use the retained training bank and require no Sarvam key.

```powershell
$env:ENABLE_GROK = "false"
$env:ENABLE_OUTREACH = "false"
$env:BRAND_CONFIG = "brands.example.json"
python -m experiments.multiturn --audit --teacher-validation
python -m experiments.multiturn --audit --teacher-validation --sarvam-standard
python -m experiments.multiturn --audit --teacher-validation --sarvam-conversation
python -m pytest -q tests/test_sarvam.py
```

For development replays, replace `--teacher-validation` with `--verification`, `--unseen`, `--addresses` or `--destinations`. The runner writes JSON under `work`. Only [the manual generator](../experiments/sarvam_generator.py) reads `SARVAM_API_KEY` from the ignored local `.env` file. It requires an explicit `--generate` switch and a closed language and model choice. Generation consumes credits and never overwrites the retained evaluation bank.
