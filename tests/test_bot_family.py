"""What the family hears, when, and what happens when a message does not get through."""
from backend.bot import texts as T
from tests.bot_world import ready


def family(updates="summary", **kw):
    w, robert = ready(names=["Metformin"], **kw)
    linda = w.connect("Linda", "L")
    if updates != "summary":
        linda.tap({"hour": "tell me when", "none": "Urgent"}[updates])
    return w, robert, linda


def test_quiet_day_is_one_short_message():
    w, robert, linda = family()
    n = len(linda.messages)
    w.tick("08:00")
    robert.tap("Taken")
    w.run_until("23:55", step=5)
    assert linda.texts[n:] == ["Robert's day, 31 December\n✓ Morning medicines (08:00): taken"]
    assert not any("Robert's day" in t for t in robert.texts)


def test_by_default_no_reply_waits_for_the_summary():
    w, robert, linda = family()
    n = len(linda.messages)
    w.run_until("21:29", step=1)
    assert len(linda.messages) == n
    w.tick("21:30")
    assert "no reply" in linda.last and "doesn't mean they were missed" in linda.last


def test_after_an_hour_setting_and_the_follow_up():
    w, robert, linda = family("hour")
    n = len(linda.messages)
    w.run_until("09:05")
    assert linda.texts[n:] == ["No reply yet about Robert's 08:00 medicines (Metformin). This doesn't mean they were missed."]
    robert.tap("Taken")
    w.run_until("09:10")
    assert linda.last == "Update on Robert's 08:00 medicines: Metformin taken, says Robert." and len(linda.messages) == n + 2


def test_urgent_only_gets_no_summary_but_gets_alerts():
    w, robert, linda = family("none")
    n = len(linda.messages)
    w.run_until("22:00", step=5)
    assert len(linda.messages) == n
    robert.say("chest pain ho raha hai")
    assert linda.last == "Robert mentioned chest pain. Please call them now."


def test_the_patient_can_turn_someone_off():
    w, robert, linda = family("hour")
    robert.say("/family")
    assert "Linda" in robert.last
    robert.tap("Turn off: Linda")
    assert "turned off by you" in robert.last
    n = len(linda.messages)
    w.run_until("22:00", step=5)
    robert.say("I fell down")
    assert len(linda.messages) == n and T.NOBODY in robert.last or T.NOBODY in " ".join(robert.texts)
    linda.say("/family")  # the family cannot turn themselves back on
    assert "Turn" not in " ".join(linda.buttons())


def test_same_high_concern_alerts_once_a_day_critical_always():
    w, robert, linda = family()
    robert.say("I fell in the kitchen")
    assert linda.last == "Robert mentioned a fall. Please call them today."
    n = len(linda.messages)
    w.clock.forward(hours=3)
    robert.say("I fell again")
    assert len(linda.messages) == n and any("already heard" in t for t in robert.texts)
    for _ in range(2):
        robert.say("chest pain")
    assert len(linda.messages) == n + 2
    w.clock.forward(hours=25)
    robert.say("fell down")
    assert "a fall" in linda.last


def test_a_relative_reporting_is_not_told_their_own_news():
    w, robert, linda = family()
    kevin = w.connect("Kevin", "K")
    n = len(linda.messages)
    linda.say("Papa has chest pain")
    assert kevin.last == "Linda reported chest pain for Robert. Please call Linda now."
    assert "I've let Kevin know." in linda.texts[n:] and not any("reported" in t for t in linda.texts)


def test_nobody_to_tell_says_so():
    w, robert = ready()
    robert.say("chest pain")
    assert "112 or 108" in robert.texts[-3] and T.NOBODY in robert.texts


def test_an_alert_that_fails_is_retried_then_the_sender_is_told():
    w, robert, linda = family()
    real = w.telegram.send

    def only_linda_fails(chat, text, buttons=None):
        from backend.bot.channel import Unreachable
        if chat == "L":
            raise Unreachable("down")
        return real(chat, text, buttons)
    w.telegram.send = only_linda_fails
    robert.say("chest pain")
    assert any("trying to reach Linda" in t for t in robert.texts) and not any("I've let Linda" in t for t in robert.texts)
    w.run_until("07:15")
    assert robert.last == T.ALERT_FAILED.format(name="Linda")
    assert w.store.find("Outbox", kind="alert")[0]["state"] == "failed"


def test_a_retry_that_works_sends_once():
    w, robert, linda = family()
    real, fails = w.telegram.send, [1, 1]

    def flaky(chat, text, buttons=None):
        from backend.bot.channel import Unreachable
        if chat == "L" and fails:
            fails.pop()
            raise Unreachable("down")
        return real(chat, text, buttons)
    w.telegram.send = flaky
    robert.say("chest pain")
    w.run_until("07:20")
    assert sum("chest pain" in t for t in linda.texts) == 1


def test_blocked_reminders_are_reported_to_the_family():
    w, robert, linda = family()
    w.telegram.blocked.add("R")
    w.run_until("12:00", step=5)
    assert sum("not reaching Robert" in t for t in linda.texts) == 1
    assert not any("No reply" in t for t in linda.texts)


def test_a_wrong_medicine_is_reported():
    w, robert, linda = family()
    w.care.add_medicine(w.patient, {"name": "Dolo", "dosage": "650 mg", "time_schedule": ["14:00"]}, "Linda")
    w.tick("08:30")
    robert.tap("Something's wrong", back=next(i for i in range(1, 5) if "Dolo" in robert.messages[-i]["text"]))
    assert "Robert says this is not right" in linda.last and "Dolo" in linda.last


def test_summary_lists_symptoms_with_how_often():
    w, robert, linda = family()
    w.llm.entities["symptoms"] = [{"name": "dizziness", "severity": "mild"}]
    robert.say("chakkar aa raha hai")
    w.clock.forward(days=1)
    robert.say("dizzy again")
    w.tick("2027-01-01T21:31:00+05:30")
    assert "Mentioned today: dizziness (2 times this week)" in linda.last


def test_summary_is_sent_once_even_after_a_restart():
    w, robert, linda = family()
    w.tick("21:30")
    n = len(linda.messages)
    w.start()
    w.tick("21:31")
    assert len(linda.messages) == n


def test_an_alert_caught_by_a_stop_is_sent_on_restart():
    w, robert, linda = family()
    robert.say("chest pain")
    item = w.store.find("Outbox", kind="alert")[0]
    w.store.update("Outbox", item["id"], {"state": "sending"})
    n = len(linda.messages)
    w.start()
    w.tick(minutes=1)
    assert len(linda.messages) == n + 1


async def test_the_web_chat_alerts_too():
    from tests.test_pipeline import run
    import asyncio
    w, robert, linda = await asyncio.to_thread(family)
    parts = [p async for p in w.agent.process_message_stream("Papa has chest pain", "P1", [], "Kevin")]
    kinds = [p["type"] for p in parts]
    assert kinds[0] == "urgent" and {"type": "notice", "data": {"text": "I've let Linda know."}} in parts
    assert "Kevin reported chest pain" in linda.last
    assert run
