# Pilot delivery and cost events

## Sandbox estimate

The sandbox has no bills and no delivery results. So the inbox shows an estimate, marked **est.**, which adds up every sandbox chat, rescued or not, and divides by confirmed recovery actions.

| Item | Assumed price | Source |
|---|---|---|
| Invitation or reminder | ₹0.58 | [Twilio's $0.005 fee](https://www.twilio.com/en-us/whatsapp/pricing) and a reported Meta utility rate of ₹0.115 |
| Message read by the model | ₹0.10 | Average of 12 real Grok calls |
| Web call | ₹0.50 | [xAI's speech prices](https://docs.x.ai/developers/model-capabilities/audio/voice), about three spoken messages |

Prices use ₹93 to the dollar, on 27 December 2026. Staff time, hosting, tax and phone line charges are not included, so a real figure will be higher. The client's limit is ₹10.

## Synthetic cost example

Run `python -m pytest tests/test_metrics.py::test_metrics -q`. Ten synthetic cases each incur an assumed ₹3.60 outreach cost. Six recovery actions yield four verified deliveries. ₹36 divided by six gives ₹6 per action. ₹36 divided by four gives ₹9 per rescue. An assumed ₹4 labour charge raises the latter to ₹10. A further ₹2 raises it to ₹10.50, above the review threshold. These amounts illustrate the calculation. Real reporting requires complete costs and carrier evidence.

The desk shows the delivered count immediately alongside pending outcomes. Final percentages and price per rescue wait for complete delivery evidence. Missing outreach prices also delay cost reporting.

## Full shipment cohort and reattempt outcomes

Use the same bearer token as the event endpoint below. Send the complete shipment population for the pilot brands and period, including successful first attempts, to `PUT /api/impact/cohort`. Replace the snapshot when the carrier publishes new outcomes.

```json
{"shipments":[{"awb":"A17","status":"delivered"},{"awb":"B19","status":"rto"},{"awb":"C21","status":"pending"}]}
```

The endpoint accepts 1–50,000 unique AWBs and requires every existing pilot AWB. It atomically replaces the previous snapshot with keyed AWB digests and statuses. Each database represents one pilot cohort. The source must guarantee inclusion of non-NDR shipments. A new pilot AWB missing from the snapshot invalidates coverage until the next upload.

- **Cohort RTO** is final returns divided by all shipments in the snapshot. It remains unavailable without full coverage or while any shipments are pending. The snapshot is independent of case-level impact events.
- **NDR RTO** is the share of distinct pilot NDR AWBs with a direct confirmed return or a verified return after a recovery action. It includes unresolved AWBs in the denominator and is a running measure.
- **Reattempt success** uses only cases with a confirmed reattempt. It divides delivered outcomes by completed outcomes (delivered or RTO) from the case event feed. Pending cases are reported separately. The source must associate the final scan with the reattempt. This metric cannot distinguish multiple courier visits within one case.

## Individual delivery and billing events

Connect a trusted carrier or billing adapter to `POST /api/impact/{case_id}` over HTTPS. Set a separate random `IMPACT_TOKEN` on the server and adapter. Without it the route is disabled. Send `Authorization: Bearer <token>` and `Content-Type: application/json`. Get the pilot case ID and matching air waybill (`awb`) from the authenticated `GET /api/ops` case list. Keep the token out of browser code.

Send one event per request. Example payloads for the same case follow.

```json
{"event_id":"carrier:scan:781","awb":"A17","kind":"delivered"}
```

```json
{"event_id":"billing:line:208","awb":"A17","kind":"cost","amount_paise":125}
```

| Kind | Source and meaning |
| --- | --- |
| `delivered` or `rto` | Final carrier result after a confirmed reattempt, address update or prepaid switch. Send only one result. Omit the amount. A scheduled attempt, payment link or closed incident does not establish delivery. |
| `outreach_cost` | Final outreach bill for this case when provider pricing is unavailable. Send once after billing settles, including explicit zero if free. A later provider price replaces this fallback. |
| `cost` | One additional non-outreach expense, such as a handling charge. Never include outreach fees here. |

Use nonnegative integer paise for charges (100 paise = ₹1). Give each source record a globally unique, stable `event_id` of 1–160 letters, digits or `._:/-` characters. Prefix IDs with the source and keep personal details out of them. The database stores a keyed digest of the ID, case reference, kind, amount and receipt time. The adapter must validate source records, match the correct incident and send only final scans that followed recovery. The endpoint checks the case and AWB against local records. It does not query a carrier or verify when a scan occurred.

On success the response is `{"recorded":true}`. An exact retry returns `{"recorded":false}` with HTTP 200. Reuse of an ID with changed content, a conflicting final record or a premature scan returns 409. Retry a premature scan after the recovery write is confirmed. Investigate conflicts before resubmitting. A missing or mismatched pilot case returns 404. Invalid credentials return 401 and malformed events return 422.

## Reading the dashboard

`GET /api/ops` reports pilot results separately from evaluation and demo traffic. Old environment totals are ignored.

* `delivered_rescues` and `verified_rto` count recorded final results after recovery. `delivery_pending` counts recovery actions without a final result. `rescued_pct` is delivered rescues divided by **all pilot cases**, including unresolved cases. It stays null until there is at least one recovery and every recovery has a result.
* `recorded_cost_paise` sums available outreach prices and incremental charges across **all pilot cases**. Check `cost_pending` for cases missing outreach pricing, even if the recorded sum is zero. Further charges can change these figures as billing arrives.
* `cost_per_action` divides that sum by confirmed recovery actions. `cost_per_rescue` divides it by delivered rescues. Both are in rupees, rounded to the nearest paise, and stay null while any outreach price is missing or the denominator is zero. Cost per rescue also requires complete delivery coverage.
