# 3. Telegram reminders

**Why.** Nobody opens an app every day to type. So the system asks, and one tap is the whole answer.

## What it looks like

```
Good morning, Robert. Your 08:00 medicines:
• Metformin 500mg, after food
• Amlodipine 5mg

[ Taken all ] [ Some of them ]
[ Later ]     [ Skipping ]
```

After a tap, the same message turns into the record:

```
08:00 medicines
✓ Metformin: taken (08:04)
✓ Amlodipine: taken (08:04)

Next reminder at 20:00.
[ Change ]
[ Something's bothering me ]
```

## How it behaves

**Connecting.** On the About page, make a link for a person and send it to them. It works once, for 24 hours. The bot
first explains what is saved, who sees it, that messages pass through Telegram and OpenAI, that it is not an emergency
service, and how to stop. Nothing works until they tap "I agree".

**Checking the list.** The person who gets the reminders sees every medicine and says "Yes, that's right" or marks what is
wrong. Reminders start only after the yes. The same happens for a new medicine or a new schedule.

**Answering.**

| Button | What happens |
|---|---|
| Taken all | All marked taken |
| Some of them | Tick the ones taken, then Done. The bot asks about each one left; nothing is assumed |
| Later | Asks again in 30 minutes, twice at most |
| Skipping | Marked skipped. No comment, no advice |
| Not sure | Recorded as such, with "check with your doctor or pharmacist before taking another" |
| Change | Corrects an answer, up to 24 hours after the dose was due |

**Who gets them.** Exactly one person per patient: the patient, or a relative who lives with them.

## The logic

`backend/bot/reminders.py` runs every 30 seconds:

```mermaid
flowchart TD
  A[Dose is due] --> B{Someone connected, and<br/>this medicine confirmed?}
  B -->|no| N[not asked, after 60 minutes]
  B -->|yes, at most 60 minutes late| C[Ask]
  B -->|yes, but later: backend was off| N
  C --> D{Answer in 30 minutes?}
  D -->|yes| R[taken, skipped or not sure]
  D -->|Later| L[wait 30 minutes] --> C
  D -->|no| E[Ask once more]
  E -->|nothing in 30 minutes| F[no reply. A late answer still counts for 24 hours]
```

- **Restart safe.** How often a dose was asked, and when to ask next, is on the dose record. A dose is marked as asked
  *before* sending: a crash in between can delay a reminder, but never repeats it.
- **Messages are redrawn from the record** (`backend/bot/prompts.py`). When Linda marks a dose in the web app, Robert's
  message changes too.
- **Each button carries the medicine it is about**, so a tap on an old screen cannot mark another medicine.
- **A yes covers only what was shown.** If a medicine is edited while the question is open, it is asked again.
- **Not at night.** Questions about the list wait until 08:00. Reminders follow the schedule at any hour.

| File in `backend/bot/` | Job |
|---|---|
| `channel.py` | Telegram only. WhatsApp would be a second file like this one |
| `texts.py` | Every sentence the bot says |
| `prompts.py` | Messages with buttons, and what taps mean |
| `reminders.py` | The clock |
| `conversation.py` | Connecting, commands and typed messages |
| `notifier.py` | Messages to the family |
| `runner.py` | The threads |

## What the tests promise

`tests/test_bot_reminders.py`, `test_bot_channel.py`, `test_bot_runner.py`

- Every button, a wrong tick taken back, a double tap, a correction, and a button pressed by the wrong person.
- Restarting in the middle of a reminder neither repeats nor loses it.
- With Telegram down, the bot blocked, or the backend off, a dose becomes "not asked", never "no reply" without asking.
- A reminder goes out on time while the AI is slow.
- The bot's token never appears in a log or an error.

## Limits

- The backend must be running at reminder time. A sleeping laptop sends nothing.
- "Asked" means Telegram accepted the message. It does not prove anyone saw it.
- One Telegram account can be connected for one patient only.
- The bot speaks English. It understands Hindi and mixed text.
