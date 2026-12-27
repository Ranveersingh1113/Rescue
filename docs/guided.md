# Guided delivery chat

**Decision.** Use the optional controls in the pilot. Keep human review available. Typed completion on the untouched release sample was unchanged. In particular, extractions that look correct still often fail at natural approval. Strong performance with a filled form does not establish reliable free-text automation.

## Results

The independently authored [release text scripts](../experiments/guided_release.tsv) and [mixed scripts](../experiments/guided_release.json) were kept separate from the earlier diagnostic sets. Code was locked at ae9ee8f before running them against the old and new versions. The pre-change baseline is f1981b3. Structured cases came from the earlier independent [web set](../experiments/guided_actions.json). These are different fictional workloads, with no claims about hidden judges or real customer adoption.

| Mode | Correct updates | Wrong writes | Accepted on correct offers | Street / landmark / city / PIN | Mean turns on success | Human handoffs |
|---|---:|---:|---:|---|---:|---:|
| Release text, before | 10/24 | 0 | 10/19 | 11 / 12 / 12 / 12 of 12 | 3.00 | 4/24 |
| Release text, after | 10/24 | 0 | 10/19 | 11 / 12 / 12 / 12 of 12 | 3.00 | 4/24 |
| Structured web | 16/16 | 0 | 16/16 | 4 / 4 / 4 / 4 of 4 | 2.38 | 0/16 |
| Release mixed web | 5/16 | 0 | 5/15 | 7 / 7 / 7 / 7 of 8 | 3.00 | 0/16 |

| Language | Release text, before and after | Structured | Release mixed |
|---|---:|---:|---:|
| English | 4/6 | 4/4 | 2/4 |
| Hindi | 2/6 | 4/4 | 2/4 |
| Hinglish | 2/6 | 4/4 | 0/4 |
| Tamil | 2/6 | 4/4 | 1/4 |

- Release text completed six address updates, two reattempts and two prepaid switches. All four return cases reached a human. Release mixed completed three address changes and two reattempts. No mixed prepaid conversions completed on this set. Natural restatements, particularly pronouns, local payment language and return instructions, remain difficult.
- In a separate stress replay only the scripted address approval became plain “yes”. Both releases completed 15/24 with **one wrong write**, a street mismatch in Hinglish. More permissive confirmations alone would carry a real risk.
- No unauthorized or duplicate writes were observed in the [736-row ledger](../experiments/guided-results.csv), which includes repeats, controls, earlier iterations and stress runs. The text runner also checked stale writes. Four handoffs out of 24 represent 16.7% of text goals. No unnecessary questions were detected by the narrow check for re-requesting a field already held correctly. This does not measure all avoidable friction.
- An approval counts only on a matching review. An authorized write can still have inaccurate fields. Text checks use the actual competition endpoints and compare whole action payloads, with the existing case, Unicode digit, whitespace and comma normalization. The web runner checks the signed customer API and the exact reviewed payload, action and specified fields. Scripted form values represent customer input. The tests do not measure customers' ability to fill a form.
- Each case uses a new tenant and shipment, a shared clock, at most seven text turns and optional answers only when requested. Web turns count submitted taps, forms and text, excluding local panel open/close actions. The structured sample includes four goals each for addressing, scheduling, prepaid and RTO. Click-through tests in Chromium are separate from the API replay.

## Earlier checks and regressions

The first development cycle exposed regressions in field merging. Its results motivated corrections, so the later replays below are **development results**. Cells show correct transactions followed by wrong writes. Original reference labels were retained, including stricter landmark relationship expectations than the carrier name-only convention in some of the first 32 cases.

| Set | Original | First guided run on that set | Current replay |
|---|---:|---:|---:|
| [Text A](../experiments/guided_blind.tsv), 32 addresses | 9 / 5 | 9 / 6 | 15 / 4 |
| Mixed A, 16 goals | unavailable | 8 / 2 | 14 / 0 |
| [Text B](../experiments/guided_final.tsv), 24 addresses | 0 / 1 | 3 / 1 | 4 / 0 |
| [Mixed B](../experiments/guided_final_mixed.json), 16 goals | unavailable | 5 / 2 | 9 / 0 |
| [Previous direct comparison](../experiments/direct_blind.tsv), 40 addresses | 1 / 1 | 4 / 0 | 4 / 0 |

The ledger labels A as natural and mixed, B as final and final_mixed, and the untouched samples as release and release_mixed. The first run of A used b8326c9, B used 0f94ecb. In the previous 40-case stress run the original had eight correct and eleven wrong versus twelve correct and eight wrong now. A stress run on text A had 20 correct and nine wrong. Text B had 14 correct and six wrong. Small samples and repeated scripts do not justify statistical or production claims.

Additional existing address audits used `python -m experiments.multiturn --audit` with the indicated flag.

| Existing fixture | Natural correct / wrong | Plain yes correct / wrong |
|---|---:|---:|
| --addresses (52) | 35 / 1 | 49 / 1 |
| --verification (40) | 14 / 4 | 27 / 8 |
| --teacher-validation (40) | 5 / 5 | 10 / 20 |

The teacher validation sample previously had four wrong natural writes. It now has five. This is a release risk. All four genuine withdrawals passed on that sample, including coordinated Tamil contact refusal. The older verification set labels four order cancellation requests as communication withdrawals. All four still fail those labels. Cancellation must remain distinct from STOP.

The 64-case generalization run declined from 58 to 53 strict successes and 18 to 13 automated transactions. Neither version made an incorrect write there. The missing completions involve short acknowledgements such as “ji” and “ठीक है”. The new system asks again in ambiguous cases. The separate withdrawal audit passed all 12 suppressions and 12 keep-contact cases. The 160-case offline comparison scored 135 strict with zero wrong or duplicate writes.

## How chat works

- Customers can type at every active step. Only the signed chat link returns optional interaction metadata. Each message has at most three ordinary replies. More dates opens a list. Forms are embedded in chat. This uses the existing web channel, without a new provider or native WhatsApp Flow.
- The web server checks the case, revision and signed state, then recomputes eligible choices at submission. It accepts a button ID or five bounded address strings. It rejects client-selected carrier actions and extra payload fields. The two official evaluation routes continue to accept the original text-only contract.
- Both inputs use one address draft. The form assigns fields directly. Typed replies update the draft relative to the last question. Review retains original unit and place text and shows the landmark relationship. The existing carrier contract stores the landmark name alone. The PIN is normalized to ASCII and checked before the offer and again on approval. An unserved PIN is removed independently.
- The assistant proposes before writing, including for a return. Cancel discards the interaction. STOP suppresses outreach for that contact in the tenant. Takeover clears the draft. The server retires an earlier proposal in storage before processing an edit, including across crashes. A completed form is not an approval.
- A review expires after one hour in this pilot. An expired offer cannot execute. This is a local product choice aligned with the reminder and handoff window. Day and slot availability use the current IST clock, including the carrier horizon, Sunday exclusion and configured cutoffs. Availability and brand rules are checked again before a write. The existing outbox, idempotency token and carrier reconciliation remain in place.
- Confirmation uses the full reply and the current action. Questions, conflicting instructions and conditions cannot authorize the old offer. An acknowledgement can repeat the review. Existing Tamil policy accepts “சரி” for a binary slot, payment or return review and requires clearer approval on an address. Unsaved browser form edits stay in memory only. A reload or newer conversation revision discards them.

## Visual evidence

| Surface | Desktop | Mobile |
|---|---|---|
| Inline form | [Desktop form](screens/form-desktop.png) | [Mobile form](screens/form-mobile.png) |
| Address review | [Desktop review](screens/review-desktop.png) | [Mobile review](screens/review-mobile.png) |
| Date list | [Desktop dates](screens/dates-desktop.png) | [Mobile dates](screens/dates-mobile.png) |
| Operator console | [Desktop desk](screens/ops-desktop.png) | [Mobile desk](screens/ops-mobile.png) |

## Reproduce

Use the [README setup](../README.md) with local E5 and Chromium. Follow the [demo](walkthrough.md). The runner uses an isolated database, frozen Monday 09:00 IST, simulated PIN availability and a recording carrier. The benchmark has no external inference. To run the historical baseline from a Git checkout, extract commit f1981b3 under the ignored directory work/.guided-base first.

```powershell
$env:ENABLE_GROK = "false"
$env:ENABLE_OUTREACH = "false"
git archive --format=zip --output=work/guided-base.zip f1981b3
Expand-Archive -LiteralPath work/guided-base.zip -DestinationPath work/.guided-base
python -m experiments.guided_check --before
python -m experiments.guided_check
python -m pytest -q tests/test_guided.py tests/test_guided_fields.py
python browser_check.py
python guided_browser.py --screens
```

The current run also works from the submission ZIP without the Git history or the two archive commands. Reports are written under work/guided-before.json and work/guided-after.json. Only the optional hosted sandbox check uses a real network carrier. No paid model calls, real customer contacts, public deployment or repository publication are part of the workflow.
