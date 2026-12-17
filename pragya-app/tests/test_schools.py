"""School directory (UDISE), laptop identity and school registration."""
from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from pragya import device
from pragya.api import Api
from pragya.schools import clean_udise, load_directory, normalize
from pragya.store import Store

ROW_A = {"id": 19, "school_id": "SCH-1303", "udise": "3170513903", "name": "School of Eminence, Pheelkhana",
         "city": "Patiala", "partner_name": "Sanjhi Sikhiya", "distribution_host_id": "Sama Platform",
         "zipcode": "147001", "state": "Punjab", "district": "Patiala", "district_code": "S03048",
         "status": "ACTIVE", "ngo_id": "SAM-130", "school_type": "Government School", "school_type_id": 1}
ROW_B = dict(ROW_A, school_id="SCH-91", udise="36130790589", name="GHS Sapthagiri Colony", state="TELANGANA",
             district="Karimnagar", city="Karimnagar", ngo_id="SAM-91", partner_name="Bala Vikasa",
             school_type_id=3, zipcode="5050")
API_ANSWER = {"status": "success", "data": {
    "3170513903": ROW_A,
    "36130790589": ROW_B,
    "x1": dict(ROW_A, udise="12353535", name="samatest"),
    "x2": dict(ROW_A, udise="36130790500", name="Real name", partner_name="sama demo"),
    "x3": dict(ROW_A, udise="36130790501", name="Closed", status="INACTIVE"),
    "x4": "not a row",
}}


class _Resp:
    def __init__(self, body): self.body = json.dumps(body).encode()
    def read(self): return self.body
    def __enter__(self): return self
    def __exit__(self, *a): return False


class SchoolDirectoryTests(unittest.TestCase):
    def test_udise_must_be_11_digits_and_lost_zero_is_restored(self):
        self.assertEqual(clean_udise("36130790589"), ("36130790589", False))
        self.assertEqual(clean_udise(3170513903), ("03170513903", True))
        self.assertIsNone(clean_udise("12353535"))
        self.assertIsNone(clean_udise(""))

    def test_normalize_keeps_every_field_and_drops_test_and_closed_schools(self):
        rows = normalize(API_ANSWER)
        self.assertEqual([r["udise"] for r in rows], ["36130790589", "03170513903"])
        a = rows[1]
        self.assertTrue(a["udise_fixed"])
        self.assertEqual((a["ngo_id"], a["district_code"], a["zipcode"], a["school_type"]),
                         ("SAM-130", "S03048", "147001", "Government School"))
        b = rows[0]
        self.assertEqual(b["state"], "Telangana")          # tidied
        self.assertEqual(b["school_type"], "Private School")
        self.assertEqual(b["zipcode"], "")                  # 4 digits is not a pincode: left empty, never invented

    def test_directory_online_then_cache_then_bundled(self):
        with tempfile.TemporaryDirectory() as t:
            store = Store(str(Path(t) / "t.db"))
            bundled = Path(t) / "schools.json"
            bundled.write_text(json.dumps({"schools": normalize({"data": [ROW_B]})}), encoding="utf-8")
            with patch("urllib.request.urlopen", side_effect=OSError("offline")):
                r = load_directory(store, bundled)
            self.assertEqual((r["source"], len(r["schools"])), ("bundled", 1))
            with patch("urllib.request.urlopen", return_value=_Resp(API_ANSWER)):
                r = load_directory(store, bundled)
            self.assertEqual((r["source"], len(r["schools"])), ("online", 2))
            with patch("urllib.request.urlopen", side_effect=OSError("offline")):
                r = load_directory(store, bundled)
            self.assertEqual((r["source"], len(r["schools"])), ("online", 2))  # saved copy of the online list
            self.assertTrue(store.school("03170513903")["udise_fixed"])
            store.close()

    def test_nothing_anywhere_is_reported(self):
        with tempfile.TemporaryDirectory() as t:
            store = Store(str(Path(t) / "t.db"))
            with patch("urllib.request.urlopen", side_effect=OSError("offline")):
                r = load_directory(store, Path(t) / "missing.json")
            store.close()
        self.assertEqual((r["ok"], r["schools"]), (False, []))

    def test_shipped_school_list_is_clean(self):
        path = Path(__file__).resolve().parent.parent / "ui" / "content" / "schools.json"
        rows = json.loads(path.read_text(encoding="utf-8"))["schools"]
        self.assertGreater(len(rows), 0)
        self.assertTrue(all(len(r["udise"]) == 11 and r["udise"].isdigit() for r in rows))
        self.assertEqual(len({r["udise"] for r in rows}), len(rows))


class DeviceTests(unittest.TestCase):
    def test_cleans_serial_and_mac(self):
        self.assertEqual(device.clean_serial(" PF3ABC12 "), "PF3ABC12")
        self.assertEqual(device.clean_serial("To be filled by O.E.M."), "")
        self.assertEqual(device.clean_serial("0000000"), "")
        self.assertEqual(device.clean_mac("c8-89-f3-ec-38-4c"), "C8:89:F3:EC:38:4C")
        self.assertEqual(device.clean_mac("00:00:00:00:00:00"), "")
        self.assertEqual(device.clean_mac("12:34"), "")
        self.assertEqual(device.clean_mac("82:3E:65:56:23:87"), "")  # random (locally administered) Wi-Fi address


class SchoolRegistrationTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.store = Store(str(Path(self.temp.name) / "test.db"))
        self.addCleanup(self.store.close)
        self.store.replace_schools(normalize(API_ANSWER), "online")
        self.api = Api.__new__(Api)
        self.api._store = self.store
        self.api._teacher_authed = False
        self.fake_device = {"serial_number": "PF3ABC12", "mac_address": "AA:BB:CC:DD:EE:01",
                            "manufacturer": "Lenovo", "model": "ThinkPad E14"}
        p = patch("pragya.device.detect", return_value=self.fake_device)
        p.start()
        self.addCleanup(p.stop)

    def test_a_laptop_the_team_prepared_registers_itself(self):
        """"school_udise" in the settings file: students only make a profile and never see the school form."""
        self.api._log = lambda *a: None
        self.api._cfg = {"school_udise": "3170513903"}
        self.api._school_from_config()
        self.assertEqual(self.store.get_setting("school_setup_done"), "1")
        self.assertEqual(self.store.get_setting("school_udise").lstrip("0"), "3170513903")
        before = len(self.store.pending_sync(50))
        self.api._cfg = {"school_udise": "99999999999"}
        self.api._school_from_config()  # a laptop that has a school is never moved by the file
        self.assertEqual(self.store.get_setting("school_udise").lstrip("0"), "3170513903")
        self.assertEqual(len(self.store.pending_sync(50)), before)

    def test_a_wrong_school_number_in_the_settings_is_harmless(self):
        self.api._log = lambda *a: None
        self.api._cfg = {"school_udise": "99999999999"}
        self.api._school_from_config()
        self.assertNotEqual(self.store.get_setting("school_setup_done"), "1")

    def test_saves_directory_details_device_and_queues_registration(self):
        result = self.api.save_school_setup({"udise": "3170513903", "name": "Forged", "state": "Wrong"})
        self.assertTrue(result["ok"])
        self.assertEqual(result["udise"], "03170513903")
        self.assertEqual(result["details"]["name"], "School of Eminence, Pheelkhana")
        self.assertEqual(result["details"]["ngo_id"], "SAM-130")
        self.assertEqual(self.store.get_setting("school_state"), "Punjab")
        self.assertEqual(self.store.get_setting("school_setup_done"), "1")
        event = self.store.pending_sync()[-1]
        self.assertEqual(event["kind"], "school_setup")
        self.assertEqual(event["payload"]["school"]["udise"], "03170513903")
        self.assertEqual(event["payload"]["device"]["serial_number"], "PF3ABC12")
        self.assertEqual(event["payload"]["assigned_by"], "installer")

    def test_rejects_school_not_in_directory(self):
        self.assertFalse(self.api.save_school_setup({"udise": "99999999999"})["ok"])
        self.assertFalse(self.api.save_school_setup({"udise": "12353535"})["ok"])
        self.assertIsNone(self.store.get_setting("school_setup_done"))

    def test_rejects_invalid_selection_shape(self):
        self.assertFalse(self.api.save_school_setup("03170513903")["ok"])

    def test_change_needs_teacher_and_keeps_history(self):
        self.assertTrue(self.api.save_school_setup({"udise": "03170513903"})["ok"])
        self.assertFalse(self.api.save_school_setup({"udise": "36130790589"})["ok"])
        self.assertFalse(self.api.save_school_setup({"udise": "36130790589", "change": True})["ok"])
        self.assertEqual(self.store.get_setting("school_udise"), "03170513903")
        self.api._teacher_authed = True
        r = self.api.save_school_setup({"udise": "36130790589", "change": True})
        self.assertTrue(r["ok"])
        self.assertEqual(self.store.current_school()["udise"], "36130790589")
        hist = self.api.teacher_school_history()
        self.assertEqual([h["udise"] for h in hist], ["36130790589", "03170513903"])
        self.assertIsNone(hist[0]["ended_at"])
        self.assertIsNotNone(hist[1]["ended_at"])
        self.assertEqual(self.store.pending_sync()[-1]["payload"]["previous_udise"], "03170513903")

    def test_same_school_again_is_a_no_op(self):
        self.api.save_school_setup({"udise": "03170513903"})
        n = len(self.store.pending_sync())
        self.assertTrue(self.api.save_school_setup({"udise": "03170513903"})["unchanged"])
        self.assertEqual(len(self.store.pending_sync()), n)

    def test_history_is_teacher_only(self):
        self.assertEqual(self.api.teacher_school_history(), [])

    def test_older_registration_is_still_read(self):
        for k, v in {"school_udise": "03170513903", "school_name": "Old", "school_setup_done": "1"}.items():
            self.store.set_setting(k, v)
        self.assertEqual(self.store.current_school()["name"], "Old")

    def test_students_belong_to_the_school(self):
        early = self.store.create_student("Asha", 6, "hi", "🦁", "never")   # before the laptop had a school
        self.assertEqual(early["school_udise"], "")
        self.api.save_school_setup({"udise": "03170513903"})
        self.assertEqual(self.store.student(early["id"])["school_udise"], "03170513903")  # claimed by the first school
        ravi = self.store.create_student("Ravi", 7, "en", "🐯", "some")
        self.assertEqual(ravi["school_udise"], "03170513903")
        self.store.record_attempt(ravi["id"], "L1-click", True, 3)
        ev = self.store.pending_sync()[-1]
        self.assertEqual((ev["kind"], ev["payload"]["udise"]), ("attempt", "03170513903"))
        profile = [e for e in self.store.pending_sync() if e["kind"] == "student_profile"][-1]
        self.assertEqual(profile["payload"]["udise"], "03170513903")
        self.assertNotIn("name", profile["payload"])                          # names never leave the laptop

        self.api._teacher_authed = True
        self.api.save_school_setup({"udise": "36130790589", "change": True})
        self.assertEqual(self.store.students(), [])                          # moved laptop: new school's children only
        self.assertEqual(len(self.store.students(all_schools=True)), 2)      # old ones are kept, not deleted
        new = self.store.create_student("Meena", 5, "hi", "🐼", "never")
        self.assertEqual([s["name"] for s in self.store.students()], ["Meena"])
        self.store.record_attempt(ravi["id"], "L1-click", True, 3)           # an old student's work stays with the old school
        self.assertEqual(self.store.pending_sync()[-1]["payload"]["udise"], "03170513903")
        self.assertEqual(self.store.overview(10)["school_udise"], "36130790589")
        csv_text = self.store.export_csv(["L1-click"])
        self.assertIn("school_udise", csv_text.splitlines()[0])
        self.assertIn("36130790589", csv_text)
        self.assertEqual(new["school_udise"], "36130790589")

    def test_older_database_gets_school_column_and_students_are_claimed(self):
        import sqlite3

        path = str(Path(self.temp.name) / "old.db")
        db = sqlite3.connect(path)
        db.executescript("CREATE TABLE students(id TEXT PRIMARY KEY, name TEXT NOT NULL, cls INTEGER, lang TEXT, "
                         "avatar TEXT, experience TEXT, created_at TEXT, archived INTEGER DEFAULT 0);"
                         "CREATE TABLE settings(key TEXT PRIMARY KEY, value TEXT);"
                         "INSERT INTO students VALUES('a','Old kid',6,'hi','🦁','never','2026-12-01',0);"
                         "INSERT INTO settings VALUES('school_udise','03170513903'),('school_setup_done','1');")
        db.commit()
        db.close()
        store = Store(path)
        self.assertEqual(store.student("a")["school_udise"], "03170513903")
        self.assertEqual([s["id"] for s in store.students()], ["a"])

    def test_sessions_are_closed_and_sent_once(self):
        kid = self.store.create_student("Asha", 6, "hi", "🦁", "never")
        first = self.store.start_session(kid["id"])
        self.store.record_attempt(kid["id"], "l1_click", True, 3, {"mistakes": 2})
        second = self.store.start_session(kid["id"])            # app restarted without "bye": first one closes
        self.store.end_session(second)
        self.store.end_session(second)                          # twice: no second event
        sessions = [e["payload"] for e in self.store.pending_sync() if e["kind"] == "session"]
        self.assertEqual([p["session_id"] for p in sessions], [first, second])
        self.assertTrue(all(p["started_at"] and p["ended_at"] for p in sessions))
        attempt = [e["payload"] for e in self.store.pending_sync() if e["kind"] == "attempt"][0]
        self.assertEqual((attempt["lesson_id"], attempt["stars"], attempt["mistakes"]), ("l1_click", 3, 2))
        self.assertTrue(attempt["attempt_id"] and attempt["at"])

        third = self.store.start_session(kid["id"])             # power cut: closed on the next start of the app
        Store(str(Path(self.temp.name) / "test.db"))
        self.assertIsNotNone(self.store._all("SELECT ended_at FROM sessions WHERE id=?", (third,))[0]["ended_at"])

    def test_profile_sync_has_avatar_and_name_only_when_allowed(self):
        kid = self.store.create_student("Asha", 6, "hi", "🦁", "never")
        p = [e["payload"] for e in self.store.pending_sync() if e["kind"] == "student_profile"][-1]
        self.assertEqual((p["avatar"], p["cls"]), ("🦁", 6))
        self.assertNotIn("name", p)
        self.store.sync_names = True
        self.store.update_student(kid["id"], avatar="🐼")         # edits are sent too
        p = [e["payload"] for e in self.store.pending_sync() if e["kind"] == "student_profile"][-1]
        self.assertEqual((p["avatar"], p["name"]), ("🐼", "Asha"))

    def test_turning_names_on_sends_every_name_once(self):
        self.store.create_student("Asha", 6, "hi", "🦁", "never")
        self.store.create_student("Ravi", 7, "hi", "🐯", "never")
        self.api.save_school_setup({"udise": "03170513903"})
        self.assertNotIn("name", [e for e in self.store.pending_sync() if e["kind"] == "student_profile"][-1]["payload"])
        self.assertEqual(self.store.share_names(True), 2)
        sent = [e["payload"].get("name") for e in self.store.pending_sync() if e["kind"] == "student_profile"]
        self.assertEqual(sorted(sent[-2:]), ["Asha", "Ravi"])
        self.assertEqual(self.store.share_names(True), 0)        # once
        self.store.share_names(False)
        self.assertEqual(self.store.share_names(True), 2)        # switched off and on again: sent again

    def test_history_resends_every_school_the_laptop_had(self):
        self.store.create_student("Asha", 6, "hi", "🦁", "never")
        self.api.save_school_setup({"udise": "03170513903"})
        self.api._teacher_authed = True
        self.api.save_school_setup({"udise": "36130790589", "change": True})
        self.store.set_setting("history_queued", "1")      # sent once, to the old server
        self.store.queue_history()
        sent = [e for e in self.store.pending_sync() if e["kind"] == "school"]
        self.assertEqual([e["payload"]["school"]["udise"] for e in sent], ["03170513903", "36130790589"])
        self.assertEqual(self.store.queue_history(), 0)       # and only once

    def test_history_is_queued_once_with_real_session_times(self):
        import sqlite3

        path = str(Path(self.temp.name) / "history.db")
        db = sqlite3.connect(path)  # a laptop from before sync: data, but nothing queued
        db.executescript(
            "CREATE TABLE students(id TEXT PRIMARY KEY, name TEXT NOT NULL, cls INTEGER, lang TEXT, avatar TEXT, "
            "experience TEXT, created_at TEXT, archived INTEGER DEFAULT 0);"
            "CREATE TABLE sessions(id INTEGER PRIMARY KEY AUTOINCREMENT, student_id TEXT, started_at TEXT, ended_at TEXT);"
            "CREATE TABLE attempts(id INTEGER PRIMARY KEY AUTOINCREMENT, student_id TEXT, lesson_id TEXT, passed INTEGER, "
            "stars INTEGER, detail TEXT, created_at TEXT);"
            "INSERT INTO students VALUES('a','Asha',6,'hi','🦁','never','2026-12-01T09:00:00+00:00',0);"
            "INSERT INTO sessions(student_id, started_at, ended_at) VALUES"
            " ('a','2026-12-01T09:00:00+00:00', NULL), ('a','2026-12-02T09:00:00+00:00','2026-12-02T09:00:00+00:00');"
            "INSERT INTO attempts(student_id, lesson_id, passed, stars, detail, created_at) VALUES"
            " ('a','l1_click',1,3,'{\"mistakes\": 2}','2026-12-01T09:12:00+00:00'),"
            " ('a','l1_drag',1,2,'{}','2026-12-02T09:07:00+00:00');")
        db.commit()
        db.close()
        store = Store(path)
        q = store.pending_sync(500)
        kinds = [e["kind"] for e in q]
        self.assertEqual(kinds.count("history"), 1)
        self.assertEqual(kinds.count("student_profile"), 1)
        sessions = {e["payload"]["session_id"]: e["payload"]["duration_s"] for e in q if e["kind"] == "session"}
        self.assertEqual(sessions, {1: 720, 2: 420})   # ended at the last lesson, not 0 minutes
        attempts = [e["payload"] for e in q if e["kind"] == "attempt"]
        self.assertEqual([(a["attempt_id"], a["mistakes"]) for a in attempts], [(1, 2), (2, 0)])
        self.assertEqual(len(Store(path).pending_sync(500)), len(q))   # only once

    def test_sync_uploads_everything_in_one_go(self):
        from unittest.mock import patch
        from pragya.sync import SyncManager

        kid = self.store.create_student("Asha", 6, "hi", "🦁", "never")
        for i in range(120):
            self.store.record_attempt(kid["id"], f"l1_x{i}", True, 3)
        self.api.save_school_setup({"udise": "03170513903"})
        sizes = []

        class Resp:
            status = 200
            def __enter__(self): return self
            def __exit__(self, *a): pass

        def fake(req, timeout):
            sizes.append(len(json.loads(req.data)["events"]))
            return Resp()

        with patch("urllib.request.urlopen", fake):
            res = SyncManager(self.store, {"sync_url": "http://x/sync"}, log=lambda *_: None).sync_all()
        self.assertEqual((res["pending"], sizes[:2]), (0, [50, 50]))

    def test_sync_waits_for_a_sleeping_server_and_logs_problems_once(self):
        from unittest.mock import patch
        from pragya.sync import SyncManager

        self.store.create_student("Asha", 6, "hi", "🦁", "never")
        self.api.save_school_setup({"udise": "03170513903"})
        logs, timeouts, replies = [], [], [TimeoutError("timed out"), TimeoutError("timed out"), "ok"]

        class Resp:
            status = 200
            def __enter__(self): return self
            def __exit__(self, *a): pass

        def fake(req, timeout):
            timeouts.append(timeout)
            r = replies.pop(0)
            if isinstance(r, Exception):
                raise r
            return Resp()

        m = SyncManager(self.store, {"sync_url": "http://x/sync"}, log=logs.append)
        with patch("urllib.request.urlopen", fake):
            self.assertFalse(m.sync_once()["ok"])
            self.assertEqual(m.status()["last_error"], "TimeoutError: timed out")
            m.sync_once()
            self.assertTrue(m.sync_once()["ok"])
        self.assertGreaterEqual(min(timeouts), 60)
        self.assertEqual(sum("upload failed" in x for x in logs), 1)  # same problem twice: logged once
        self.assertIn("sync: working again", logs)
        self.assertEqual(m.status()["last_error"], "")

    def test_offline_deferral_is_persisted(self):
        self.assertTrue(self.api.defer_school_setup()["ok"])
        self.assertEqual(self.store.get_setting("school_setup_deferred"), "1")

    def test_usage_sync_waits_until_school_is_registered(self):
        from pragya.sync import SyncManager

        self.store.enqueue_sync("session", {"action": "start"})
        manager = SyncManager(self.store, {"sync_url": "https://example.invalid/sync"})
        with patch("urllib.request.urlopen") as upload:
            result = manager.sync_once()
        upload.assert_not_called()
        self.assertEqual(result["reason"], "school not registered")

    def test_sync_sends_school_details_and_device(self):
        from pragya.sync import SyncManager

        self.api.save_school_setup({"udise": "03170513903"})
        manager = SyncManager(self.store, {"sync_url": "https://example.invalid/sync"})
        sent = {}

        def fake(req, timeout):
            sent.update(json.loads(req.data))
            r = _Resp({"ok": True})
            r.status = 200
            return r

        with patch("urllib.request.urlopen", side_effect=fake):
            self.assertTrue(manager.sync_once()["ok"])
        self.assertEqual(sent["udise"], "03170513903")
        self.assertEqual(sent["school_details"]["ngo_id"], "SAM-130")
        self.assertEqual(sent["device"]["mac_address"], "AA:BB:CC:DD:EE:01")

    def _fake_server(self, got):
        def fake(req, timeout):
            got.extend(e["kind"] for e in json.loads(req.data)["events"])
            r = _Resp({"ok": True})
            r.status = 200
            return r
        return fake

    def test_setup_day_school_and_child_are_sent_at_once_not_after_5_minutes(self):
        """Setup day: the first try (10 s after start) finds no school yet. Choosing the school and adding the
        child must send straight away, because the team often closes the laptop within minutes."""
        import time
        from pragya.sync import SyncManager

        got = []
        m = SyncManager(self.store, {"sync_url": "https://example.invalid/sync"}, log=lambda *_: None)
        self.api._sync = m
        with patch("urllib.request.urlopen", side_effect=self._fake_server(got)):
            m.start(interval_seconds=3600)  # the next normal round is an hour away
            self.addCleanup(m.stop)
            self.api.save_school_setup({"udise": "03170513903"})
            self.api.create_student({"name": "Asha", "cls": 6, "lang": "hi"})
            end = time.monotonic() + 5
            while "student_profile" not in got and time.monotonic() < end:
                time.sleep(0.05)
        self.assertIn("school_setup", got)
        self.assertIn("student_profile", got)

    def test_closing_the_app_sends_what_is_waiting(self):
        from pragya.sync import SyncManager

        got = []
        m = SyncManager(self.store, {"sync_url": "https://example.invalid/sync"}, log=lambda *_: None)
        self.api.save_school_setup({"udise": "03170513903"})
        self.store.create_student("Asha", 6, "hi", "🦁", "never")
        with patch("urllib.request.urlopen", side_effect=self._fake_server(got)):
            m.flush(wait_s=5)
        self.assertIn("student_profile", got)
        self.assertEqual(self.store.sync_stats()["pending"], 0)

    def test_closing_without_a_school_or_offline_does_not_wait(self):
        import time
        from pragya.sync import SyncManager

        self.store.create_student("Asha", 6, "hi", "🦁", "never")
        m = SyncManager(self.store, {"sync_url": "https://example.invalid/sync"}, log=lambda *_: None)
        with patch("urllib.request.urlopen") as upload:
            t = time.monotonic()
            m.flush(wait_s=5)
        upload.assert_not_called()  # no school yet: nothing may be sent
        self.assertLess(time.monotonic() - t, 1)


if __name__ == "__main__":
    unittest.main()
