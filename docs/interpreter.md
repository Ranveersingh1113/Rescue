# How messages are read

Rules read simple messages. A hosted language model reads the rest. Code decides everything that reaches the carrier.

## Who reads what

| Rules, on our server | Model |
|---|---|
| STOP, always checked first | Tone and anger |
| A plain yes to the offer on screen | Money and discounts |
| A first, complete request or address | Questions and corrections |
| A short day and time, like "kal shaam" | Longer or unclear messages |

On the supplied conversations the rules would ask the model 75 times across 300 chats, never for an address case.

## Results

Each exam has 180 fictional chats in four languages, including 40 where nothing should change. Each was locked in git before it was scored. "Looser" allows up to two extra words in an address.

| Exam | Strict | Looser |
|---|---|---|
| **Third, first attempt** | **166** | **173** |
| Third, Sarvam 105B instead of Grok | 166 | 169 |
| Third, rules only | 61 | 61 |
| Second, already seen | 160 | 175 |
| First, already seen | 160 | 173 |

The model tested is Grok 4.20. Grok 4.7 wrote the exams, which could favour Grok, though Sarvam's equal strict score suggests little effect.

**What went wrong.** Three of the seven misses changed something they should not have. Two were read as STOP: "no stop, dont confirm that" and an angry "leave me alone". In the third, "parcel vapas bhej do" with a full address meant send it again, but we offered a return and the customer said yes. A return request with a PIN is now treated as an address. That fix came after the first attempt, so the score does not include it.

## How a change is approved

1. The model picks an intent, a day, a slot and address words. It never sees or writes carrier fields.
2. Code works out the date, checks the slot and PIN, and rejects address words the customer did not type.
3. The bot reads the exact change back.
4. A yes needs the rules to agree, or a second question to the model. All 38 tricky replies we wrote for this come out right.

If the model is slow, down or returns something invalid, the rules answer that message.

## Privacy

- **Numbers are swapped.** `Flat 12B, Hill Road, Pune 411014` leaves as `Flat 37B, Hill Road, Pune 371948`. The real numbers are restored on our server.
- **Names still leave.** Street, building and landmark names are sent, and so are numbers written as words. So use a host that keeps nothing.
- **The live app uses zero data retention.** xAI reports it on each response with `x-zero-data-retention: true`, meaning [prompts and outputs are not persisted](https://docs.x.ai/developers/faq/security.md).
- **Off by default.** Unless `INTERPRETER_PRIVATE=true`, messages that look like an address or number stay on the rules.

## Settings

| Variable | Default |
|---|---|
| `INTERPRETER_URL` | empty, which turns the model off |
| `INTERPRETER_KEY` | empty |
| `INTERPRETER_MODEL` | `grok-4.20-0309-non-reasoning` |
| `INTERPRETER_REASONING` | empty. Use `none` for Sarvam |
| `INTERPRETER_TIMEOUT` | `6` seconds |
| `INTERPRETER_PRIVATE` | off |

## Repeat the scores

```sh
python -m experiments.interp_check third
python -m experiments.interp_check third --rules
```

The first needs `XAI_API_KEY` in `.env` and spends credit. Answers are cached in the ignored `work/interp` folder. To write a new exam use `python -m experiments.interp_set --generate NAME SEED`.
