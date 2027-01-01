"""One path for every message, whether it comes from the web chat or the bot.

    1. danger words      plain rules, needs neither AI nor database
    2. keep the message  exactly as it was said
    3. read it           AI turns words into symptoms, medicines and events
    4. triage            plain rules on what was read; can only raise the level
    5. save the entries  each linked to the original message
    6. reply             web: AI-written. Bot: fixed sentences (backend/bot)
"""

import asyncio
import logging
from typing import Any, Callable, Dict, List, Optional

from backend.agents.prompts.system_prompts import GUARDIAN_SYSTEM_INSTRUCTION
from backend.agents.tools.alert_checker import get_alert_checker
from backend.config import get_settings
from backend.core import doses as D
from backend.core.clock import local_day
from backend.core.danger import RANK, check_text, urgent_reply, worse, worst

logger = logging.getLogger(__name__)

NOT_SAVED = "Your message was not saved, because the health record can't be reached right now. Please try again in a few minutes."
UNREAD = "I've kept your message but couldn't read it. Please try again, or mark it on the Today screen."
SAVED_NO_REPLY = "Your entry is saved, but I couldn't write a reply just now."

SOMEONE_ELSE = "Part of this sounds like someone else's medicine, so I didn't mark that. If I'm wrong, please mark the dose yourself."

KNOWN_EVENTS = {"doctor_visit", "measurement", "note", "question", "safety_incident"}


class GuardianAgent:
    def __init__(self, care=None, llm=None, side_effects: Optional[Callable[[str], List[str]]] = None):
        if care is None:
            from backend.services.care import get_care
            care = get_care()
        if llm is None:
            from backend.services.llm_service import get_llm_service
            llm = get_llm_service()
        if side_effects is None:
            from backend.services.neo4j_service import get_neo4j_service
            side_effects = get_neo4j_service().get_side_effects
        self.care, self.llm, self.side_effects = care, llm, side_effects
        self.alert_checker = get_alert_checker()
        # Set when the bot runs: (patient_id, by, level, concern, message_id) -> what to tell the sender
        self.alert_family: Optional[Callable[[str, str, str, str, str], str]] = None

    # ---------- steps 2 to 5 ----------

    async def record(self, text: str, patient_id: str, by: str = "", channel: str = "web", external_id: str = "") -> Dict[str, Any]:
        """Keep, read and save one message. Never raises: the status says what happened.

        status: saved | unread (kept, but not understood) | not_saved | duplicate
        """
        danger = worst(check_text(text))
        level = danger.level if danger else "low"
        try:
            message = await asyncio.to_thread(self.care.keep_message, patient_id, text, by, channel, external_id)
        except Exception:
            logger.exception("Could not keep a message")
            return self._outcome("not_saved", level, danger)
        if message is None:
            return self._outcome("duplicate", level, danger)
        return await self.read(message)

    async def read(self, message: Dict, retry: bool = False) -> Dict[str, Any]:
        """Steps 3 to 5 for a kept message. Also used to try an unread one again."""
        text = message["text"]
        danger = worst(check_text(text))
        level = danger.level if danger else "low"
        told = ""
        if danger and danger.category != "suicide":
            told = await self._alert(message, danger.level, danger.concern)  # before the AI: it may be slow or down
        try:
            entities = await self.llm.extract_entities(text)
        except Exception as e:
            logger.error(f"Could not read a message: {type(e).__name__}")
            try:
                await asyncio.to_thread(self._mark_unread, message)
            except Exception:
                logger.exception("Could not mark a message as unread")
            return self._outcome("unread", level, danger, message=message, told=told)
        private = self._private(message, entities)
        if private:
            await asyncio.to_thread(self.care.store.update, "Message", message["id"], {"state": "private"})
            return self._outcome("private", private.level, private, message=message)
        try:
            out = await asyncio.to_thread(self._save, message, entities, level, danger)
        except Exception:
            logger.exception("Could not save the entries of a message")
            try:
                await asyncio.to_thread(self._mark_unread, message)
            except Exception:
                return self._outcome("not_saved", level, danger, message=message, told=told)
            return self._outcome("unread", level, danger, message=message, told=told)
        # The AI's reading can raise the level, never lower it.
        if out["level"] in ("high", "critical") and (not danger or out["level"] != danger.level) and out["concern"]:
            told = await self._alert(message, out["level"], out["concern"]) or told
        out["told"] = told
        return out

    async def _alert(self, message: Dict, level: str, concern: str) -> str:
        if not self.alert_family:
            return ""
        try:
            return await asyncio.to_thread(self.alert_family, message["patient_id"], message["by"], level, concern, message["id"])
        except Exception:
            logger.exception("Could not alert the family")
            return "I could not tell your family. Please call someone who can be with you."

    @staticmethod
    def _private(message: Dict, entities: Dict):
        """Suicidal thoughts told to the bot are shared with the family only after a yes, so nothing is logged."""
        if message.get("channel") != "telegram":
            return None
        words = [s["name"] for s in entities.get("symptoms") or []] + [e["description"] for e in entities.get("events") or []]
        return next((hit for w in words for hit in check_text(w) if hit.category == "suicide"), None)

    def _outcome(self, status: str, level: str, danger, message: Optional[Dict] = None, **more) -> Dict[str, Any]:
        return {"status": status, "level": level, "danger": danger, "message": message, "entities": {}, "logged": [], "saved": [],
                "unclear": [], "unknown": [], "questions": [], "others": [], "alerts": [], "side_effects": [], "medications": [], "conditions": [],
                "concern": "", "told": "", **more}

    def _mark_unread(self, message: Dict) -> None:
        """Kept, and tried again later by the bot. Counting the try comes first, so trying ends one day."""
        self.care.store.update("Message", message["id"], {
            "state": "unread", "attempts": message.get("attempts", 0) + 1, "tried_at": D.to_utc_text(self.care.now())})
        self.care.clear_entries(message)
        patient = self.care.store.patient(message["patient_id"]) or {"id": message["patient_id"]}
        self.care.log_event(patient, "unread_message", message["text"], message["by"], message_id=message["id"],
                            entry_id=f"unread:{message['id']}", at=D.from_text(message["at"]))

    def _save(self, message: Dict, entities: Dict, level: str, danger) -> Dict[str, Any]:
        care, by, mid, text = self.care, message["by"], message["id"], message["text"]
        patient = care.store.patient(message["patient_id"])
        if not patient:
            raise LookupError("No such patient")
        meds = care.store.medicines(patient["id"])
        said_at = D.from_text(message["at"])
        out = self._outcome("saved", level, danger, message=message, entities=entities)
        care.clear_entries(message)

        def saved(kind: str, words: str):
            out["logged"].append(f"{kind}: {words}")
            out["saved"].append(words)

        for symptom in entities.get("symptoms") or []:
            alert = self.alert_checker.execute(symptom=symptom["name"], severity=symptom.get("severity"), context={})
            out["alerts"].append(alert)
            if RANK[alert["alert_level"]] > RANK[out["level"]] and not any(
                    h.category == "suicide" for h in check_text(symptom["name"])):
                out["concern"] = symptom["name"].lower()
            out["level"] = worse(out["level"], alert["alert_level"])
            for med in meds:
                if any(symptom["name"].lower() in effect.lower() for effect in self.side_effects(med["name"])):
                    out["side_effects"].append({"medication": med["name"], "symptom": symptom["name"], "known_side_effect": True})
            care.log_symptom(patient, symptom, text, by, mid, said_at)
            details = ", ".join(x for x in (symptom["name"], symptom.get("severity"), symptom.get("context")) if x)
            saved("symptom", details)

        for medicine in entities.get("medications") or []:
            self._save_medicine(patient, meds, medicine, by, mid, message["channel"], out, saved, said_at)

        for event in entities.get("events") or []:
            kind = event["type"] if event["type"] in KNOWN_EVENTS else "note"
            severity = "high" if kind == "safety_incident" else "low"
            if RANK[severity] > RANK[out["level"]]:
                out["concern"] = "something unsafe at home"
            out["level"] = worse(out["level"], severity)
            care.log_event(patient, kind, event["description"], by, severity, message_id=mid, at=said_at)
            if kind == "question":
                out["questions"].append(event["description"])
            saved({"measurement": "reading", "doctor_visit": "visit"}.get(kind, kind.replace("_", " ")), event["description"])

        nothing = not (out["logged"] or out["unclear"] or out["unknown"])
        if nothing and len(text.split()) >= 3 and not text.strip().endswith("?"):
            care.log_event(patient, "note", text, by, message_id=mid, at=said_at)
            saved("note", text)

        care.store.update("Message", mid, {"state": "read"})
        out["medications"] = [{k: m.get(k) for k in ("name", "dosage", "frequency", "purpose", "time_schedule", "prescribing_doctor")} for m in meds]
        out["conditions"] = self._conditions(patient["id"])
        return out

    def _save_medicine(self, patient, meds, medicine, by, mid, channel, out, saved, said_at) -> None:
        care, name, action, when = self.care, medicine.get("name") or "", medicine.get("action"), medicine.get("when") or "today"
        today = local_day(care.now(), care.tz(patient))
        if not D.about_patient(patient, by, medicine.get("person") or "not_said"):
            out["others"].append(name)
            return
        if action in ("took", "missed", "forgot") and when != "other":
            status = D.TAKEN if action == "took" else D.SKIPPED
            matches = care.match(patient, name, said_at, when == "yesterday", mid)
            still_open = [d for d in matches if d["status"] in D.UNANSWERED]
            if len(matches) == 1 and (still_open or matches[0]["status"] == status):
                dose = care.set_status(matches[0]["id"], status, by, channel, mid, said_at)
                saved("medication event", f"{dose['label']} {dose['time']}{D.day_words(dose['date'], today)}" + ("" if status == D.TAKEN else " skipped"))
                return
            if len(matches) > 1 and still_open:
                days = [D.day_words(d["date"], today) for d in still_open]
                out["unclear"].append({"said": name, "status": status, "times": [d["time"] for d in still_open], "dose_ids": [d["id"] for d in still_open],
                                       "labels": [d["label"] for d in still_open], "days": days})
                if channel == "telegram" or not any(days):
                    return  # the person can choose: buttons in the bot, the Today screen in the web app
        known = next((m for m in meds if D.same_medicine(name, m)), None)
        if not known:
            if not D.is_generic(name):
                care.log_event(patient, "note", f"Mentioned {name}, which is not on the medicine list", by, message_id=mid, at=said_at)
                out["unknown"].append(name)
            return
        if action == "took" and known.get("repeat") == "as_needed" and when == "today":
            care.log_event(patient, "medication_taken", f"Took {D.label(known)}", by, metadata={"medication": known["name"]}, message_id=mid, at=said_at)
            saved("medication event", D.label(known))
            return
        words = {"took": "Said they took", "missed": "Said they missed", "forgot": "Said they forgot"}.get(action, "Mentioned")
        day = {"yesterday": " yesterday", "other": " on another day"}.get(when, "") if words != "Mentioned" else ""
        care.log_event(patient, "medication_mentioned", f"{words} {D.label(known)}{day}", by, metadata={"medication": known["name"]}, message_id=mid, at=said_at)
        saved("note", f"{words.lower()} {D.label(known)}{day}")

    def _conditions(self, patient_id: str) -> List[Dict]:
        neo4j = getattr(self.care.store, "neo4j", None)
        patient = neo4j.get_patient(patient_id) if neo4j else None
        return (patient or {}).get("conditions", [])

    # ---------- web chat ----------

    async def process_message_stream(self, user_message: str, patient_id: str, chat_history: Optional[list] = None, logged_by: str = ""):
        """Yields {"type": urgent | notice | metadata | content, "data": ...}. Urgent advice always comes first."""
        numbers = get_settings().emergency_numbers
        danger = worst(check_text(user_message))
        if danger:
            yield {"type": "urgent", "data": {"level": danger.level, "category": danger.category, "text": urgent_reply(danger, numbers)}}

        out = await self.record(user_message, patient_id, logged_by)
        if not danger and out["status"] == "saved" and out["level"] in ("high", "critical"):
            alert = max(out["alerts"] or [{"alert_level": out["level"]}], key=lambda a: a["alert_level"] == out["level"])
            text = alert.get("recommendation") or f"Please contact your doctor today. If anyone is in danger, call {numbers}."
            yield {"type": "urgent", "data": {"level": out["level"], "category": "medical", "text": text}}

        if out["told"]:
            yield {"type": "notice", "data": {"text": out["told"]}}

        yield {"type": "metadata", "data": {
            "status": out["status"], "logged": out["logged"], "unclear": out["unclear"], "unknown": out["unknown"], "entities": out["entities"],
            "message_id": (out["message"] or {}).get("id"),
            "context": {"medication_count": len(out["medications"]), "potential_side_effects": out["side_effects"],
                        "alerts": out["alerts"], "highest_alert": out["level"]},
        }}
        if out["status"] == "not_saved":
            yield {"type": "content", "data": NOT_SAVED}
            return
        if out["status"] == "unread":
            yield {"type": "content", "data": UNREAD}
            return
        for item in out["unclear"]:
            doses = ", ".join(f"{time}{day}" for time, day in zip(item["times"], item["days"]))
            then = "I kept a note instead." if any(item["days"]) else "Please mark the right one on the Today screen."
            yield {"type": "notice", "data": {"text": f"I didn't mark {item['said'] or 'the medicines'}: I can't tell which dose you mean ({doses}). {then}"}}
        if out["others"]:
            yield {"type": "notice", "data": {"text": SOMEONE_ELSE}}
        for name in out["unknown"]:
            yield {"type": "notice", "data": {"text": f"{name} is not on the medicine list, so I saved this as a note."}}
        if danger and danger.category == "suicide":
            return  # the fixed reply stands alone

        context = {"current_medications": out["medications"], "conditions": out["conditions"], "potential_side_effects": out["side_effects"],
                   "alerts": out["alerts"], "saved_from_this_message": out["logged"], "not_marked_because_unclear": out["unclear"]}
        wrote = False
        try:
            async for chunk in self.llm.generate_response_stream(
                    user_message=user_message, context=context, system_instruction=GUARDIAN_SYSTEM_INSTRUCTION, chat_history=chat_history or []):
                wrote = True
                yield {"type": "content", "data": chunk}
        except Exception as e:
            logger.error(f"Could not write a reply: {type(e).__name__}")
            if not wrote:
                yield {"type": "content", "data": SAVED_NO_REPLY if out["logged"] else UNREAD}

    async def process_message(self, user_message: str, patient_id: str, chat_history: Optional[list] = None, logged_by: str = "") -> Dict[str, Any]:
        """The same path in one piece, for callers that cannot stream."""
        result: Dict[str, Any] = {"message": ""}
        async for part in self.process_message_stream(user_message, patient_id, chat_history, logged_by):
            if part["type"] == "metadata":
                result.update(part["data"])
            elif part["type"] == "content":
                result["message"] += part["data"]
            else:
                result["message"] += part["data"]["text"] + "\n\n"
        return result


_guardian_agent: Optional[GuardianAgent] = None


def get_guardian_agent() -> GuardianAgent:
    global _guardian_agent
    if _guardian_agent is None:
        _guardian_agent = GuardianAgent()
    return _guardian_agent
