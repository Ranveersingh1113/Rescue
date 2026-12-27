# Architecture

Rescue is one small web server with a database file. It talks to two outside services: the carrier system (TMS) and a language model that helps read messages.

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
| The customer goes quiet | One reminder after 30 minutes, then the team queue after another 30 |
| The bot cannot help | A person takes over and the bot stays silent |

## Deployment

The live app is one always-on machine on Fly.io with a 1 GB encrypted disk. See [fly.toml](../fly.toml). **Run exactly one machine**, because the timers and SQLite are not shared.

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
| `ENABLE_DEMO` | Turns on **New demo** in the inbox |
| `OPS_PASSWORD` | Adds a login to the inbox, username `ops`. Without it the inbox is open |
| `TMS_PILOT_KEY`, `ENABLE_POLLING` | Pick up real incidents every two minutes. The inbox then refuses to open without a password |
| `BRAND_CONFIG` | Brand rules, see [examples](../brands.example.json) |
