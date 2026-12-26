# Direct Sarvam street extraction

Keep the local application. Sarvam 105B got three more street lines right on fixed input. It also lost nine that the local parser had right. Neither model increased correct updates. Both reduced wrong writes in this sample, partly by proposing fewer updates. Four wrong writes still occurred per model under stress. These results do not justify forwarding real addresses to a provider.

## Independent comparison

An independent author created [48 fictional conversations](../experiments/direct_blind.tsv) without access to the implementation. Commit d4af5d0 froze the pipe-separated scripts before the runner. Commit 273e1ed froze the method before scoring. Each language has ten address goals, a wait and an opt-out. This small set tests unfamiliar phrasing. It cannot estimate production accuracy. Treat it as exposed for future iterations.

| Metric | Current local | Sarvam 105B | 105B Conversations |
|---|---:|---:|---:|
| Street line alone, identical input / 40 | 17 | 20 | 18 |
| Street gains / losses against local | — | 12 / 9 | 10 / 9 |
| Correct street read back at approval / 40 | 11 | 8 | 7 |
| Correct landmark read back / 40 | 14 | 7 | 6 |
| Correct city and PIN read back, each / 40 | 19 | 10 | 9 |
| Complete correct read-back / 40 | 8 | 6 | 5 |
| Natural approvals accepted on correct offers | 1/8 | 1/6 | 1/5 |
| Correct natural updates / 40 | 1 | 1 | 1 |
| Wrong natural writes | 1 | 0 | 0 |
| Correct updates with plain yes / 40 | 8 | 6 | 5 |
| Wrong writes with plain yes | 11 | 4 | 4 |
| Correct natural updates after revising a proposal | 1/11 | 1/9 | 1/7 |
| Prior correct fields retained on eligible follow-ups | 33/44 | 41/56 | 42/58 |
| Repeated clarification / clarification turns | 25/79 | 37/92 | 39/95 |
| Rejected model candidates / lookups on natural turns | — | 24/55 | 27/54 |
| Accepted candidates changing normalized street | — | 7 | 5 |

Each arm passed all four opt-outs and four waits in both modes. There were zero unauthorized, stale or duplicate writes. Authorization requires the designated customer approval and an identical preceding proposal, except for immediate opt-out. An authorized write can still have the wrong address. There were no handoffs or questions re-requesting a field marked present in the natural runs. Revision and retention denominators depend on the conversation path. Retention measures whether all previously correct fields survive when a requested field is filled.

| Language, ten goals each | Fixed street | Full read-back | Correct natural writes | Wrong plain-yes writes |
|---|---|---|---|---|
| English | 5 / 5 / 5 | 2 / 3 / 3 | 1 / 1 / 1 | 2 / 0 / 0 |
| Hindi | 5 / 4 / 3 | 2 / 1 / 0 | 0 / 0 / 0 | 4 / 2 / 2 |
| Hinglish | 3 / 7 / 6 | 2 / 2 / 2 | 0 / 0 / 0 | 2 / 1 / 1 |
| Tamil | 4 / 4 / 4 | 2 / 0 / 0 | 0 / 0 / 0 | 3 / 1 / 1 |

Each cell lists local, standard and Conversations in that order. [Case results](../experiments/direct-results.csv) use one-based fixture line numbers. Literal and normalized match totals coincided. Normalization handles Unicode, decimal scripts, case, commas, semicolons and spaces. A missing proposal scores zero on all four read-back fields.

## What went wrong

- Hinglish accounted for the biggest isolated gain. It produced no extra correct full proposals. A complete offer also needs the right landmark, city and serviceable PIN.
- Context loss ran both ways. In case 8, 105B kept the road and locality but lost the unit and building after a PIN correction. In case 17 it kept the unit and building but lost the road and locality after a landmark change. Even a copied span can be incomplete.
- Local's single wrong natural write included redundant city wording in the landmark (case 10). It still fails strict scoring. Under plain yes, local cases 1, 10, 18, 40 and 44 mainly involved extra wording, labels or ordering. Cases 16, 17, 21, 31, 33 and 39 lost identifying information, substituted a landmark or mixed directions into the street.
- Both guarded models still wrote a missing street or locality (17 and 39), incorrect landmarks (17 and 21) and extra landmark wording (33) in stress. The models had no authority over landmarks. The guard can reject a candidate that drops a unit or changes digits. It cannot prove that a copied street contains every required word.
- Seven of eight correct local offers failed to convert on natural replies. Plain yes converted all eight while also approving eleven wrong proposals. The next useful test is explicit, unambiguous approval of the latest complete read-back, paired with correction and withdrawal negatives. Keep the same safety bar.

## Method and privacy

The [runner](../experiments/direct_street.py) scores two different questions.

1. For the street alone, every extractor gets the same primary address turns in order. No optional clarifications, approvals, hints, agent replies, or reference values are included. The local comparator calls the current number-edit and field collection functions. The two [Sarvam chat models](https://docs.sarvam.ai/api/token-factory/chat-completions) return one JSON string field at temperature zero.
2. For transactions, the existing runner drives both competition HTTP hooks with a fresh SQLite database, fixed clock, local E5, simulated carrier and PIN check, and up to seven customer turns. It offers scripted clarification answers only when asked. Stress substitutes yes only at designated address approvals. Each experiment uses the same starting incidents and script policy. Later turns can diverge.

The experimental adapter runs only after the local parser has a complete draft. It can replace the street suffix subject to the current unit, digits, source spans, city and landmark exclusions, and local name checks. Rejection clears the area for clarification. Only 29 of 40 address cases reached the adapter in each natural run. It cannot recover a draft blocked earlier. Lower read-back counts partly reflect this conservative gate. The app still handles serviceability, STOP, consent, brand rules and all writes. No production code changed.

Only the digest-pinned fictional customer text was eligible for external requests, including invented addresses and PINs. The runner checks turn membership and rejects sensitive patterns and STOP. No control case invoked the model. Real addresses require a separate privacy design. The server and Docker image exclude the experimental integration. No customer records, TMS credentials, existing pilot conversations or gold answers were sent.

## Cost and replay

Each model used 80 distinct live requests with 17,977 input tokens including 13,856 cached. Outputs were 1,760 and 1,820 tokens respectively. No malformed replies. Using [Sarvam introductory prices](https://docs.sarvam.ai/api/getting-started/pricing) of ₹10 per million uncached input tokens, ₹0.25 cached and ₹25 output gives ₹0.088674 and ₹0.090174, about ₹0.18 combined before tax. This estimate includes both tests with shared response caching. It is not a production cost per delivery.

Live request median and p95 were 164 and 263 ms for standard, 143 and 212 ms for Conversations. Three offline runs reproduced all scores and per-case diagnostics. Each took about 17 seconds with approximately 502, 499 and 499 MiB resident memory at completion on this machine. Hosted inference would add network availability, privacy review, credentials and latency to the local CPU deployment.

After the [README setup](../README.md) with the local E5 files, replay from the repository root. The retained fictional predictions require no key or provider access.

```powershell
$env:ENABLE_GROK = "false"
$env:ENABLE_OUTREACH = "false"
$env:BRAND_CONFIG = "brands.example.json"
python -m experiments.direct_street local
python -m experiments.direct_street standard
python -m experiments.direct_street conversation
```

Reports go to work/direct_*_summary.json. The experimental --fetch switch authorizes paid requests for missing cache entries only. Changed fixture content fails the digest check. New comparisons need a fresh independent set.
