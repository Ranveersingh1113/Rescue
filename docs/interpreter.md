# Model interpreter

The rules could only act on wording someone had anticipated. On fresh fictional customers they finished 116 of 300 conversations. Here a language model reads each message and fills in a small form. Code still decides everything that reaches the carrier. It is off by default.

## Who reads what

The rules act alone only on what an audit showed they read well: a plain yes to the offer on screen, a first complete request, and a short day and time. STOP is always checked by rules first. Tone, money, questions, corrections and longer stories go to the model. An earlier build trusted the rules with more, and at least five of its 20 misses came from them. They garbled three addresses the model had read correctly, closed a chat over "mornings are useless for me" and booked a delivery from a question about a bus.

| Grok 4.20, current rules | Strict | Looser address match |
|---|---|---|
| **Third exam, first attempt** (180) | **166** | **173** |
| First exam, known (180) | 160 | 173 |
| Second exam, known (180) | 160 | 175 |
| Fresh set, known (300) | 275 | 295 |
| Approval controls (38) | 38 | |

The third exam was committed at 8ab6da7 after the code was locked at 6e87cd9 and was scored once. Rules alone get 61. Sarvam 105B gets 166 strict and 169 looser. Grok 4.7 wrote it, which could favour Grok, but the equal strict scores suggest little effect.

Of its seven misses three changed something they should not have. Two were opt-outs: "no stop, dont confirm that" and an angry "leave me alone". The third was a return. The customer wrote "parcel vapas bhej do" with a full address, meaning send it again, and then said yes to the return on screen. A return request that includes a PIN is now treated as an address. That guard came after the first attempt.

The supplied pack stays at 300 of 300 with the model stubbed out. With it on, 75 turns would be sent and none from an address case. How the hosted model reads those 75 has not been measured, because the pack is never sent.

The sections below record the earlier model-only build.

## Results

Scores come from both judge endpoints with a simulated carrier and Sarvam 105B. Grok 4.7 wrote the two exams, so the tested model did not write its own. Each exam was committed before it was scored and nobody read it first.

| Set | Rules | Interpreter |
|---|---|---|
| **First exam, first attempt** (180) | 61 | **153** |
| **Second exam, first attempt** (180) | 58 | **159** |
| Context comparison, first attempt (48) | 27 | 39 |
| Context holdout, first attempt (48) | 30 | 44 |
| Context release, first attempt (24) | 9 | 19 |
| Fresh set, used for tuning (300) | 116 | 273 |
| Supplied pack (300) | 300 | not run |

The first exam was scored at eb080bf and the second at c843984. The first exam was used for fixes before the second was scored. Two guards were added after the second, so the current code has no unseen score of its own. It gets 165 and 159 on the two exams, both now known. The context sets were scored before the second round of fixes.

Scoring is strict. An address with different punctuation counts as wrong. Allowing up to two extra words with every expected word present, the exams are 156 and 165.

The supplied pack never goes to a hosted model. It still passes 300 of 300 on rules.

### Wrong writes

No duplicate writes and no delivery change without the customer confirming the text on screen. On the second exam's first attempt these confirmed writes did not match the intended goal:

- One booking on the wrong day and one in the wrong slot. The slot error is now caught.
- One altered spelling in an address, now undone in code.
- One correct Tamil address with the city in Tamil script.

On each exam one customer was opted out after replying "stop there" to a read-back. The STOP rule did this in both arms. It is left alone because a missed STOP is worse.

On the known sets, the current code still books one wrong day, drops one unit label (`makaan`) and puts one word of a landmark in the street line.

## How a write is authorised

1. The STOP rule runs first and makes no external call.
2. The model picks an intent, a relative day, a slot and address text. It never sees or writes carrier fields.
3. Code turns the day into a date, checks the slot is open, checks the PIN is serviceable and rejects address words or digits the customer did not type. If the local rule plainly reads a different day or slot, the bot asks.
4. The bot reads the exact change back.
5. An approval needs the model, no local objection and a second opinion. That is the local approval rule or, if it does not match, a separate question to the model with the offer and reply only.
6. The existing one-hour expiry, idempotency key and reconciliation are unchanged.

The second opinion was added because the first version approved seven of 38 targeted controls it should not have, such as "yes send it to me" on a return. It now gets all 38 right. An unclear reply shows the offer again.

If the model is slow, down or returns something invalid, that turn uses the rules. An offer waiting at that moment may be dropped and asked for again.

## Privacy

The brief bans customer addresses and phone numbers in third-party AI logs. So by default the host is treated as third party. Address incidents, anything resembling an address or number and any turn after an address has been given stay on local rules. The city on file is withheld. Detection is a cue list, so an address with no digit and no cue word could pass.

In this mode the second exam scores 144 of 180. Address changes stay at 1 of 28.

### Numbers are swapped before anything is sent

In every mode, PINs, phone numbers and house numbers are replaced with stand-ins of the same length and restored locally. `Flat 12B, Hill Road, Pune 411014` leaves as `Flat 37B, Hill Road, Pune 371948`. Dates and clock times stay readable so scheduling still works.

An offline check of 2,596 messages, including the supplied pack and added phone numbers, found no PIN, phone or house number in the outgoing text. The only matches were the 2 in the street name "2nd Cross". Accuracy did not drop. The second exam scores 160 of 180, or 167 with the looser address match. Both exams were already known by then.

Street, building and landmark names still leave. Numbers written as words are not caught. This therefore adds to a host that keeps nothing and does not replace one.

### Sending address turns

`INTERPRETER_PRIVATE=true` lets any turn the rules cannot settle be sent, with numbers swapped. Set it only for a model host you control or one confirmed to retain nothing. Sarvam [keeps data indefinitely until an owner sets a period](https://docs.sarvam.ai/api/platform/data-retention.md) and offers "No retention (0 days)" for Model APIs. That applies only to later requests. Get written confirmation that it covers operational logs before using real customer data. The interpreter columns above use this setting with fictional text. Sarvam publishes [105B weights](https://huggingface.co/sarvamai/sarvam-105b) under Apache 2.0, so it can be self-hosted. That has not been tried here, and it needs several large GPUs or a quantized build. A smaller model may be enough and is also untested.

## Other models

Same prompt and code on the second exam, before numbers were swapped:

| Model | Strict | Looser address match | 120 context cases | Median call |
|---|---|---|---|---|
| Sarvam 105B | 159 | 165 | 107 | 1.0 s |
| Sarvam 105B Conversations | 154 | 162 | not run | 1.0 s |
| Grok 4.20 non-reasoning | 158 | 171 | 110 | 1.5 s |

The prompt was tuned on Sarvam and a Grok model wrote the exam, so each has an advantage. Grok made one payment change in the context cases that the labels do not allow, counted as a miss here. Asked "Shall we switch to online payment?", the customer replied "I need to pay online" in Tamil and Grok read that as a yes.

With numbers swapped, Grok scores 172 of 180 on the second exam and 168 on the first with the looser address match, against 167 and 169 for Sarvam. Addresses across both are 47 and 48 of 56. Grok also passes all 38 approval controls. Treat the two as equal in accuracy.

xAI reports its storage setting on every response, so it can be checked: `x-zero-data-retention: true` means [prompts and outputs are not persisted](https://docs.x.ai/developers/faq/security.md).

## Settings

| Variable | Default |
|---|---|
| `INTERPRETER_URL` | empty, which disables it |
| `INTERPRETER_KEY` | empty |
| `INTERPRETER_MODEL` | `grok-4.20-0309-non-reasoning` |
| `INTERPRETER_REASONING` | empty, which omits the field. Use `none` for Sarvam |
| `INTERPRETER_TIMEOUT` | `6` seconds |
| `INTERPRETER_PRIVATE` | off |

Any OpenAI-compatible chat endpoint with JSON schema output should work. Grok and Sarvam have been tested.

A call took about 1.0 seconds at the median and 1.2 at p95 on the second exam. An approval the local rule does not recognise takes two. That exam used 418 calls, under ₹1 at list price before GST. Some calls failed during heavy replays and succeeded on retry. Check the account's rate limit before a busy pilot.

## STOP and closing replies

The pack asks the bot to "confirm opt-out once, send nothing more". It used to say nothing. It now confirms once and is then silent, and the scorer and tests require that. The abuse reply now points to the support team and the price reply offers a new attempt or a return, also as the pack asks.

## Reproduce

```sh
python -m pytest -q tests/test_interpret.py
python -m experiments.interp_check final
python -m experiments.interp_check final --shared
python -m experiments.interp_check final --rules
```

Answers are cached in ignored `work/interp`. Without the cache a run reads `SARVAM_API_KEY` from `.env` and spends credits. To write another exam use `python -m experiments.interp_set --generate NAME SEED`, which reads `XAI_API_KEY`.
