"""Tests for the call safety logic:  python3 -m unittest tests.test_callmgr -v"""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import callmgr  # noqa: E402


class Blocked(unittest.TestCase):
    def test_plain_codes(self):
        for n in ("999", "112", "108", "994", "911", "100", "101", "102"):
            self.assertTrue(callmgr.is_blocked(n), n)

    def test_disguised_codes(self):
        for n in ("0112", "1-1-2", " 99 9 ", "*999", "sip:112@host", "sip:999@example.org", "tel:108", "sip:994;user=phone@h"):
            self.assertTrue(callmgr.is_blocked(n), n)

    def test_empty(self):
        for n in ("", None, "sip:@host"):
            self.assertTrue(callmgr.is_blocked(n), n)

    def test_real_numbers_allowed(self):
        for n in ("+91 98765 43210", "sip:desk@company.example", "022-2345-6789", "1120000000"):
            self.assertFalse(callmgr.is_blocked(n), n)

    def test_extra(self):
        self.assertTrue(callmgr.is_blocked("1099", extra=["1099"]))
        self.assertFalse(callmgr.is_blocked("1099"))


class Targets(unittest.TestCase):
    def test_check(self):
        self.assertEqual(callmgr.check_target("112")[0], False)
        self.assertEqual(callmgr.check_target("12345")[0], False)
        self.assertEqual(callmgr.check_target("abc")[0], False)
        self.assertEqual(callmgr.check_target("sip:desk")[0], False)
        self.assertEqual(callmgr.check_target("sip:desk@company.example")[0], True)
        self.assertEqual(callmgr.check_target("+91 98765 43210")[0], True)

    def test_clean_list(self):
        good, bad = callmgr.clean_list([{"name": "Desk", "target": "sip:desk@company.example"},
                                        {"name": "Police", "target": "100"}, {"target": "999"}, {}])
        self.assertEqual([g["name"] for g in good], ["Desk"])
        self.assertEqual(len(bad), 3)


class ConfigRules(unittest.TestCase):
    """The settings code must drop emergency numbers from the saved call list."""

    def test_call_list_cleaned_on_save(self):
        import aedmon
        c = aedmon.deep_merge(aedmon.DEFAULT_CONFIG, {"call": {"enabled": True, "ring_seconds": 999, "list": [
            {"name": "Desk", "target": "sip:desk@company.example"}, {"name": "Police", "target": "100"},
            {"name": "Short", "target": "1-1-2"}, {"name": "Mobile", "target": "+91 98765 43210"}]}})
        self.assertEqual([x["name"] for x in c["call"]["list"]], ["Desk", "Mobile"])
        self.assertEqual(c["call"]["ring_seconds"], 120)
        self.assertTrue(c["call"]["enabled"])

    def test_call_list_capped_and_default_empty(self):
        import aedmon
        self.assertEqual(aedmon.DEFAULT_CONFIG["call"]["list"], [])
        many = [{"name": "C%d" % i, "target": "sip:c%d@x.org" % i} for i in range(25)]
        self.assertEqual(len(aedmon.deep_merge(aedmon.DEFAULT_CONFIG, {"call": {"list": many}})["call"]["list"]), 10)

    def test_bad_list_type_ignored(self):
        import aedmon
        self.assertEqual(aedmon.deep_merge(aedmon.DEFAULT_CONFIG, {"call": {"list": "112"}})["call"]["list"], [])


if __name__ == "__main__":
    unittest.main()
