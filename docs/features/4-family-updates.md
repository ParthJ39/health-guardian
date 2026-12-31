# 4. Family updates

**Why.** The family should stop wondering without phoning every evening, and should hear at once when it matters. Too many
messages would be ignored, so the default is one a day.

## What it looks like

```
Robert's day, 31 December
✓ Morning medicines (08:00): taken
○ Evening medicines (20:00): no reply
No reply doesn't mean they were missed.
Mentioned today: dizziness (3 times this week)
```

## How it behaves

Each family member chooses with `/settings`:

| Setting | They get |
|---|---|
| Evening summary (default) | One message at 21:30 on the patient's clock |
| Summary, and tell me when a reminder goes unanswered | Also a message after an hour without a reply, and one when the answer comes |
| Urgent messages only | Only alerts |

The patient sees everyone with `/family` and can turn any person off. That stops urgent messages to that person too.

**Urgent alerts**

| Level | Family hears |
|---|---|
| critical, such as chest pain | At once, every time |
| high, such as a fall | At once, but the same concern only once in 24 hours |
| medium, low | Nothing. It is in the app |

The message names the concern and does not copy the person's words: *"Robert mentioned chest pain. Please call them now."*

**The sender always knows where they stand:** "I've let Linda know", "I'm trying to reach Linda…", "I could not reach Linda",
or "Nobody in the family is connected". The web chat shows the same lines.

The family is also told when reminders are not reaching the person, and when the person says a medicine on the list is wrong.

## The logic

`backend/bot/notifier.py`. Every message is first saved as an `Outbox` record. Its id is made from what it is about
(`summary:2026-12-31|<contact>`), so the same news cannot be sent twice, even after a restart. A failed one is tried again
every 30 seconds for 10 minutes, then marked failed. If it was an alert, the sender is told.

The summary is written by plain rules in `backend/core/summary.py`, not by AI.

## What the tests promise

`tests/test_bot_family.py`, `tests/test_bot_week.py`

- A quiet day is one short message. The word "missed" is never used for an unanswered reminder.
- Alerts: critical every time, high once a day, never to the person who reported it, never to someone turned off.
- "I've let Linda know" appears only if Telegram accepted the message to Linda.
- A failed alert is retried, delivered once, or reported back to the sender.
- **Seven invented days** run on a fake clock: forgetting, answering hours late, taking one of two, a wrong tap, a relative
  recording first, the backend off overnight, a changed schedule, and ignoring the bot for a day.

## Limits

- If the backend is off from 21:30 until midnight, that day's summary is not sent. The app still has the record.
- The time can only be changed in the database for now (`summary_time` on the patient).
- An alert depends on Telegram and on this backend running. **It does not replace calling 112 or 108.**
