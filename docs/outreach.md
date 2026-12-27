# Pilot outreach and opt-outs

The customer conversation stays in web chat. An optional Twilio WhatsApp invitation carries the signed chat link. The local demo and judge routes do not send WhatsApp messages. Keep outbound disabled for sample data. A number in a sandbox record does not establish consent.

## Before enabling

1. Provide a public HTTPS chat origin. Keep signed paths, request bodies, Twilio credentials and numbers out of application, proxy and analytics logs. Treat the seven-day link as a secret. The WhatsApp provider receives the destination and link.
2. Configure an approved WhatsApp sender with an inbound route for your destination. Verify eligibility, consent and any required message templates with the provider. Configure the sender's inbound webhook to POST to the exact public URL `https://your-host/api/whatsapp/inbound`. Leave query parameters off. Use [Twilio webhook validation](https://www.twilio.com/docs/usage/webhooks/webhooks-security).
3. Use a dedicated pilot tenant and persistent encrypted case database. Set the following server environment variables privately and restart one worker.

| Setting | Required value |
| --- | --- |
| ENABLE_POLLING, TMS_PILOT_KEY | true and the pilot tenant key |
| TWILIO_ACCOUNT_SID, TWILIO_AUTH_TOKEN | Account credentials from the provider |
| TWILIO_FROM | Approved WhatsApp sender in international phone format |
| CHAT_ORIGIN | HTTPS origin without path or query |
| WHATSAPP_OPENING_SID, WHATSAPP_REMINDER_SID | Approved English Twilio Content SIDs. Each template must accept the complete signed URL in variable 1. |
| Localized Content SIDs | Append `_HI`, `_HINGLISH` or `_TA` to each setting above. For example, set `WHATSAPP_OPENING_SID_TA` and `WHATSAPP_REMINDER_SID_TA` for Tamil. |
| WHATSAPP_ALLOWED_TO | Comma-separated, consented Indian numbers in +91 international format. No wildcard. |
| ENABLE_OUTREACH | true after the safeguards above are verified |

4. Test with a fresh authorised incident and a consenting team device. Verify the invitation opens the correct case. Check the receipt, reply, then opt out. Confirm no further messages are queued for the same contact. Local tests use simulated provider responses and do not establish carrier delivery or the live 30-minute target.

## Template language

The opening uses the customer’s supported language preference. English is the default for missing or unknown preferences. The reminder follows the current chat language. Each send checks its own template. A missing or invalid SID leaves that notification unconfigured, without substituting an English template or sending SMS.

Suggested wording for provider approval follows. Register each translation separately and verify the corresponding SID on a consenting device.

| Language | Opening | Reminder |
| --- | --- | --- |
| English | We couldn’t deliver your order. Open {{1}} to discuss delivery. Reply STOP to opt out. | Still need help with your delivery? Visit {{1}} to continue your chat. Reply STOP to opt out. |
| Hindi | हम आपका ऑर्डर पहुँचा नहीं पाए। डिलीवरी के बारे में बात करने के लिए {{1}} खोलें। संदेश बंद करने के लिए STOP भेजें। | डिलीवरी में अभी भी मदद चाहिए? {{1}} पर बातचीत जारी रखें। संदेश बंद करने के लिए STOP भेजें। |
| Hinglish | Hum aapka order deliver nahi kar paaye. Delivery ke baare mein baat karne ke liye {{1}} kholein. Messages band karne ke liye STOP bhejein. | Delivery mein abhi bhi madad chahiye? {{1}} par baat jaari rakhein. Messages band karne ke liye STOP bhejein. |
| Tamil | உங்கள் ஆர்டரை வழங்க முடியவில்லை. டெலிவரி குறித்துப் பேச {{1}} என்ற இணைப்பைத் திறக்கவும். செய்திகளை நிறுத்த STOP என அனுப்பவும். | டெலிவரிக்கு இன்னும் உதவி வேண்டுமா? {{1}} என்ற இணைப்பில் உரையாடலைத் தொடரவும். செய்திகளை நிறுத்த STOP என அனுப்பவும். |

## How it behaves

- The opening and WhatsApp job are saved together. The sender checks tenant, allowlist, ownership, revision, suppression and time remaining. Expired incidents do not receive late opening invitations. Missing configuration appears in ops. Enabling later does not trigger a historical blast.
- Provider acceptance and handset delivery are separate. The sender polls the [Twilio message resource](https://www.twilio.com/docs/messaging/api/message-resource) for receipts. Time of receipt observation is used for lateness. A pilot case counts as contacted after a delivery receipt or inbound customer message. WhatsApp delivery does not imply parcel delivery.
- A reminder appears in chat after 30 minutes without a response. Its WhatsApp notification requires prior delivery evidence or customer interaction. A handoff, reply or opt-out cancels pending sends. A request already in flight cannot be recalled. If the worker misses both deadlines, it posts the single chat reminder and assigns a human without another external send.
- A 429 allows a bounded retry before expiry. Unclear outcomes, including a lost response or crash after claiming the send, require checking provider history. Never manually resend solely because the dashboard says uncertain.
- The WhatsApp callback validates the signature, sender, account and recipient. It accepts opt-outs only. Other conversations use the web link. Keep the callback active even if outbound is paused. Verify provider-level STOP forwarding on the actual route. WhatsApp suppression is tenant-scoped.
- INR prices are converted to paise. Missing or non-INR prices require the reconciled [billing feed](impact.md). Configure a trusted delivery feed separately.

## Checks

Run `python -m pytest -v tests/test_outreach.py -k "attempt_to_receipt_sla or deadline_after_queue"` for a simulated SLA check. The pilot poll receives the same incident twice at 28 minutes after `attempted_at`. The worker sends once at 29 minutes 28 seconds, leaving 32 seconds of validity. It checks delivery 30 seconds later. A two-second response arrives exactly at the deadline and passes. A three-second response is late. A separate test verifies that a queued opening expires without sending after the deadline. These tests use fake clocks, a sandbox TMS and mocked WhatsApp responses.

Run `python -m pytest -q tests/test_outreach.py tests/test_silence.py tests/test_language_safety.py tests/test_metrics.py`. Review the pilot inbox for unconfigured, failed, uncertain and overdue cases before widening the allowlist. Set ENABLE_OUTREACH=false and restart to stop new dispatches.
