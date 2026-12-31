# Decisions, and why

| Decision | Why | What was turned down |
|---|---|---|
| The bot asks; people tap | Nobody keeps up daily typing | A daily form |
| Record only what a person confirmed | A guess that looks like a fact is dangerous in front of a doctor | Marking silence as "missed" |
| Clinical decisions are plain code | They can be read, tested and explained. AI output cannot | Letting the AI judge severity |
| Telegram first, WhatsApp later | Free, no company account, works from a laptop | WhatsApp needs a business account and a public address |
| The bot runs inside the backend | One program for a family to run | A separate service |
| Bot replies are fixed sentences | Predictable, instant, and easy to check and translate | Letting the AI write them |
| The patient can turn any relative off | It is their health | The family deciding |
| Suicidal thoughts are shared only after a yes | A relative may not be safe to tell | Alerting automatically |
| The family alert does not copy the words | The concern is enough to act on | Forwarding the message |
| No speech model | Every phone keyboard already has a microphone that types | Sending audio to another company |
| Start from the strip, not the prescription | The strip shows what is really taken, and its name is printed | Uploading a prescription first |
| The medicine list is loaded by each person | Its licence allows redistribution within India only | Shipping it in the repository |
| A prescription photo is only a draft | The AI filled in a blurred line without marking it unclear | Saving what the AI read |
| Differences become questions | The family can't know who is right, and neither can the app | Warnings that sound like a verdict |
| Neo4j | The useful question is a chain: which doctor, which prescription, which medicine, which symptom | Plain tables answer one-step questions as well |
| Hindi "nahi" never cancels a danger phrase | "Saans nahi aa rahi" means "can't breathe" | Treating it like English "no" |
| One record per scheduled dose | Without it, "nobody answered" cannot be told apart from "not due" | Working it out from logs |
