# Decisions, and why

| Decision | Why | What was turned down |
|---|---|---|
| The bot asks; people tap | Nobody keeps up daily typing | A daily form |
| Record only what a person confirmed | A guess that looks like a fact is dangerous in front of a doctor | Marking silence as "missed" |
| Clinical decisions are plain code | They can be read, tested and explained. AI output cannot | Letting the AI judge severity |
| Telegram first, WhatsApp later | Free, no company account, works from a laptop | WhatsApp needs a business account and a public address |
| The bot runs inside the backend | One program for a family to run | A separate service |
| No speech model | Every phone keyboard already has a microphone that types | Sending audio to another company |
| Start from the strip, not the prescription | The strip shows what is really taken, and its name is printed | Uploading a prescription first |
| The medicine list is loaded by each person | Its licence allows redistribution within India only | Shipping it in the repository |
| Neo4j | The useful question is a chain: which doctor, which prescription, which medicine, which symptom | Plain tables answer one-step questions as well |
| Hindi "nahi" never cancels a danger phrase | "Saans nahi aa rahi" means "can't breathe" | Treating it like English "no" |
| One record per scheduled dose | Without it, "nobody answered" cannot be told apart from "not due" | Working it out from logs |
