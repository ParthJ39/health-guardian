"""Connecting a phone, confirming the list, and one reminder from start to finish."""
import json

import pytest

from backend.bot import texts as T
from tests.bot_world import Phone, World, ready


# ---------- connecting ----------

def test_the_link_explains_first_and_works_once():
    w = World()
    w.store.has_medicine()
    code, _ = w.bot.contacts.invite(w.patient, "Robert Johnson")
    phone = Phone(w, "R")
    phone.say(code, "start")
    for must in ("Telegram", "OpenAI", "not an emergency service", "/stop", "Linda and Kevin", "/family"):
        assert must in phone.last
    assert w.store.find("Contact")[0]["state"] == "pending"
    phone.say("hello")  # nothing is accepted before "I agree"
    assert phone.last == T.PLEASE_AGREE and not w.store.find("Message")
    Phone(w, "X").say(code, "start")
    assert Phone(w, "X").last == T.BAD_LINK
    phone.tap("I agree", back=2)
    assert w.store.find("Contact")[0]["state"] == "active"


def test_an_old_link_and_the_wrong_person():
    w = World()
    code, _ = w.bot.contacts.invite(w.patient, "Linda")
    w.clock.forward(hours=25)
    phone = Phone(w, "L")
    phone.say(code, "start")
    assert phone.last == T.BAD_LINK
    with pytest.raises(ValueError):
        w.bot.contacts.invite(w.patient, "Somebody Else")
    assert code not in json.dumps(w.store.find("Contact"))  # only a hash is stored


def test_strangers_get_one_reply_and_nothing_is_saved():
    w = World()
    x = Phone(w, "X")
    x.say("hello")
    x.say("hello again")
    x.say("", "voice")
    assert len(x.messages) == 1 and "112" in x.last and not w.store.find("Message") and not w.store.find("Contact")


def test_declining_and_stopping():
    w = World()
    x = w.connect("Linda", "L", agree=False)
    x.tap("No thanks")
    assert w.store.find("Contact")[0]["state"] == "stopped"
    w, robert = ready()
    robert.say("/stop")
    w.run_until("09:30")
    assert robert.last == T.STOPPED and w.status() == ["not_asked", "not_asked"]


def test_one_account_belongs_to_one_person():
    w = World()
    w.connect("Linda", "L")
    code, _ = w.bot.contacts.invite(w.patient, "Kevin")
    phone = Phone(w, "L")
    phone.say(code, "start")
    assert phone.last == T.ALREADY_CONNECTED


# ---------- checking the medicine list ----------

def test_nothing_is_asked_before_the_list_is_confirmed():
    w = World()
    w.store.has_medicine(name="Metformin", added_by="Linda")
    robert = w.connect("Robert Johnson", "R")
    w.tick()
    assert "Linda added your medicines" in robert.last and "Metformin: 500mg, every day at 08:00" in robert.last
    w.run_until("09:05")
    assert w.status() == "not_asked" and len(robert.messages) == 3
    robert.tap("Yes, that's right")
    w.run_until("2027-01-01T08:00:00+05:30")
    assert "Your 08:00 medicines" in robert.last


def test_a_wrong_medicine_is_not_reminded_but_the_others_are():
    w = World()
    for n in ("Metformin", "Amlodipine"):
        w.store.has_medicine(name=n)
    robert = w.connect("Robert Johnson", "R")
    w.tick()
    robert.tap("Something's wrong")
    assert robert.tap("Done") == T.PICK_FIRST
    robert.tap("Amlodipine")
    robert.tap("Done")
    assert "Metformin: confirmed" in robert.last and "won't remind you about Amlodipine" in robert.last
    w.tick("08:00")
    assert "Metformin" in robert.last and "Amlodipine" not in robert.last


def test_a_yes_covers_only_what_was_shown():
    """Linda edits the dose while the question is on Robert's screen."""
    w = World()
    w.store.has_medicine(name="Metformin")
    robert = w.connect("Robert Johnson", "R")
    w.tick()
    w.clock.forward(minutes=1)
    w.care.change_medicine(w.patient, "Metformin", {"dosage": "850mg"}, "Linda")
    robert.tap("Yes, that's right")
    assert w.store.medicines("P1")[0]["confirm"] == "pending"
    w.tick(minutes=2)
    assert "850mg" in robert.last
    robert.tap("Yes, that's right")
    assert w.store.medicines("P1")[0]["confirm"] == "yes"


def test_a_schedule_change_keeps_the_old_time_until_the_yes():
    w, robert = ready(names=["Metformin"])
    w.care.change_medicine(w.patient, "Metformin", {"time_schedule": ["09:00"]}, "Linda")
    w.tick(minutes=61)  # 08:01
    assert w.status("08:00") == "waiting"
    ask, change = robert.texts[-2:]
    if "changed" in ask:
        ask, change = change, ask
    assert "08:00 medicines" in ask and "every day at 09:00" in change and "now: 500mg, every day at 08:00" in change


def test_no_list_questions_at_night():
    w, robert = ready()
    w.tick("22:00")
    w.care.add_medicine(w.patient, {"name": "Dolo", "dosage": "650 mg", "time_schedule": ["14:00"]}, "Linda")
    before = len(robert.messages)
    w.tick(minutes=5)
    assert len(robert.messages) == before
    w.tick("2027-01-01T08:00:00+05:30")
    assert any("Dolo" in t for t in robert.texts[before:])


# ---------- one reminder ----------

def test_taken_all():
    w, robert = ready()
    w.tick("08:00")
    assert robert.last.startswith("Good morning, Robert. Your 08:00 medicines:") and robert.buttons() == ["Taken all", "Some of them", "Later", "Skipping"]
    robert.tap("Taken all")
    assert w.status() == ["taken", "taken"] and "✓ Metformin: taken (08:00)" in robert.last
    assert [e["logged_by"] for e in w.store.entries("P1")] == ["Robert Johnson"] * 2


def test_some_of_them_asks_about_each_one_left():
    w, robert = ready(names=("Amlodipine", "Metformin", "Thyronorm"))
    w.tick("08:00")
    robert.tap("Some of them")
    robert.tap("Amlodipine")
    robert.tap("Metformin")
    robert.tap("Metformin")  # a wrong tick, taken back
    assert w.status() == ["waiting"] * 3  # ticking is not an answer yet
    robert.tap("Done")
    assert w.status() == ["taken", "waiting", "waiting"] and "Metformin" in robert.last
    robert.tap("Not sure")
    assert "Thyronorm" in robert.last
    robert.tap("Skipped")
    assert w.status() == ["taken", "not_sure", "skipped"]
    assert T.NOT_SURE_ADVICE in robert.last


def test_later_twice_then_it_is_gone():
    w, robert = ready(names=["Metformin"])
    w.tick("08:00")
    for again in ("08:30", "09:00"):
        robert.tap("Later")
        assert f"ask again at {again}" in robert.last
        n = len(robert.messages)
        w.run_until(again)
        assert len(robert.messages) == n + 1 and "reminder you asked for" in robert.last
        assert robert.messages[-2]["buttons"] == []
    assert "Later" not in robert.buttons()
    robert.tap("Taken")
    assert w.status() == "taken"


def test_no_answer_asks_once_more_then_no_reply_and_a_late_answer_counts():
    w, robert = ready(names=["Metformin"])
    start = len(robert.messages)
    w.run_until("08:59")
    assert len(robert.messages) == start + 2 and "Just checking again" in robert.last and w.status() == "waiting"
    w.run_until("09:01")
    assert w.status() == "no_reply"
    assert w.store.entries("P1")[-1]["type"] == "medication_no_reply"
    w.run_until("12:00", step=10)
    assert len(robert.messages) == start + 2  # it does not keep asking
    robert.tap("Taken")
    assert w.status() == "taken" and [e["type"] for e in w.store.entries("P1")] == ["medication_taken"]


def test_change_within_a_day_but_not_after():
    w, robert = ready(names=["Metformin"])
    w.tick("08:00")
    robert.tap("Taken")
    robert.tap("Change")
    robert.tap("Skipped")
    assert w.status() == "skipped"
    dose = w.store.find("Dose", time="08:00")[0]
    assert json.loads(dose["history"])[0]["status"] == "taken"
    data = robert.messages[-1]
    w.clock.set("2027-01-01T08:10:00+05:30")
    assert robert.tap("Change") == T.TOO_LATE
    assert data and w.status() == "skipped"


def test_double_tap_makes_one_entry():
    w, robert = ready(names=["Metformin"])
    w.tick("08:00")
    m = robert.messages[-1]
    data = m["buttons"][0][0][1]
    robert.tap_data(data, m["id"])
    robert.tap_data(data, m["id"])
    assert len(w.store.entries("P1")) == 1


def test_answered_in_the_web_app_first():
    w, robert = ready()
    w.clock.set("2026-12-31T07:50:00+05:30")
    doses = w.care.sync_doses(w.patient)
    w.care.set_status(doses[0]["id"], "taken", "Linda")
    w.tick("08:00")
    assert "Amlodipine" not in robert.last and "Metformin" in robert.last
    w.care.set_status(doses[1]["id"], "taken", "Linda")
    assert "Metformin: taken" in robert.last and "Taken all" not in robert.buttons()


def test_a_button_can_only_act_on_its_own_medicine():
    """The web app answers one while its question is on screen."""
    w, robert = ready()
    w.tick("08:00")
    robert.tap("Some of them")
    robert.tap("Done")
    old = robert.messages[-1]
    taken = next(d for row in old["buttons"] for words, d in row if words == "Taken")
    w.care.set_status(w.care.sync_doses(w.patient)[0]["id"], "skipped", "Linda")
    robert.tap_data(taken, old["id"])
    assert w.status(med="Metformin") == "waiting"


def test_nobody_else_can_use_a_button():
    w, robert = ready(names=["Metformin"])
    linda = w.connect("Linda", "L")
    w.tick("08:00")
    m = robert.messages[-1]
    assert linda.tap_data(m["buttons"][0][0][1], m["id"]) == T.OLD_BUTTON
    assert Phone(w, "X").tap_data(m["buttons"][0][0][1], m["id"]) == T.OLD_BUTTON
    assert w.status() == "waiting"


# ---------- when things go wrong ----------

def test_restarting_neither_repeats_nor_loses_a_reminder():
    w, robert = ready(names=["Metformin"])
    w.tick("08:00")
    n = len(robert.messages)
    w.start()
    w.tick("08:01")
    assert len(robert.messages) == n
    robert.tap("Taken")
    assert w.status() == "taken"


def test_the_backend_was_off():
    w, robert = ready(times=("08:00", "10:00"), names=["Metformin"])
    n = len(robert.messages)
    w.tick("10:20")
    assert w.status("08:00") == "not_asked"  # too late to ask, and nobody "didn't answer"
    assert "10:00" in robert.last and len(robert.messages) == n + 1


def test_off_after_asking():
    w, robert = ready(names=["Metformin"])
    w.tick("08:00")
    n = len(robert.messages)
    w.tick("13:00")
    assert w.status() == "no_reply" and len(robert.messages) == n


def test_telegram_down_then_back():
    w, robert = ready(names=["Metformin"])
    w.telegram.down = True
    w.tick("08:00")
    assert w.status() == "waiting"
    w.telegram.down = False
    w.tick("08:20")
    assert "08:00 medicines" in robert.last and robert.last.startswith("Good morning")


def test_telegram_down_for_an_hour():
    w, robert = ready(names=["Metformin"])
    w.telegram.down = True
    w.run_until("09:01")
    assert w.status() == "not_asked"


def test_blocked_bot():
    w, robert = ready(names=["Metformin"])
    w.telegram.blocked.add("R")
    w.run_until("09:01")
    assert w.status() == "not_asked" and w.store.find("Contact")[0]["state"] == "blocked"


def test_a_helper_gets_the_reminders_instead():
    w = World()
    w.store.has_medicine(name="Metformin")
    w.bot.contacts.set_reminders_to(w.patient, "Linda")
    linda = w.connect("Linda", "L")
    robert = w.connect("Robert Johnson", "R")
    n = len(robert.messages)
    w.tick()
    assert "Robert's medicines" in linda.last
    linda.tap("Yes, that's right")
    w.tick("08:00")
    assert linda.last.startswith("Good morning, Linda. Robert's 08:00 medicines") and len(robert.messages) == n
    linda.tap("Taken")
    assert w.store.entries("P1")[0]["logged_by"] == "Linda"


def test_changing_who_gets_reminders_asks_the_new_person_to_check():
    w, robert = ready(names=["Metformin"])
    linda = w.connect("Linda", "L")
    w.bot.contacts.set_reminders_to(w.patient, "Linda")
    w.tick(minutes=2)
    assert "Is this right?" in linda.last


def test_without_a_bot_doses_are_still_closed():
    from backend.bot.runner import Bot
    w = World()
    w.store.has_medicine()
    bot = Bot(w.care, w.agent, None, None)
    w.clock.set("2026-12-31T09:01:00+05:30")
    bot.tick()
    assert w.status() == "not_asked"


def test_weekly_medicine_is_only_asked_on_its_day():
    w = World()  # 31 December 2026 is a Thursday
    w.store.has_medicine(name="Methotrexate", repeat="weekdays", weekdays=[4])
    robert = w.connect("Robert Johnson", "R")
    w.tick()
    assert "only on Friday at 08:00" in robert.last
    robert.tap("Yes, that's right")
    n = len(robert.messages)
    w.run_until("20:00", step=10)
    assert len(robert.messages) == n
    w.run_until("2027-01-01T08:01:00+05:30", step=10)
    assert "Methotrexate" in robert.last
