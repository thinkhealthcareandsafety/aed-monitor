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


if __name__ == "__main__":
    unittest.main()
