# Architecture

Rescue is one small web server with a database file. It talks to two outside services: the carrier system (TMS), and xAI for reading unclear messages and for the voice call.

**The main idea: the model reads, the code decides, the customer confirms.** The model never contacts the carrier and never writes a booking.

## The parts

```mermaid
flowchart LR
    C["Customer web chat"] --> A
    J["Judge test endpoints"] --> A
    O["Team inbox"] --> A
    subgraph S["One server"]
        A["app.py<br/>chats, timers, takeover"] --> R["Message reading<br/>rules, then model"]
        R --> P["Policy checks<br/>dates, PIN, brand limits"]
        P --> D[("Encrypted SQLite")]
        D --> T["tms.py<br/>sends and verifies"]
    end
    R -. "unclear messages, numbers swapped" .-> G["Grok, zero data retention"]
    T --> M["Dellivery TMS sandbox"]
```

| File | Job |
|---|---|
| `app.py` | Web routes, judge endpoints, team inbox, reminders, human takeover |
| `interpret.py` | Decides whether rules can settle a message, otherwise asks the model |
| `dialogue.py`, `address_fields.py`, `phrases.py` | The rules for dates, addresses, yes and no, and STOP |
| `language.py` | Replies in English, Hindi, Hinglish and Tamil |
| `guided.py` | Buttons and forms in the customer web chat |
| `policy.py` | What each brand allows |
| `storage.py` | Encrypted cases and the block list |
| `tms.py` | Carrier calls, rate limit, retries and double-booking protection |
| `sandbox.py` | Creates made-up failures for the guided demo and picks them up from the carrier's list |
| `voice.py` | The web call: rings, speaks and listens |
| `outreach.py`, `impact.py` | Optional WhatsApp invitations, and delivery and cost figures |

## What happens to one message

```mermaid
sequenceDiagram
    participant C as Customer
    participant A as App
    participant G as Grok
    participant D as Database
    participant T as TMS
    C->>A: Kal nahi, parso shaam ko bhejo
    A->>A: Is it STOP? Can the rules settle it?
    A->>G: If not, ask what it means, numbers swapped
    G-->>A: Book again, day after tomorrow, evening
    A->>A: Check the date, slot, PIN and brand limits
    A-->>C: Read back the exact change and ask yes or no
    C->>A: Haan
    A->>D: Save the command and its unique key
    A->>T: Send it once
    T-->>A: Receipt
    A->>A: Check the receipt matches the request
    A-->>C: Your delivery is booked
```

1. **STOP comes first.** It is handled by rules on our server, blocks the phone number and gets one confirmation.
2. **Rules handle the simple messages:** a plain yes, a first complete request, a short day and time.
3. **The model handles the rest.** It fills in a small form: intent, day, slot and address words. PINs, phone and house numbers are swapped for stand-ins first and restored on our server.
4. **Code checks the form.** Dates must be within three days and not a Sunday. The PIN must be serviceable. Address words must be ones the customer typed.
5. **Nothing changes without a yes** to the exact text on screen. An unclear yes gets a second check.

## When things go wrong

| Problem | What happens |
|---|---|
| The model is slow or down | The rules answer that message instead |
| Many messages arrive at once | They wait up to 15 seconds for a free model slot |
| The carrier times out after a booking | We check the shipment record before trying again, so it is not booked twice |
| The server restarts mid-booking | The saved command is picked up and checked first |
| The carrier's limit of 30 calls a minute is reached | Requests wait up to 70 seconds, so clients need a longer timeout |
| The customer goes quiet | One reminder after 30 minutes. In demos, one web call after another 30, between 9 am and 9 pm. Then the team queue |
| The bot cannot help | A person takes over and the bot stays silent |

## Data model

Everything is in one SQLite file. A case is one failed delivery and its whole conversation.

```mermaid
erDiagram
    cases ||--o{ whatsapp_jobs : "invitations to send"
    cases ||--o{ impact_events : "delivery results and costs"
    suppressed ||--o{ cases : "blocks by contact"
    cases {
        text id PK "random"
        text incident UK "keyed hash, stops duplicate chats"
        text contact "keyed hash of the phone number"
        text status "waiting, human, reattempt, rto..."
        real updated
        real due "next reminder, call or retry"
        text summary "list view: AWB, brand, reason, result"
        blob body "encrypted: customer, chat, timeline, pending command"
    }
    suppressed {
        text contact PK "keyed hash, set by STOP"
    }
    whatsapp_jobs {
        text id FK
        text kind "opening or reminder"
        real due
    }
    impact_events {
        text event_key PK "keyed hash, stops double counting"
        text case_id FK
        text kind "delivered, rto, cost, outreach_cost"
        int amount_paise
    }
    cohort_shipments {
        text awb_tag PK "keyed hash"
        text status "delivered, rto, pending"
    }
    tms_requests {
        blob bucket "hash of the carrier key"
        real expires "rate limit window"
        int scan "background or customer request"
    }
```

- **Names, phone numbers, addresses and messages** are only in the encrypted `body`.
- **A booking waiting to be sent** is saved in `body` with its unique key first, so a restart can finish it safely.
- **Unique `incident`** means the same failure never opens two chats.

## Finding failed deliveries

The app checks the carrier's list of open failures. It opens one chat per failure, however often it sees it.

- **Real account:** every two minutes, when a pilot key is set.
- **Guided demo:** every two seconds. Each demo gets its own sandbox account, so one visitor's STOP cannot silence another's demo. Sandbox accounts start with 2,000 old failures, so the app reads only what was added after them.

## The voice call

The customer's web page rings. The call speaks the bot's message and sends the answer into the same chat, so the same rules and the same yes apply. Customers can talk or press buttons. Without a voice key, the browser speaks and the buttons still work.

**Addresses are never taken by voice.** Numbers cannot be swapped inside a recording, so the call asks the customer to type the address instead. xAI's speech service does not confirm zero retention on each response as its chat service does, so calls are limited to made-up customers.

## Trade-offs

| We chose | Instead of | What we gave up |
|---|---|---|
| One server and SQLite | Several servers and PostgreSQL | Growth past one machine |
| Model reads, code decides | An AI agent that calls the carrier itself | Some flexibility in odd conversations |
| A yes to every change | Acting on the first message | Speed, since each change takes two messages |
| Checking the carrier for new failures | A webhook | A delay of up to two minutes, but no missed events |
| STOP blocks the phone number | Blocking one parcel | Later chats to that number, even when helpful |
| A web chat and web call | WhatsApp and phone lines | Reaching customers who do not open the link |

The full list, with reasons, is in [decisions](docs/decisions.md).

## Deployment

The live app is one always-on machine on Fly.io with a 1 GB encrypted disk. See [fly.toml](fly.toml). **Run exactly one machine**, because the timers and SQLite are not shared.

```sh
fly auth login
fly apps create rescue-ndr-pilot
fly secrets import --stage < .env.fly
fly deploy --ha=false
```

`.env.fly` is ignored by git and holds `RESCUE_SECRET` and `INTERPRETER_KEY`. Keep `RESCUE_SECRET` safe, because saved chats cannot be opened without it.

## Settings

| Variable | Purpose |
|---|---|
| `RESCUE_SECRET` | Encryption key for saved cases. Required outside Docker Compose |
| `INTERPRETER_URL`, `INTERPRETER_KEY`, `INTERPRETER_MODEL` | The model. Without a URL only the rules run |
| `INTERPRETER_PRIVATE` | `true` lets address messages reach the model. Use only with a host that keeps nothing |
| `ENABLE_EVAL_ROUTES` | Turns on the judge endpoints |
| `ENABLE_DEMO` | Turns on **Guided demo** and **New demo** in the inbox |
| `ENABLE_VOICE`, `VOICE_URL` | Turns on the web call, and the hosted voice that uses `INTERPRETER_KEY` |
| `OPS_PASSWORD` | Adds a login to the inbox, username `ops`. Without it the inbox is open |
| `TMS_PILOT_KEY`, `ENABLE_POLLING` | Pick up real incidents every two minutes. The inbox then refuses to open without a password |
| `BRAND_CONFIG` | Brand rules, see [examples](brands.example.json) |
