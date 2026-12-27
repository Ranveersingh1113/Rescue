# Checks

What was tested, how to repeat it, and what it does not prove. Last run on 27 December 2026.

| Check | How to run it | Result |
|---|---|---|
| Automated tests | `python -m pytest -q` | 1,026 passed |
| Browser, desktop and mobile | `python browser_check.py` and `python guided_browser.py` | Both passed |
| Guided demo and web call | Run in a browser with a recorded voice as the microphone, and again without a key | Both finished, with the right booking at the carrier |
| Supplied conversations | `python evaluate.py` | 300 of 300, rules only, simulated carrier |
| Supplied incidents | `python pack_check.py` | 2,000 incidents, one opening message each after two passes |
| Unread exam | `python -m experiments.interp_check third` | 166 of 180 on the first attempt |
| Live app and sandbox | 14 and 28 chats at the same moment | 14 of 14 and 28 of 28 |
| Judge endpoints, sandbox's own shipments | Five failure reasons in four languages, compared with the carrier's timeline | 20 of 20 on a local copy, 5 of 5 on the live app |
| Restart | Restarted the live machine | All 24 chats kept |
| Lost replies and crashes | `python -m pytest -q tests/test_lost_write.py tests/test_tms.py` | One booking each time, never two |
| Privacy | Offline scan of 2,596 outgoing messages | No PIN, phone or house number left the server |

The browser checks need `python -m pip install playwright` and `python -m playwright install chromium --only-shell`. The supplied data checks need `PILOT_PACK_DIR` set to the unpacked pilot dataset. A new exam run needs an xAI key and spends credit.

## Not proven

- Real deliveries, savings or return rates. The sandbox has no delivery results.
- How the model reads the supplied conversations. They were never sent to it.
- Voice calls with real people, accents or background noise. Hindi and Tamil speech was only checked on computer-made voices.
- Live WhatsApp delivery. Only simulated provider replies were tested.
- Hindi and Tamil wording has not been reviewed by an independent native speaker.
