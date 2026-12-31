"""Typing to the bot in your own words."""
import pytest

from backend.bot import texts as T
from tests.bot_world import ready
from tests.test_bot_family import family


def took(name="", action="took"):
    return [{"name": name, "action": action}]


def test_a_symptom_is_repeated_back_and_can_be_undone():
    w, robert = ready()
    w.llm.entities["symptoms"] = [{"name": "dizziness", "severity": "mild"}]
    robert.say("thoda chakkar aa raha hai")
    assert robert.last == "Saved: dizziness, mild." and robert.buttons() == [T.B_THATS_WRONG]
    robert.tap(T.B_THATS_WRONG)
    assert robert.last == T.UNDONE and w.store.entries("P1") == []
    message = w.store.find("Message")[0]
    assert message["text"] == "thoda chakkar aa raha hai" and message["state"] == "corrected"


def test_took_it_with_one_medicine_waiting():
    w, robert = ready(names=["Metformin"])
    w.tick("08:00")
    w.llm.entities["medications"] = took("dawai")
    robert.say("le li")
    assert w.status() == "taken" and "Metformin 08:00" in robert.last
    assert "Taken" not in robert.buttons(back=2)  # the reminder above is up to date


def test_took_it_with_two_waiting_asks_which():
    w, robert = ready()
    w.tick("08:00")
    w.llm.entities["medications"] = took("it")
    robert.say("took it")
    assert w.status() == ["waiting"] * 2 and robert.last == "Which one was taken?"
    robert.tap("Metformin, 08:00")
    assert w.status() == ["waiting", "taken"]
    robert.tap(T.B_THATS_WRONG)
    assert w.status() == ["waiting", "waiting"]


def test_none_of_these_marks_nothing():
    w, robert = ready()
    w.tick("08:00")
    w.llm.entities["medications"] = took("it")
    robert.say("took it")
    robert.tap("None of these")
    assert w.status() == ["waiting"] * 2


def test_an_unknown_medicine_is_a_note_never_added():
    w, robert = ready()
    w.llm.entities["medications"] = took("Crocin")
    robert.say("took crocin")
    assert "Crocin is not on the medicine list" in robert.last and len(w.store.medicines("P1")) == 2


def test_questions_are_never_answered():
    w, robert = ready()
    w.llm.entities["events"] = [{"type": "question", "description": "Can I take a painkiller?"}]
    robert.say("can I take a painkiller?")
    assert T.QUESTION in robert.last and w.store.entries("P1")[0]["type"] == "question"


def test_the_same_update_twice_is_saved_once():
    w, robert = ready()
    w.llm.entities["symptoms"] = [{"name": "cough"}]
    for _ in range(2):
        robert.say("coughing", id="9-777")
    assert len(w.store.entries("P1")) == 1


def test_undo_after_an_alert_tells_the_same_people():
    w, robert, linda = family()
    robert.say("chest pain")
    w.llm.entities["symptoms"] = [{"name": "chest pain", "severity": "severe"}]
    robert.say("chest pain hai")
    robert.tap(T.B_THATS_WRONG)
    assert linda.last == "Robert says that last message was wrong. Please still check on Robert."


@pytest.mark.parametrize("text", ["chest pain", "saans nahi aa rahi"])
def test_urgent_words_are_answered_with_everything_down(text):
    w, robert = ready()
    w.llm.fail = True

    def broken(*a, **k):
        raise ConnectionError("down")
    w.store.find = w.store.create = broken
    robert.say(text)
    assert "112 or 108" in robert.texts[-2] and robert.last == T.NOT_SAVED


def test_the_reading_can_raise_the_level():
    w, robert, linda = family()
    w.llm.entities["events"] = [{"type": "safety_incident", "description": "Left the gas on"}]
    robert.say("the stove was on all night")
    assert any("something unsafe at home" in t for t in linda.texts) and "I've let Linda know." in robert.texts


def test_unread_messages_are_retried_then_the_sender_is_told():
    w, robert = ready()
    w.llm.fail = True
    robert.say("feeling odd today")
    assert robert.last == T.UNREAD
    w.run_until("07:04")
    w.llm.fail = False
    w.llm.entities["symptoms"] = [{"name": "tiredness"}]
    w.run_until("07:12")
    assert robert.last.startswith("About your message “feeling odd today”") and "Saved: tiredness" in robert.last
    assert [e["kind"] for e in w.store.entries("P1")] == ["Symptom"]


def test_a_message_that_can_never_be_read_ends_with_a_clear_answer():
    w, robert = ready(names=[])
    w.llm.fail = True
    robert.say("feeling odd today")
    n = len(robert.messages)
    w.run_until("12:00", step=2)
    assert len(robert.messages) == n + 1 and "could not read this message" in robert.last


def test_a_message_kept_just_before_a_stop_is_read_after_it():
    w, robert = ready()
    w.care.keep_message("P1", "coughing", "Robert Johnson", "telegram", "9-55")
    w.llm.entities["symptoms"] = [{"name": "cough"}]
    w.start()
    w.run_until("07:05")
    assert "Saved: cough" in robert.last


# ---------- suicidal thoughts ----------

def test_suicidal_thoughts_are_shared_only_after_a_yes():
    w, robert, linda = family()
    n = len(linda.messages)
    robert.say("I don't want to live anymore")
    assert "14416" in robert.texts[-2] and "not shared this with anyone" in robert.last
    w.run_until("22:00", step=5)
    assert not any("suicide" in t for t in linda.texts) and not w.store.find("Message") and len(linda.messages) == n + 1  # the summary
    back = next(i for i in range(1, 9) if "Would you like me" in robert.messages[-i]["text"])
    robert.tap("Yes, let them know", back=back)
    assert "Please call them now" in linda.last and any("I've let Linda know." in t for t in robert.texts)


def test_no_means_no():
    w, robert, linda = family()
    robert.say("mar jana chahta hu")
    robert.tap("No")
    assert "14416" in robert.last and not any("suicide" in t for t in linda.texts)


def test_found_only_by_the_reading_is_private_too():
    w, robert, linda = family()
    w.llm.entities["symptoms"] = [{"name": "suicidal thoughts", "severity": "severe"}]
    robert.say("everything feels pointless")
    assert "14416" in robert.texts[-2] and not w.store.entries("P1") and not any("suicid" in t for t in linda.texts)
    w.run_until("09:00")
    assert not any("suicid" in t for t in linda.texts)


# ---------- not text ----------

def test_voice_and_photos():
    w, robert = ready()
    robert.say("", "voice")
    assert robert.last == "I can't listen yet. Tap the mic on your keyboard and speak. If this is urgent, call 112 or 108."
    robert.say("", "other")
    assert robert.last == T.ONLY_TEXT


def test_somethings_bothering_me():
    w, robert = ready(names=["Metformin"])
    w.tick("08:00")
    robert.tap("Taken")
    robert.tap(T.B_BOTHERING)
    assert robert.last == T.BOTHERING


def test_the_bot_never_advises():
    """No fixed sentence tells anyone to change, stop or add a medicine, or says 'missed' as a fact."""
    import re
    words = " ".join(v for k, v in vars(T).items() if isinstance(v, str) and k.isupper())
    assert not re.search(r"\b(you should take|stop taking your|increase|reduce|missed)\b", words)
