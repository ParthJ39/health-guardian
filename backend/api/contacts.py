"""Connecting people to the bot, and who gets the reminders."""

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from backend.bot import runner
from backend.bot.channel import Blocked, Unreachable
from backend.config import get_settings
from backend.services.care import get_care
from backend.services.contacts import Contacts

router = APIRouter()


class Person(BaseModel):
    name: str


def _patient(patient_id: str) -> dict:
    patient = get_care().store.patient(patient_id)
    if not patient:
        raise HTTPException(status_code=404, detail="Patient not found")
    return patient


@router.get("/patient/{patient_id}/contacts")
def list_contacts(patient_id: str):
    """The patient and their care circle, each with where they are in connecting.

    `state` is none, invited, pending, active, stopped or blocked. `enabled` is false when no bot token is set.
    """
    patient, contacts = _patient(patient_id), Contacts(get_care())
    have = {c["name"]: c for c in contacts.all(patient)}
    reminders_to = patient.get("reminders_to") or patient["name"]
    people = [{"name": n, "is_patient": n == patient["name"], "state": have.get(n, {}).get("state", "none"),
               "updates": have.get(n, {}).get("updates", "summary"), "off": bool(have.get(n, {}).get("off"))}
              for n in [patient["name"], *(patient.get("care_circle") or [])]]
    return {"enabled": bool(get_settings().telegram_bot_token), "reminders_to": reminders_to, "people": people}


@router.post("/patient/{patient_id}/contacts/link")
def make_link(patient_id: str, person: Person):
    """A Telegram link for one person. It works once, for 24 hours. Making a new one cancels the old one."""
    patient, channel = _patient(patient_id), runner.channel()
    if not channel:
        raise HTTPException(status_code=409, detail="The bot is not set up. Add TELEGRAM_BOT_TOKEN to .env and restart the backend.")
    try:
        channel.username()
        code, until = Contacts(get_care()).invite(patient, person.name)
        return {"link": channel.link(code), "expires": until}
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except (Unreachable, Blocked):
        raise HTTPException(status_code=502, detail="Telegram can't be reached, or the bot token is wrong.")


@router.put("/patient/{patient_id}/contacts/reminders")
def choose_who_gets_reminders(patient_id: str, person: Person):
    """Exactly one person gets the reminders: the patient, or a relative at home."""
    try:
        Contacts(get_care()).set_reminders_to(_patient(patient_id), person.name)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    return list_contacts(patient_id)


@router.post("/patient/{patient_id}/contacts/disconnect")
def disconnect(patient_id: str, person: Person):
    """Stop all messages to this person."""
    care, patient = get_care(), _patient(patient_id)
    contacts = Contacts(care)
    contact = contacts.get(care.contact_id(patient, person.name))
    if not contact:
        raise HTTPException(status_code=404, detail="Not connected")
    care.store.update("Contact", contact["id"], {"code_hash": "", "code_until": ""})
    contacts.disconnect(contact)
    return list_contacts(patient_id)
