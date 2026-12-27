# Dellivery | Failed COD deliveries

## People and the decision

Ritu needs lower returns without increasing courier penalties. Fatima's 40-person desk in Gurugram calls customers from spreadsheets and reaches about 35%, sometimes after the return decision. Karan owns a rate-limited transport system with intermittent failures. Customers want control over where and when to receive a parcel, in a familiar language. Couriers need one correct instruction. Brands lose ₹150–200 in freight for each return.

About 18% of COD shipments fail on the first attempt. This differs from the 31% pilot-brand RTO baseline. Of 2,000 pack incidents, 757 involve unreachable customers and 462 involve addresses. These two workflows cover 61% of the sample. Another 613 records lack language preference. Let customers select or switch language.

## Pilot workflow

Poll open incidents, deduplicate and contact eligible customers within 30 minutes of failure. Use an English, Hindi, Hinglish or Tamil web chat. Ask for missing information and confirm the exact proposed change. Reattempts run today through three days ahead in IST, excluding Sundays. Verify an address with house number, landmark, city and serviceable PIN. Allow a customer to switch COD to prepaid, with the link issued by the TMS. Confirm explicit refusal before RTO. Close abuse politely. Silence triggers one reminder after 30 minutes and a human queue after another 30, pending Fatima's timing approval. Human takeover suspends the bot. STOP immediately suppresses the contact and queues TMS opt-out.

Exclude discounts, free delivery, refund decisions, payment collection and route planning. Use synthetic data for demos. Phone calls need a consented test line and approved provider.

## Measurement and rollout

In week one, stratify usual desk care and assisted care by brand, assigning stable customer groups. Compare customer replies, handoffs, outreach lag, queue age and wrong actions daily. Distinguish a message posted in chat from a customer reached. Stop automation on duplicate dispatch or unwanted outreach and investigate the affected version.

After four weeks, target below 24% RTO using Ritu's confirmed mature pilot shipment denominator, above 70% successful deliveries among completed reattempts, and median failure-to-resolution under two hours. Report pending shipments separately. A verified change is a recovery action. Count rescued shipments only after delivery evidence, which requires a downstream feed. Divide operating costs including infrastructure, models, messages, calls and labour by verified rescues. Explain costs above ₹10. Estimate incremental savings against the comparison cohort.

## Operational risks

Persist a unique command before sending. Reconcile ambiguous responses against shipment history. Ask Karan for key lifetime and slot cutoffs before rollout. Prevent sensitive data entering external AI or logs. Restrict operator access, confirm retention with legal and keep opt-outs across shipments. A wrong slot requires immediate containment, comparison of the confirmed request with courier records and desk-led correction. No undo endpoint is documented.
