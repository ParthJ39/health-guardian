"""Every sentence the bot says, in one place, so it can be checked and translated. None is written by AI."""

from datetime import date
from typing import Dict, List

from backend.core import doses as D
from backend.core.clock import from_text, hhmm

MARK = {D.TAKEN: "✓", D.SKIPPED: "–", D.NOT_SURE: "?", D.NO_REPLY: "○", D.NOT_ASKED: "○", D.WAITING: "○"}
WORD = {D.TAKEN: "taken", D.SKIPPED: "skipped", D.NOT_SURE: "not sure", D.NO_REPLY: "no reply", D.NOT_ASKED: "not asked", D.WAITING: "not answered yet"}

B_ALL, B_SOME, B_LATER, B_SKIP, B_TAKEN, B_SKIPPED, B_NOT_SURE = (
    "Taken all", "Some of them", "Later", "Skipping", "Taken", "Skipped", "Not sure")
B_DONE, B_CHANGE, B_BACK, B_TAKEN_NOW = "Done", "Change", "Back", "Taken now"
B_AGREE, B_DISAGREE, B_RIGHT, B_WRONG = "I agree", "No thanks", "Yes, that's right", "Something's wrong"
B_YES, B_NO = "Yes, let them know", "No"
B_THATS_WRONG, B_BOTHERING, B_ALL_OF_THEM, B_NONE = "That's wrong", "Something's bothering me", "All of them", "None of these"

NOT_SURE_ADVICE = "Please check with your doctor or pharmacist before taking another."
TOO_LATE = "This is more than a day old, so it can't be changed here. The family can change it in the app."
OLD_BUTTON = "That button is from an older message."
ASKED_AGAIN = "I've asked again below."


def first(name: str) -> str:
    return (name or "").split(" ")[0] or "Someone"


def join(items: List[str]) -> str:
    return items[0] if len(items) == 1 else f"{', '.join(items[:-1])} and {items[-1]}" if items else ""


def part_of_day(time: str) -> str:
    h = int(time[:2])
    return "morning" if h < 12 else "afternoon" if h < 17 else "evening" if h < 21 else "night"


def day_words(day: str) -> str:
    return date.fromisoformat(day).strftime("%-d %B")


def medicine_line(dose: Dict, food: str = "") -> str:
    extra = {"before": ", before food", "after": ", after food", "with": ", with food"}.get(food, "")
    return f"• {' '.join(x for x in (dose['label'], dose.get('dosage')) if x)}{extra}"


# ---------- connecting ----------

def welcome(contact: Dict, patient: Dict, gets_reminders: bool, family: List[str]) -> str:
    who, me = first(patient["name"]), contact["name"] == patient["name"]
    lines = [f"Hello {first(contact['name'])}. This is Health Guardian{'' if me else f', for {who}'}."]
    if gets_reminders:
        lines.append(f"I'll remind you when {'your' if me else who + chr(8217) + 's'} medicines are due. You answer with one tap.")
    else:
        lines.append(f"I'll tell you how {who}'s day went, and let you know at once if something sounds serious.")
    lines.append(
        "Before you say yes:\n"
        "• I save your answers and the messages you write.\n"
        f"• {'Your family' if me else who + chr(8217) + 's family'}"
        f"{' (' + join(family) + ')' if family else ''} can see them in the app.\n"
        "• Messages pass through Telegram, and OpenAI reads what you write to pick out symptoms and medicines.\n"
        "• I am not an emergency service and I never give medical advice.\n"
        "• Send /stop at any time to disconnect.")
    if me:
        lines.append("Send /family to see who is told what, and to turn anyone's updates off.")
    return "\n\n".join(lines)


CONNECTED_REMINDERS = "Thank you. First I'll show you the medicine list to check, in a moment."
CONNECTED_NO_MEDICINES = "Thank you, you're connected. No medicines are on the list yet. When some are added, I'll ask you to check them first."
CONNECTED_FAMILY = "Thank you, you're connected."
DECLINED = "No problem. Nothing was saved. You can open the link again if you change your mind; ask your family for a new one."
STOPPED = "You're disconnected, and I won't message you again. Your family can send you a new link any time."
STRANGER = "Hello. This is a private family bot, so I can't help here. If this is an emergency, call {numbers}."
BAD_LINK = "This link has expired or was already used. Ask your family for a new one."
ALREADY_CONNECTED = "This Telegram account is already connected. Send /stop first if you want to use it for someone else."
PLEASE_AGREE = "Please read the message above and tap “I agree” first. Nothing is saved until you do."


def help_text(gets_reminders: bool, is_patient: bool) -> str:
    lines = ["You can write to me in your own words, in English or Hindi, for example “feeling dizzy after lunch”. "
             "To speak instead, tap the mic on your keyboard."]
    if gets_reminders:
        lines.append("When medicines are due, I'll send a message with buttons.")
    lines.append("/family: who is told what" if is_patient else "/settings: which updates you get")
    lines.append("/stop: disconnect")
    return "\n".join(lines)


# ---------- checking the medicine list ----------

def confirm_list(patient: Dict, contact: Dict, items: List[Dict]) -> str:
    """items: {label, words, was (old schedule or ''), by}"""
    whose = "your" if contact["name"] == patient["name"] else f"{first(patient['name'])}'s"
    by = join(sorted({first(i["by"]) for i in items if i["by"] and i["by"] != contact["name"]})) or "Your family"
    lines = []
    for i in items:
        lines.append(f"• {i['label']}: {i['words']}" + (f"\n   (now: {i['was']})" if i["was"] else ""))
    changed = all(i["was"] for i in items)
    return (f"{by} {'changed' if changed else 'added'} {whose} medicines:\n\n" + "\n".join(lines) +
            "\n\nPlease check them against the strips. Is this right?" +
            ("" if changed else " Reminders start after you say yes."))


CONFIRM_WHICH = "Which ones are wrong? Tap them, then Done."
CONFIRMED = "Thank you. {names}: confirmed. I'll remind you when they are due."
DISPUTED = "I won't remind you about {names} until your family has checked. Please tell them what is wrong."
DISPUTED_CHANGE = "I'll keep to the old times for {names} until your family has checked."


# ---------- reminders ----------

def reminder(patient: Dict, contact: Dict, doses: List[Dict], food: Dict[str, str], again: str = "") -> str:
    """again: "" the first time, "again" after no answer, "later" when they asked for it."""
    time, me = doses[0]["time"], contact["name"] == patient["name"]
    whose = "your" if me else f"{first(patient['name'])}'s"
    if again:
        opening = "Here is the reminder you asked for." if again == "later" else "Just checking again."
    else:
        opening = f"Good {'evening' if part_of_day(time) == 'night' else part_of_day(time)}, {first(contact['name'])}."
    return f"{opening} {whose.capitalize() if me else whose} {time} medicines:\n" + "\n".join(
        medicine_line(d, food.get(d["medicine"], "")) for d in doses)


def answered(doses: List[Dict], tz: str, next_time: str = "") -> str:
    lines = [f"{doses[0]['time']} medicines"]
    for d in doses:
        line = f"{MARK[d['status']]} {d['label']}: {WORD[d['status']]}"
        if d.get("answered_at"):
            line += f" ({hhmm(from_text(d['answered_at']), tz)})"
        elif d["status"] == D.WAITING and d.get("laters") and d.get("next_at"):
            line = f"○ {d['label']}: I'll ask again at {hhmm(from_text(d['next_at']), tz)}"
        lines.append(line)
    text = "\n".join(lines)
    if any(d["status"] == D.NOT_SURE for d in doses):
        text += f"\n\nNoted. {NOT_SURE_ADVICE}"
    if next_time:
        text += f"\n\nNext reminder at {next_time}."
    return text


def pick(doses: List[Dict]) -> str:
    return f"{doses[0]['time']} medicines. Which ones were taken? Tap them, then Done."


def about_one(dose: Dict) -> str:
    return f"And {dose['label']}?"


CHANGE_WHICH = "Which one do you want to change?"


# ---------- family ----------

def no_reply(patient: Dict, doses: List[Dict]) -> str:
    return (f"No reply yet about {first(patient['name'])}'s {doses[0]['time']} medicines ({join([d['label'] for d in doses])}). "
            "This doesn't mean they were missed.")


def follow_up(patient: Dict, doses: List[Dict]) -> str:
    what = join([f"{d['label']} {WORD[d['status']]}" for d in doses])
    return f"Update on {first(patient['name'])}'s {doses[0]['time']} medicines: {what}, says {join(sorted({first(d['by']) for d in doses}))}."


def trouble(patient: Dict, contact: Dict) -> str:
    return (f"Reminders for {first(patient['name'])}'s medicines are not reaching {first(contact['name'])}, "
            "so nobody has been asked. Please call or check in person, then look at the About page in the app.")


def family_alert(patient: Dict, by: str, concern: str, level: str) -> str:
    who, sender = first(patient["name"]), first(by)
    said = f"{who} mentioned {concern}." if by == patient["name"] else f"{sender} reported {concern} for {who}."
    return f"{said} Please call {'them' if by == patient['name'] else sender} {'now' if level == 'critical' else 'today'}."


def alert_withdrawn(patient: Dict, by: str) -> str:
    return f"{first(by)} says that last message was wrong. Please still check on {first(patient['name'])}."


def told(names: List[str]) -> str:
    return f"I've let {join([first(n) for n in names])} know."


def knew(names: List[str]) -> str:
    return f"{join([first(n) for n in names])} already heard about this from me today."


def trying(names: List[str]) -> str:
    return f"I'm trying to reach {join([first(n) for n in names])}, but the message has not gone through yet. Please call someone yourself."


NOBODY = "Nobody in the family is connected to get alerts from me. Please call someone who can be with you."
ALERT_FAILED = "I could not reach {name}. Please call someone who can be with you."

SETTINGS = {"summary": "Evening summary", "hour": "Summary, and tell me when a reminder goes unanswered", "none": "Urgent messages only"}


def disputed(patient: Dict, by: str, names: List[str]) -> str:
    return f"{first(by)} says this is not right on {first(patient['name'])}'s medicine list: {join(names)}. Please check it with them, then edit it in the app."


def settings_question(patient: Dict, now: str) -> str:
    return f"Which updates about {first(patient['name'])} do you want? Now: {SETTINGS[now]}.\nUrgent messages always come, unless {first(patient['name'])} turns your updates off."


def family_list(contacts: List[Dict]) -> str:
    if not contacts:
        return "Nobody else is connected yet."
    lines = [f"• {c['name']}: {'turned off by you' if c.get('off') else SETTINGS[c.get('updates') or 'summary'].lower()}" for c in contacts]
    return "Who hears about you from me:\n" + "\n".join(lines) + "\n\nEveryone in the family can also open the app and see the record."


# ---------- typed messages ----------

VOICE = "I can't listen yet. Tap the mic on your keyboard and speak. If this is urgent, call {numbers}."
ONLY_TEXT = "I can only read text for now. Prescription photos can be added in the app."
NOT_SAVED = "Sorry, I could not save that. Please try again in a few minutes."
UNREAD = "I've kept your message, but couldn't read it just now. I'll try again and tell you."
UNREADABLE = "I still could not read this message, so nothing was filled in from it:\n“{text}”\nPlease write it another way."
QUESTION = "I can't answer health questions. Please ask the doctor. I've saved your question for the next visit."
SOMEONE_ELSE = "Part of this sounds like someone else's medicine, so I didn't mark that."
NOTE = "Thank you. I've kept that."
UNDONE = "Removed. Please tell me again what happened."
ALREADY_UNDONE = "That was already removed."
BOTHERING = "Tell me in your own words. You can tap the mic on your keyboard and speak."
CONSENT = "Would you like me to let {names} know?"
CONSENT_NO = "All right, I won't. Please do talk to someone: Tele-MANAS, 14416, is free, day and night."
CONSENT_NOBODY = "Please also reach out to someone you trust."
PRIVATE = "I have not shared this with anyone."


def saved(items: List[str]) -> str:
    return "Saved: " + "; ".join(items) + "."


def unknown(names: List[str]) -> str:
    return f"{join(names)} {'is' if len(names) == 1 else 'are'} not on the medicine list, so I kept it as a note."


def which(status: str) -> str:
    return "Which one was taken?" if status == D.TAKEN else "Which one was not taken?"


def dose_button(dose: Dict, today: str) -> str:
    return f"{dose['label']}, {dose['time']}{D.day_words(dose['date'], today)}"


PICK_FIRST = "Tap the wrong ones first."
RETRIED = "About your message “{text}”:\n"
