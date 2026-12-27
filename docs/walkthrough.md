# Five-minute walkthrough

Short on time? Press **Guided demo** in the inbox. It covers steps 1, 2 and 5 and a voice call in about two minutes.

1. **Start with the desk.** Show the failed delivery, reason, time and owner. Explain the 35% manual reach rate and the goal of reducing mature cohort RTO from 31% to below 24%. These are client figures and targets.
2. **Reschedule.** In a new demo, open Customer chat. Ask for tomorrow evening, change the slot and confirm the exact date. Avoid Sunday. Show the timeline before and after confirmation. Demo writes are simulated.
3. **Correct an address.** Switch to Hindi or Tamil. Show missing details, an invalid PIN and a valid correction. Explain that demo PINs are simulated. Run `python live_check.py` with synthetic sandbox shipments to show independent carrier evidence for all five actions. Show `python -m pytest tests/test_lost_write.py tests/test_tms.py -q` for response loss and restart recovery.
4. **Exercise safety.** Take over another case. Try a prohibited financial offer, then a legitimate question. Resume and send STOP. Show the suppressed case. Use `python -m pytest tests/test_submission.py -qs` for both brands, language limits, opt-out and evaluation contracts.
5. **Show impact.** Run `python -m pytest tests/test_metrics.py -q`. Explain why a booking is still pending until a delivery scan arrives. See [cost example](impact.md#synthetic-cost-example). Explain that the cost on screen is a sandbox estimate, that the call is a web call, and that live WhatsApp is unverified.

## Guided customer demo

Run `python local_demo.py` and use fresh demo shipments. Only use fictional details. Open **Customer chat** in two tabs for the same address case.

1. Type “Flat 204B, Rose Heights, Birch Road”. Open **Enter address**. The known street and city should be present. Add “Opposite Moon School” and 999999. Submit, then type 400013. This demonstrates field retention after the simulated carrier rejects the first PIN.
2. Read back the complete review card. Type “Change landmark to Sunrise Tower”. Confirm only the new review. The second tab refreshes automatically and an old confirmation cannot write. Show one simulated address update in the operator timeline.
3. In a scheduling case choose **More dates** when available. Type “evening”, change the time, and check the full date before accepting. In a refusal case select **Return order**, then **Cancel**. Delivery remains unchanged.
4. Choose a fresh address case and type “தமிழ்”. Open the form and stop messages. Show that no reminder or further offer appears. `python guided_browser.py` repeats these checks.

## If a reschedule is wrong

“I’m sorry we booked the wrong slot. I’ll take over this shipment now and ask dispatch to pause the attempt. I’ll compare the customer’s last confirmed time in IST with the request and carrier record. I’ll update you in 15 minutes, even if dispatch hasn’t confirmed a correction.”

Check the timeline, request identity and carrier history before any retry. A timed-out response can hide a successful booking. If the carrier already accepted it, the desk must coordinate correction with dispatch because the sandbox has no undo operation. Reconfirm the desired slot with the customer through a permitted channel. Verify the corrected carrier record, document the cause without PII and add a regression test. Pause the affected automation if the issue could recur.

## Trade-offs and week one

Five days favored one worker, durable SQLite, a model that only reads and a human queue. See [decisions](decisions.md). Prioritize accurate confirmations and recovery over extra providers or automated reversals. Before moving the web call to a phone line, require a consented line, approved provider, suppression and ownership checks immediately before dialing, and a single shared reminder budget.

Compare matched brand and reason groups with the manual desk. Review reach within 30 minutes, replies, handoffs, backlog, median resolution, opt-outs, wrong actions and duplicate writes daily. Pause on unwanted outreach or duplicate mutations. Track completed reattempt success, verified deliveries, missing costs and pending outcomes. Wait for mature four-week cohorts before claiming an RTO reduction.
