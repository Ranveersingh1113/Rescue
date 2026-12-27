# Rescue — Dellivery NDR pilot

**Live app:** https://rescue-ndr-pilot.fly.dev (evaluation endpoints are on, the operator inbox needs a password)

> **Testing STOP:** STOP blocks the customer's phone number, as the brief requires. All sandbox shipments share one number, so later chats in the same sandbox tenant stay silent. Test STOP last, or create a new tenant afterwards.

Rescue offers a multilingual delivery chat, an operator inbox and two judge endpoints backed by the Dellivery sandbox. The pilot runs in one FastAPI process with a durable SQLite database. Read the [model interpreter results](docs/interpreter.md), [contextual confirmation benchmark](docs/context.md), [guided chat results and screenshots](docs/guided.md), [discovery](docs/discovery.md), [verification](docs/verification.md), [address comparison](docs/address-context.md), [direct Sarvam street comparison](docs/direct-street.md), [Sarvam offline trial](docs/sarvam.md), [earlier transaction audit](docs/resolution.md) and the [demo walkthrough](docs/walkthrough.md).

## Run locally with Docker

Install Docker, then from this directory run

```sh
docker compose up --build
```

Open http://localhost:8000. There is no login. Choose **New demo** for a synthetic case. The evaluation endpoints are at http://localhost:8000/api/eval/conversations and use the live sandbox. No keys or settings are needed. Cases survive a restart. `docker compose down -v` deletes them.

Without a model key only the local rules answer. They are much weaker on free-form messages, 61 of 180 on the latest exam against 166 with the model. To turn the model on, copy `.env.example` to `.env`, paste an xAI key and start again. The live app already has the model on.

Run the tests in the same image

```sh
docker compose run --rm --build -v "./:/app" rescue python -m pytest -q -p no:cacheprovider
```

## Run locally with Python

Use Python 3.13 in a virtual environment. From this directory run

```sh
python -m pip install -r requirements.txt
python local_demo.py
```

Open http://127.0.0.1:8765/ and choose **New demo**. Open **Customer chat** in a separate tab. Try “Kal shaam”, change to “afternoon” and confirm the exact date. If tomorrow is Sunday, pick the next valid day. Try a second case and press **Take over**. Send a human reply and resume the assistant. Try STOP in a third case.

For the address demo, choose **Address issue**. Type “Flat 204B, Rose Heights, Birch Road” and open **Enter address**. Check the prefill, add “Opposite Moon School” and PIN 400013, then review. Type “Change landmark to Sunrise Tower” and confirm the revised details. To stay entirely in chat, send the address, landmark and PIN as separate messages and type “yes” after the read-back.

This launcher serves synthetic cases only. It deliberately disables authentication on loopback, creates an ephemeral DB and disables evaluation and polling. Demo PINs use a local stub. Avoid entering real customer data. Exit with Ctrl+C.

## Run against the sandbox

Run a separate server. Supply secrets from a secret manager or a private environment, never from client-side JavaScript or a committed file. PowerShell example for a new disposable test database

```powershell
$env:RESCUE_SECRET = python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
$env:OPS_PASSWORD = Read-Host "Operator password" -MaskInput
$env:ENABLE_EVAL_ROUTES = "true"
$env:RESCUE_DB = "sandbox.db"
python -m uvicorn app:app --workers 1 --no-access-log --port 8000
```

Keep the same RESCUE_SECRET across restarts. Losing it makes existing cases unreadable. Set OPS_PASSWORD to require a login as ops on the operator inbox. Without it the inbox is open, which suits sandbox data only. With TMS_PILOT_KEY set, the inbox refuses everyone until a password exists. Keep access logging off at any reverse proxy too. GET /health checks database access. For hosting use TLS, one process and one instance, secure secrets, no request body capture, rate-limited public ingress and a persistent writable disk. Dockerfile expects /data writable by the rescue user. Never expose the local demo launcher publicly.

- ENABLE_EVAL_ROUTES defaults off. When enabled, POST /api/eval/conversations with {"awb":"...","tms_api_key":"..."} returns conversation_id and messages. POST /api/eval/conversations/{id}/messages with {"text":"..."} returns messages after acting. Hold the opaque ID privately. STOP returns one confirmation, then every later turn returns an empty list. A 503 for an uncertain action is not permission to book again. Requests wait up to TMS_DEADLINE_SECONDS (70) for the carrier's 30-per-minute limit, so allow judges' clients a timeout above that.
- ENABLE_POLLING=true and TMS_PILOT_KEY enable paginated scans of the configured sandbox tenant. Use a different key from judging. Each scan starts at page one, then sleeps two minutes after completion. Chat links expire after seven days. [Optional pilot WhatsApp](docs/outreach.md) requires a provider, public HTTPS, approved senders and an explicit allowlist. Keep it disabled for sandbox data.
- ENABLE_DEMO=true allows sandbox operators to add simulated cases. The metrics use pilot first, otherwise evaluation, otherwise demo. Keep environments separate. BRAND_CONFIG accepts a path to JSON like [these examples](brands.example.json). Formal tone changes the English greeting. Unsupported languages and actions go to the desk. Restart after editing.
- [Impact events](docs/impact.md) replace PILOT_COST_INR and DELIVERED_RESCUES. Connect a trusted delivery and billing feed using IMPACT_TOKEN. Pilot contact requires a customer message or a delivered WhatsApp. A confirmed write counts as a recovery action. Only a subsequent delivery event counts as a delivered rescue.
- Silence after any unanswered bot turn, including a confirmation request, triggers one reminder after 30 minutes and handoff after another 30. The cap is one reminder per conversation. A subsequent unanswered request after that reminder goes straight to the desk after 30 minutes. The default exclusive ends for morning, afternoon and evening are 12, 17 and 21 IST. Configure MORNING_END_HOUR, AFTERNOON_END_HOUR or EVENING_END_HOUR pending agreement with ops.

## Deployment and judging

Compose is for a local run. Its open inbox and generated key are not safe for a public host. If you do host it, set a stable Fernet key in `RESCUE_SECRET`, a strong `OPS_PASSWORD` and `ENABLE_EVAL_ROUTES=true` from a secret manager. The service binds to loopback port 8000 with a persistent named volume at /data. Use a TLS reverse proxy with rate limits and access logging disabled. Keep the volume and key across restarts. Check /health, verify unauthenticated /api/ops returns 401 and test both evaluation routes with a disposable sandbox incident. Disable evaluation after judging. Never use local_demo.py as the public service.

Compose loads [two brand examples](brands.example.json). Example Formal supports all actions and four languages. Example Restricted supports English and Hindi reattempts only. Unsupported initial language preferences fall back to the first allowed language. Unsupported changes go to the desk. Other brands use the defaults.

### Fly.io

[fly.toml](fly.toml) runs one always-on 256 MB machine in Singapore with a 1 GB volume. Put RESCUE_SECRET, OPS_PASSWORD and INTERPRETER_KEY in a git-ignored `.env.fly`, then

```sh
fly auth login
fly apps create rescue-ndr-pilot
fly secrets import --stage < .env.fly
fly deploy --ha=false
```

Keep exactly one machine. The reminder timers and SQLite are not shared between machines.

**Bonus evidence.** Hindi and Tamil script replies work in chat. The live sandbox checks PIN serviceability. No outbound voice calls are implemented. See [synthetic cost and ₹10 threshold](docs/impact.md#synthetic-cost-example).

## Architecture and safety

### Reading messages

Local rules settle a plain yes, STOP, a first complete request and a short day and time. Nothing leaves the server for those. On the supplied pack they would ask the model 75 times across 300 conversations, never for an address case. Tone, money, questions, corrections and longer messages go to the hosted model, with PINs, phone and house numbers swapped for stand-ins. Code decides every carrier write in both cases. If the model is off, slow or down, the rules answer alone. See [results, limits and settings](docs/interpreter.md).

Put the settings in a git-ignored `.env` and start the server with it

```sh
INTERPRETER_URL=https://api.x.ai/v1/chat/completions
INTERPRETER_KEY=${XAI_API_KEY}
INTERPRETER_MODEL=grok-4.20-0309-non-reasoning
INTERPRETER_PRIVATE=true
```

```sh
python -m uvicorn app:app --env-file .env --workers 1 --no-access-log --port 8000
```

INTERPRETER_PRIVATE=true lets unread address messages reach the model. Use it only with a host you control or one confirmed to retain nothing. Without it, messages that look like an address or phone number stay on the rules.

An older local E5 encoder can suggest a clarifying question. It changed no score on 660 conversations, so the image leaves it out. Build with `--build-arg SEMANTIC=true` to include it. See [the original comparison](docs/intent.md).

### Desk and delivery decisions

- After takeover, choose a localized reply or compose a delivery message. For financial questions use the approved seller referral. The server screens custom replies for financial language, requests for secrets and common links. Screening is heuristic. Operators still need training and oversight. Resume the bot to collect structured changes.
- STOP takes priority. Negating a request to unsubscribe keeps contact enabled. An explicit parcel return or two consecutive unqualified order denials can trigger a return proposal. A separate confirmation is required. Ambiguous cancellations, a third denial and unverified legacy proposals go to the desk.
- The primary channel is WhatsApp-style web chat. Optional Twilio invitations use WhatsApp addresses and approved content templates. There is no SMS transport. Previous SMS configuration and queue entries cannot activate WhatsApp sends.

- app.py handles both channels, ownership, the timer loop and the durable pending command. Polling and judge keys are separate by default. Incident and suppression tags are tenant-scoped. Each case has an encrypted body. The index retains shipment ID, brand, status and timing metadata in plaintext. Restrict disk access. Authenticated desk staff can see corrected addresses in the transcript. Phone masking is heuristic. Operators must be trusted.
- dialogue.py parses local fields, language and explicit confirmations. language.py holds the four sets of responses. policy.py uses a tiny local character-trigram nearest-neighbour model trained on hand-authored examples to suggest a clarification when rules cannot classify a turn. It cannot authorise any writes. Pilot and evaluation routing incur no model API fees unless the interpreter is enabled.
- storage.py persists the pending payload and idempotency key before the network call. tms.py reserves rate-limit slots across threads, retries transient errors, checks receipts and reconciles shipment state. On restart the worker checks history before resending an uncertain mutation. STOP persists suppression first. If opt-out sync fails, local suppression remains active.
- For an uncertain action inspect the timeline and GET the shipment independently. Do not issue a new command to reverse it. If conflict remains, verify with the desk and courier before making a correction outside this pilot. The sandbox documents no undo endpoint. Permanent failures and exhausted retries require manual intervention. Stop the process to halt outbound work, retain the database and key, investigate pending commands before restart.

## Reproduce checks

```sh
python -m pytest -q
python -m pip install playwright
python -m playwright install chromium --only-shell
python browser_check.py
python guided_browser.py
python -m experiments.guided_check
python -m experiments.context_check holdout
```

Set PILOT_PACK_DIR to the unpacked [pilot dataset](https://d2ufls9ug2ki79.cloudfront.net/uploaded/1797841775583-dellivery_pack_v1.1.zip), then run

```sh
python pack_check.py
python evaluate.py
python evaluate.py --unknown-language
```

For an opt-in live test run **python live_check.py**. This creates a disposable tenant on the [official sandbox](https://d2fx6o52qv8n2b.cloudfront.net/), creates five synthetic incidents, calls both routes through FastAPI TestClient and independently checks the shipment records. It does not contact real customers. Keep developer test output private if modifying the scripts to use real data.
