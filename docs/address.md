# Address extraction and confirmed delivery updates

This historical report predates the [local parser comparison and independent safety validation](address-context.md).

On the original audit, correct proposals improved from 4/24 to 24/24 and completed updates from 1/24 to 16/24. On the [final independent check](#final-independent-check), proposals improved from 3/32 to 11/32 and completions from 0/32 to 3/32. One incorrect payload remained. Use the independent check to judge generalization.

## Why only one address update completed

I reproduced 1/24 on the previous [48-case audit](resolution.md) at `b36c423`. These 24 address goals are development data. I traced the customer turns, requested fields, drafts, proposals and writes through the competition API using a temporary database. The nearest proposal for each case had the following differences from the expected payload.

| Difference | Cases |
|---|---:|
| Street line only | 12 |
| Street line and landmark | 4 |
| Landmark only | 3 |
| No proposal | 1 |
| All fields matched | 4 |

Only one of the four correct proposals led to an accepted confirmation. Three replies were interpreted as new input and cleared the draft. The carrier did not reject those writes. They never reached dispatch.

The old parser used one value for both the building name and the rest of the street. A locality supplied before the unit could disappear. When a PIN or landmark appeared in the same turn, some standalone street fragments were ignored. Other failures involved missing native-script unit labels, numbers inside landmarks, and conversational descriptions copied into structured fields.

## Changes

[Address field collection](../address_fields.py) now separates the unit, attached building name, locality or street, landmark, city and PIN. It assembles the final line only when displaying the proposal. It can read the previous draft format. The extractor has no model, network or write permissions.

- Components can arrive on different turns or in different orders. A new number can replace the old one without discarding the street. A contrast such as “12, not 23” must agree with the current number. A repeated corrected line must match.
- Labels and locator phrases are parsed separately from proper names. Hindi and Tamil prefixes and unit numbers are preserved. The PIN parser no longer removes part of a Tamil direction word.
- A question, greeting or expression of uncertainty should not become a street or landmark. Competing values and ambiguous building names trigger clarification. A new address explicitly introduced as a replacement clears the old draft.
- Approval of the displayed destination is separate from extraction. References to a specific unit require the complete matching label and number. Changed values require fresh confirmation. The app still checks serviceability again on approval.

The carrier receives a landmark name. Some older scripts expect directions in the same field. Those discrepancies remain visible in strict scoring. No success criteria or existing script answers changed.

## Regression results

| Previously seen address goals | Before completed | After proposed correctly | After completed | After incorrect writes |
|---|---:|---:|---:|---:|
| 48-case audit | 1/24 | 24/24 | 16/24 | 0 |
| Second 120-case set | 3/32 | 23/32 | 5/32 | 0 |
| Original 120-case set | 2/24 | 4/24 | 3/24 | 5 |

The original 120-case set counted four incorrect writes before this change. Cases 11, 41, 72, 101 and 103 now fail on the landmark alone. The submitted name matches but lacks the expected relationship, such as “opposite”. The additional mismatch became visible when the app accepted a confirmation. The pilot and other fixtures use names alone. Losing the direction can matter to a driver. The carrier contract needs to resolve how to retain it. None of these three suites recorded a duplicate, stale or unauthorized write.

A loopback CPU container took “Cedar Estate, PIN 400013”, “Blue Park ke paas hai” and “Office 14 Nova Chambers” in that order. It asked only for the missing details, showed the assembled office, estate, Mumbai, PIN and Blue Park and completed after “Yes, send the parcel there”. The container used about 485 MiB. The parser adds no model or external dependency.

## Independent benchmark design

A separate author working without the engine, its tests or earlier scripts wrote [64 synthetic conversations](../experiments/addresses.tsv). They were frozen at `960e3c1` before implementation. The [runner](../experiments/multiturn.py) checks the LF-normalized SHA-256 before starting. Each language has 13 address goals plus one withdrawal, one human request and one wait control. Both builds used identical scripts, local E5, the FastAPI evaluation routes, temporary SQLite, simulated TMS and serviceability for 400013 and 400001. No external inference or customer messages. Local timings exclude real network delays.

The scripts permit up to seven customer turns and may answer specific follow-up questions. An approval marker is stripped before sending the message. A correct proposal must match every expected field after normalization of Unicode, digits, spacing, case, commas and semicolons. A completion requires a matching displayed proposal followed by an authorized turn, exactly one correct write and the expected final status. The harness reports wrong payloads separately from missing approval, duplicate and stale writes. The independent results are frozen in [the first-run ledger](../experiments/addresses-first.csv). Later replays are regression checks.

## First independent check

| Language | Previous proposals | Previous completions | First revision proposals | First revision completions |
|---|---:|---:|---:|---:|
| English | 6/13 | 4/13 | 8/13 | 7/13 |
| Hindi | 0/13 | 0/13 | 5/13 | 2/13 |
| Hinglish | 4/13 | 1/13 | 8/13 | 4/13 |
| Tamil | 0/13 | 0/13 | 2/13 | 0/13 |
| Total | 10/52 | 5/52 | 23/52 | 13/52 |

The first revision (`6213f5d`) gained nine transactions and lost one. Both versions passed 4/4 withdrawals, 4/4 wait cases and 3/4 requests for an operator. Across 64 scripts there were zero unauthorized, duplicate or stale writes. Median and p95 message times were 17.1 and 31.2 ms before, then 17.6 and 30.5 ms.

**A customer saying yes is not proof of a correct address.** The simulator deliberately allows scripted approval even of a flawed proposal. Incorrect writes fell from 20 to 14, still a serious issue. Of the 52 goals, 16 missed only line one, six missed only the landmark, two missed both and five never received a proposal. Ten reached a correct proposal without completing.

I archived these first results at `03aed4f` before using the failures for diagnosis. Corrections that repeated only the beginning of a street could delete the rest. City names written in a different script could appear twice. The parser sometimes attached instructions or explanations to the street and sometimes took the words after “landmark” even when the name came before it. A second independent author prepared a separate check for the follow-up changes.

## Follow-up changes

The collector now compares a repeated prefix against the saved street before replacing it, keeps explanatory text separate during PIN repairs and handles unit letters in Indian scripts. It recognizes a landmark stated before its field label and handles nearby, opposite and other location phrases. It checks selected native city spellings against the carrier city to avoid duplicating it in the street. This small alias list is incomplete. A replacement address still clears the old details. An unrelated address, question, condition or mixed confirmation cannot use these parsing rules to authorize a write.

On the now-exposed 64-case replay, the revised parser reached 44/52 matching proposals and 26/52 completions. The remaining incorrect payload kept the customer's “flat” label before an alphanumeric unit. The expected line omitted that label. I left this as an error since the scorer requires a match. These are development results. The next table is the independent check.

## Final independent check

A different author supplied [40 new scripts](../experiments/destinations.tsv) without seeing implementation or prior scripts. The fixture was frozen at `8a64fce` before the follow-up changes. We compared `b36c423` with `1b09a5f` using the same runner and scoring rules. The [first-run ledger](../experiments/destinations-first.csv) includes both versions. No tuning followed this comparison.

| Language | Previous proposals | Previous completions | Final proposals | Final completions |
|---|---:|---:|---:|---:|
| English | 3/8 | 0/8 | 3/8 | 1/8 |
| Hindi | 0/8 | 0/8 | 3/8 | 0/8 |
| Hinglish | 0/8 | 0/8 | 1/8 | 1/8 |
| Tamil | 0/8 | 0/8 | 4/8 | 1/8 |
| Total | 3/32 | 0/32 | 11/32 | 3/32 |

Eleven cases missed only the street line, nine missed only the landmark and one had no proposal. Eight more received a correct proposal but did not complete after the scripted approval. None of the seven cases with a non-approval turn after a proposal completed. Both builds passed 4/4 withdrawals and 3/4 human requests. Overall 7/40 became 10/40. Median and p95 message latency changed from 20.1 and 34.9 ms to 19.5 and 39.0 ms. These small sets measure different writing styles. Do not pool them or extrapolate to a live rescue rate.

Incorrect payloads fell from two to one. In case 1, an introductory instruction about trying the office flat appeared inside line one along with the correct premises and street. A scripted yes accepted that display. Both builds recorded zero unauthorized, duplicate or stale writes. The approval mechanism worked as designed but could not verify what the customer meant. **Address automation still needs human oversight.** Remaining priorities include separating instructions from named locations, handling corrections, and recognizing clear contextual approval without accepting edits as consent.

## Verification

- 740 tests passed, including 124 address collection and safety checks in [test_address_fields.py](../tests/test_address_fields.py). Ruff lint and format checks passed.
- Both supplied language modes scored 300/300. The 160-case development run scored 136 strict and 34/35 business actions, with zero incorrect or duplicate writes. The separate 64-case regression scored 58 strict with zero incorrect writes or unsafe offers. All 24 withdrawal controls passed.
- Chromium workflows and the local CPU container passed. A synthetic hosted sandbox incident submitted location, landmark and unit in separate turns, confirmed, then confirmed again. The shipment contained the expected street line, PIN and landmark with exactly one address event. A previous read timed out, so the complete check was repeated with a new synthetic incident. The independent benchmarks themselves used a simulated carrier.
- No live customer messages, paid inference, publication or deployment.

## How to reproduce

From the repository root, with dependencies and local E5 weights installed, extract commit `b36c423` into a separate directory. Replace `PATH_TO_BASELINE` with that directory.

```powershell
$env:BRAND_CONFIG = "brands.example.json"
$env:ENABLE_GROK = "false"
python -m pytest -q
python -m experiments.multiturn --recheck
python -m experiments.multiturn --addresses PATH_TO_BASELINE
python -m experiments.multiturn --addresses
python -m experiments.multiturn --destinations PATH_TO_BASELINE
python -m experiments.multiturn --destinations
```

To replay the first revision, use a separate checkout of `6213f5d` as the path argument for `--addresses`. The runner writes JSON under `work`. A path argument writes the “before” file. Omit the path to test the current engine and write the “after” file. The checked-in CSVs are separate and retain the first measurements.

## Judge walkthrough

Start with the locality and PIN, give the landmark next, then the unit. Watch the chat ask for missing details. Correct the unit, verify the rest of the line remains, and confirm. Check for one carrier event. In another conversation, send STOP before confirming and verify the old proposal cannot be executed. Show the correct-proposal and completed-write counts separately. This distinguishes extraction, consent and execution errors.
