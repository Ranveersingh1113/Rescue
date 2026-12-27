# Rescue: saving failed deliveries by chat

When a cash-on-delivery parcel cannot be delivered, Rescue messages the customer in **English, Hindi, Hinglish or Tamil**, finds out what went wrong, and fixes it in the carrier's system. If it cannot help, a person takes over.

**Live app:** https://rescue-ndr-pilot.fly.dev (no login needed)

> **Testing STOP?** STOP blocks the customer's phone number, as the brief requires. Shipments you create with `POST /v1/sandbox/ndr` all share one number, so after a STOP, later ones in that sandbox account stay silent. Test STOP last, or use a new account. The 2,000 shipments already in each account have their own numbers and are not affected.

![Team inbox](docs/screens/ops-desktop.png)

## Try it

Open the live app and press **Guided demo**. In about two minutes it takes you through a real case in the carrier's sandbox:

1. A delivery fails, and the app notices by itself.
2. You reply as the customer and confirm the new time.
3. The carrier is updated, and the timeline shows each step.
4. Another customer stays silent, so the app calls them. You answer, by voice or by button.

To explore freely, press **New demo**. Those cases are simulated. Please use made-up details, because the inbox is open to every visitor. New sandbox failures are always Wakefit orders. The judge endpoints were tested with nine of the sandbox's ten brands.

## What it does

- **Books a new attempt** from today to three days ahead, never on a Sunday
- **Corrects an address** and checks the PIN is serviceable
- **Switches cash to online payment** using the carrier's own link
- **Arranges a return**, only after the customer clearly confirms
- **Calls once** if the customer ignores the reminder, using a web call in their browser
- **Never promises** discounts or refunds, and stops for good on STOP
- **Never changes anything without a yes** to the exact details shown

## Judge endpoints

```
POST /api/eval/conversations                 {"awb": "...", "tms_api_key": "..."}
POST /api/eval/conversations/{id}/messages   {"text": "..."}
```

Both return `messages`. The first also returns `conversation_id`. These act on the [official sandbox](https://d2fx6o52qv8n2b.cloudfront.net/). Use a client timeout above 70 seconds, because a reply may wait for the carrier's rate limit.

## Results

| Test | Result |
|---|---|
| New exam nobody had read, first attempt | **166 of 180**, or 173 allowing small address differences |
| Same exam with rules only, no model | 61 of 180 |
| Supplied conversations, rules only | 300 of 300 |
| 28 live chats at the same moment | 28 of 28 |
| Judge endpoints on the sandbox's own shipments, 9 brands, checked in the carrier's records | 20 of 20 |

The model was not run on the supplied conversations, because client data is never sent to an outside model. The exams are fictional and were written by another AI model. Details are in [how messages are read](docs/interpreter.md).

## Customer data and AI

**Chat messages are not stored by the AI provider.** Our xAI account has zero data retention switched on, and xAI confirms it on every chat response.

- PINs, phone numbers and house numbers typed as digits are swapped for fake ones before a message leaves our server.
- Street and landmark names are sent, because the model needs them to read an address. They are not kept.
- The voice call never asks for an address. xAI does not confirm zero retention on speech responses, so calls are limited to made-up customers.
- Our own copy of each chat is encrypted, and message text is kept out of our logs.

More in [how messages are read](docs/interpreter.md#privacy).

## Run it locally

You need Docker. No keys or settings are required.

```sh
docker compose up --build
```

Open http://localhost:8000. Without a model key only the rules answer, which is much weaker. To turn the model on, copy `.env.example` to `.env`, paste an xAI key and start again.

Run the tests

```sh
docker compose run --rm --build -v "./:/app" rescue python -m pytest -q -p no:cacheprovider
```

## Limits

- Tested with fictional customers and the sandbox only, so real deliveries and savings are not measured.
- The voice call rings in the customer's browser, not on a phone line. WhatsApp invitations are built but switched off.
- Cost per rescue is an [estimate](docs/impact.md#sandbox-estimate), because the sandbox has no bills or delivery results.
- Runs on one server. Hindi and Tamil replies still need a native speaker's review.

## Read more

- [Architecture](docs/architecture.md): how it works, with diagrams
- [Decisions](docs/decisions.md): what we chose and why
- [Discovery](docs/discovery.md): the problem, the users and the rollout plan
- [Walkthrough](docs/walkthrough.md): a five-minute demo script
- [Checks](docs/verification.md), [cost and impact](docs/impact.md), [WhatsApp setup](docs/outreach.md)
