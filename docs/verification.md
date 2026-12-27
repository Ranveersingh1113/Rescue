# Local verification ledger

The repository is a local pilot. This report distinguishes completed checks from submission gates that still need independent evidence.

| Scope | Evidence | Result |
|---|---|---|
| Offline suite | python -m pytest -q | 1,050 passed on 2026-12-27. These are regression tests, not an independent blind benchmark. |
| Data ingest | python pack_check.py | Two ingestion passes over 2,000 records. Exactly 2,000 incidents with one opening each. First pass took about 19 seconds locally, excluding network. |
| Supplied conversations | [With preference](replay.json) and [without preference](replay-unknown.json) | 300/300 strict in each run. 130 unique turn sequences. Fixed Monday in IST, local carrier and PIN stub. No claim about hidden-set performance. |
| Live sandbox | python live_check.py | Both hooks exercised through in-process HTTP. Reattempt, prepaid, RTO, address and STOP each produced exactly one expected timeline event after an additional yes. |
| Lost response | test_tms.py, test_lost_write.py, test_recovery.py | Simulated failures, concurrent confirmations and stale tab checks. Each of five crash cases performed one POST followed by a GET. Process loss simulated by exception and reopening the database. |
| Browser | python browser_check.py | Chromium passed desktop and mobile pages, takeover, localized quick replies, custom replies, stale drafts, policy rejection, corrected addresses, resume, confirmed reattempt, STOP and channel links. |
| Metrics | test_metrics.py | Counts, cohort separation, median, cost and zero denominator verified on synthetic fixture. |
| Review | Static inspection and regression tests | Added recovery precheck, correction pause, customer revisions, signed links, authenticated address access, phone masking and outage-safe STOP. |
| External AI | test_interpret.py | Messages the rules settle are never sent. PINs, phone and house numbers are swapped before any request. See [results](interpreter.md). |
| Rate limit | Simulated burst | 20 quick conversations on one key all completed within the 30-per-minute limit. With the previous 12-second wait five starts failed. |
| WhatsApp | test_outreach.py | Simulated provider receipts at 30:00 and 30:01 verify the deadline boundary. Four language configurations tested. Live delivery and live SLA remain unverified. See [pilot setup](outreach.md). |
| Discovery | Chromium print to A4, 18 mm margins, Arial 11 pt with 1.4 line spacing | Two pages. |
| Routing | test_submission.py and [routing notes](intent.md) | 19/20 on the previous development fixture with E5, 14/20 in lightweight mode. No writes after bare confirmation. |
| Brand limits | test_submission.py | Formal profile and restricted profile checked through creation, clarification, operator takeover and confirmation. |

## Contextual review

See the [contextual benchmark](context.md) and [decision ledger](../experiments/context-results.csv) for the locked text comparison, independent validation and follow-up checks. The guided results below describe the earlier release.

The current build passed both Chromium scripts, both 300-case pilot replays and two 2,000-record ingestion passes. Local E5 loaded in Docker without runtime networking. Existing diagnostic sets still have misses. Generalization scored 53/64 and the offline intent comparison 135/160, both with zero wrong writes. All 12 withdrawal and 12 keep-contact controls passed.

| Earlier regression sample rerun | Exact natural completions | Wrong writes | Plain yes stress correct / wrong |
|---|---:|---:|---:|
| Guided structured | 16/16 | 0 | — |
| Guided release mixed | 6/16 | 0 | — |
| Guided release text | 15/24 | 0 | 17 / 1 |
| Address audit | 35/52 | 1 | 49 / 1 |
| Verification audit | 18/40 | 3 | 28 / 7 |
| Teacher validation | 6/40 | 5 | 11 / 19 |

Stress replaces the final reply with an unconditional yes. It reveals incorrect proposals a customer might approve. All three address audit runs had zero unauthorized and duplicate writes. The live sandbox entry above is historical. This review used local simulation.

## Guided chat verification

The [guided results and screenshots](guided.md) include independent text-only, structured and mixed trials, a plain-yes stress test and separate historical comparisons. On that release’s independent set, text-only completed 10/24 before and after. Mixed interactions completed 5/16. Structured input completed 16/16 on its own sample. No wrong writes occurred on the final natural or mixed samples, but one wrong write occurred under plain-yes stress. Larger historical samples still expose incorrect addresses. Keep human oversight.

The current suite includes form validation, draft retention, serviceability, four languages, interrupted edits, lost receipts, brand changes, concurrent taps and stale tabs. The web tests passed with Chromium at desktop and mobile widths. The final offline Docker smoke check loaded E5, the database, address guide and JavaScript. The synthetic hosted carrier confirmed one event for each of five outcomes after a repeated approval. No real customer outreach took place.

## Earlier conversation intelligence experiments

The [direct street experiment](direct-street.md) compared the local parser and two live Sarvam models on 48 new fictional conversations. The best isolated result was 20/40 versus 17/40 locally. All three achieved one correct natural update. Wrong writes with plain yes fell from 11 to four for each guarded model. Offline replay reproduced every result. Keep the integration experimental.

The [Sarvam offline trial](sarvam.md) compared two local landmark checks trained on generated examples. Both improved fresh landmark accuracy from 22/40 to 26/40. Both still had five correct updates and four wrong writes. Neither is enabled on the customer path.

The [address comparison](address-context.md) records 27/40 matching proposals, 12/40 correct updates and five incorrect payloads on the final independent set. See the safety findings on a missed Tamil opt-out and the four mislabeled controls. The [earlier evaluation](address.md) preserves the original 3/32 completion result. The [earlier transaction audit](resolution.md) compares the revised engine with the previous release on a second independent evaluation and a separate 48-case safety audit. The [previous multi-turn report](multiturn.md) preserves the first benchmark and the original 13/96 result.

The earlier [160-case comparison](intent.md) measured 85/160 strict successes with the old E5, 82/160 with privacy-constrained runtime Grok and 102/160 with the selected offline teacher. All three wrote the same 21 correct outcomes, including eight withdrawals. No wrong or duplicate writes were observed. Only 13/35 requested business transactions completed. This synthetic benchmark does not establish production readiness.

Before the dialogue changes, the development sets scored 108/117 and 19/20 on routing, 56/64 on strict conversations and 24/24 on the pending-booking withdrawal audit. The previous original local system scored 100/117, 19/20 and 52/64. A clean replay of all three configurations matched every case in the new comparison. Replay of the runtime experiment uses cached responses without any paid network traffic. See `test_teacher.py` for corpus integrity, abstention and projection checks.

`test_generalization.py` checks malformed, slow and unavailable model paths, missing credentials, no authority for topic hints, private demo payloads, conditional changes, unparsed corrections and opt-outs. Both supplied replays, browser and pack checks, the five live sandbox actions, Ruff lint and formatting were rerun. The live run used synthetic shipments and no customer notification provider.

## Container verification

Built the CPU encoder Docker image locally, verified a semantic suggestion in its timeline and previously validated Compose configuration. Two loopback-only containers shared a temporary named volume and a generated key. The second instance read the first instance’s encrypted demo conversation. Both returned healthy status and required authentication for ops. The evaluation endpoint rejected a missing payload with 404 when disabled and 422 when enabled. Full valid payloads were tested separately through FastAPI against the hosted TMS sandbox. No public service was created.

## Decisions and remaining release work

- SQLite and one process replace the proposed multi-worker PostgreSQL stack for this first locally runnable build. Do not scale horizontally. The dashboard polls every three seconds. Migration, backup restoration and load testing remain before production.
- Language rules plus a local similarity model provide conservative clarification. Independent Hindi/Tamil review and broader unseen paraphrases remain. Model-based formal proof was skipped because the highest-risk failures involved network and storage interaction.
- The voice provider, approved test line and consent are unavailable. Voice is outside this pilot. Optional Twilio WhatsApp requires approved templates and consent. No production messaging, credential expiry automation, delivery feed, full audit-log retention policy or external billing integration.
- Public repo creation, hosted HTTPS verification, external CI, dependency review, release rollback rehearsal and final security review remain unverified. Run with synthetic data only. Do not present the local test results as certification for a production pilot.
