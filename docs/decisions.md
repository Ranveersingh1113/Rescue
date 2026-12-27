# Decisions

The choices that shaped the project, in rough order, with what each one cost us.

### 1. Read back every change and wait for a yes
A wrong booking or return is worse than one more message. The sandbox documents no undo. So the bot shows the exact date, address or return and acts only on a yes to that text.
**Cost:** every change takes at least two messages.

### 2. Save first, send once, then check
Each command is saved with a unique key before it is sent. If the carrier times out, we look at the shipment record before trying again. This prevents double bookings, even if the server crashes halfway.
**Cost:** some replies wait for the carrier.

### 3. One server and SQLite
A larger setup with several servers and PostgreSQL was planned and dropped. One process is easier to get right in a short build and is enough for a pilot.
**Cost:** it cannot run on more than one machine.

### 4. STOP blocks the phone number, not just the parcel
The client said a person who says STOP must never be messaged again. We confirm once, then stay silent. Newly created sandbox shipments all share one phone number, so a STOP on one also silences later ones in the same account. We considered an exception for judges and rejected it, because the test should show what real customers get.
**Cost:** phrases like "stop there" are sometimes read as STOP. We accept that, because missing a real STOP is worse.

### 5. Move from rules to a language model
Rules passed all 300 supplied conversations but only 116 of 300 new ones. They only knew wording we had thought of. We tried a small local model and extra training examples written by larger models. None helped enough, so that code was removed. A hosted model now fills in a small form, and our code still decides.
**Cost:** a paid outside service, and about two seconds per message.

### 6. A second check before accepting an unclear yes
The first model version accepted 7 of 38 replies it should not have, such as "yes send it to me" when the offer was a return. An unclear yes now needs a second, separate check. All 38 are right.
**Cost:** one extra model call for those replies.

### 7. Protect customer details
The client does not want phone numbers or addresses in outside AI logs. PINs, phone and house numbers are swapped before anything is sent, and the model host is set to keep nothing. The supplied client conversations were never sent to a hosted model.
**Cost:** street and landmark names still reach the model, because it cannot read an address without them. They are not stored there.

### 8. Grok instead of Sarvam
Both were equally accurate in our tests. Grok confirms zero data retention on every response, so we can check it. The shortest retention our Sarvam account offered was one day.
**Cost:** Grok is a little slower. Switching back only needs settings.

### 9. Let the rules do less
An audit found the rules caused at least 5 of 20 mistakes, such as garbling addresses the model had read correctly. They now settle only what they read reliably: STOP, a plain yes, a first complete request, and a short day and time.
**Cost:** more messages go to the model.

### 10. Test on chats nobody had read
Scores on familiar examples were misleading. So we had new fictional exams written, locked them in git before scoring, and reported the first result. The latest is 166 of 180, or 173 allowing small address differences.
**Cost:** a Grok model wrote the exams, which could favour Grok. Sarvam scored the same 166.

### 11. Fly.io instead of Vercel
Reminders and the database need a server that is always on. Vercel runs code only on request and does not keep a database file.
**Cost:** a small monthly bill beyond the free allowance.

### 12. No login during judging
Judges can open the team inbox directly. It holds made-up test data only. If real customers are ever connected, the app refuses to open the inbox without a password.
**Cost:** any visitor can read or take over a test chat.

### 13. Web chat first
Web chat needs no provider approval, so all the effort went into getting changes right. WhatsApp invitations are built but switched off, because they need an approved sender and customer consent.
**Cost:** customers have to open a link.

### 14. The voice call rings in the browser
A phone line needs a paid provider, and trial accounts can only call numbers verified in advance, so judges could not try it. A web call works for everyone and uses the same chat rules. It never takes an address, because a recording cannot have its numbers hidden.
**Cost:** it only reaches a customer who has the chat page open. A phone provider would be the next step.
