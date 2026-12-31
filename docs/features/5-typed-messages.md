# 5. Writing to the bot

**Why.** Some things have no button: "thoda chakkar aa raha hai", "took it at lunch", "can I take a painkiller?". People can
write in their own words, or tap the mic on their keyboard and speak.

## What it looks like

| They write | The bot answers |
|---|---|
| thoda chakkar aa raha hai | Saved: dizziness, mild. `[That's wrong]` |
| le li (one medicine waiting) | Saved: Metformin 08:00. `[That's wrong]` |
| took it (two waiting) | Which one was taken? `[Metformin, 08:00] [Amlodipine, 08:00] [All of them] [None of these]` |
| took Crocin (not on the list) | Crocin is not on the medicine list, so I kept it as a note. |
| can I take a painkiller? | I can't answer health questions. Please ask the doctor. I've saved your question for the next visit. |
| chest pain | This sounds urgent: chest pain. Call 112 or 108 now… then: I've let Linda know. |
| *a voice note* | I can't listen yet. Tap the mic on your keyboard and speak… |

## The logic

The same path as the web chat ([how it works](../how-it-works.md#what-happens-to-a-message)), with one difference: **replies
are fixed sentences, never written by AI.**

- **Danger words come first**, before the database and the AI.
- **"That's wrong"** removes what that message saved, reopens the doses it marked, and keeps the original words. If the family
  was alerted, the same people hear "…says that last message was wrong. Please still check on Robert."
- **When the AI can't read a message,** it is kept, the person is told, and it is tried again after 2, 5, 15 and 30 minutes.
  After that they are asked to write it another way. Nothing ends in silence.

**Suicidal thoughts are different.** The bot answers with Tele-MANAS (14416) and the emergency numbers. Nothing is saved or
shared. It asks "Would you like me to let Linda know?" and tells her only after a yes, because a relative may not be a safe
person to tell. If the danger words miss it and the AI finds it, the text has already gone to OpenAI and its words are kept
in the database, but nothing appears in the app and nobody is told without a yes.

## What the tests promise

`tests/test_bot_messages.py`

- With the AI and the database both down, "chest pain" and "saans nahi aa rahi" still get the emergency numbers.
- With two medicines waiting, "took it" marks nothing until the person chooses.
- The same Telegram message delivered twice is saved once.
- An unreadable message always ends with a clear answer.
- Suicidal thoughts never reach the family without a yes, including in the evening summary.

## Limits

- The danger words are a demo list. A doctor must review them.
- Editing a sent Telegram message does nothing. Tap "That's wrong" and write again.
- Photos are not read here. Prescriptions are added in the web app.
