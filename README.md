# Rescue: saving failed deliveries by chat

When a cash-on-delivery parcel cannot be delivered, Rescue messages the customer in **English, Hindi, Hinglish or Tamil**, finds out what went wrong, and fixes it in the carrier's system. If it cannot help, a person takes over.

**Live app:** https://rescue-ndr-pilot.fly.dev (no login needed)

> **Testing STOP?** STOP blocks the customer's phone number, as the brief requires. All sandbox shipments share one number, so later chats in the same sandbox tenant stay silent. Test STOP last, or create a new tenant afterwards.

![Team inbox](docs/screens/ops-desktop.png)

## Try it

1. Open the live app and press **New demo**.
2. Choose **Customer chat** and reply as the customer. Try "kal shaam ko bhej do", then "haan".
3. Go back to the inbox to see what happened, or press **Take over** to reply yourself.

Demo cases are simulated. Please use made-up details, because the inbox is open to every visitor.

## What it does

- **Books a new attempt** from today to three days ahead, never on a Sunday
- **Corrects an address** and checks the PIN is serviceable
- **Switches cash to online payment** using the carrier's own link
- **Arranges a return**, only after the customer clearly confirms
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

The model was not run on the supplied conversations, because client data is never sent to an outside model. The exams are fictional and were written by another AI model. Details are in [how messages are read](docs/interpreter.md).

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
- No voice calls. WhatsApp invitations are built but switched off.
- Runs on one server. Hindi and Tamil replies still need a native speaker's review.

## Read more

- [Architecture](docs/architecture.md): how it works, with diagrams
- [Decisions](docs/decisions.md): what we chose and why
- [Discovery](docs/discovery.md): the problem, the users and the rollout plan
- [Walkthrough](docs/walkthrough.md): a five-minute demo script
- [Checks](docs/verification.md), [cost and impact](docs/impact.md), [WhatsApp setup](docs/outreach.md)
