import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))
import parking


class FeeRulesTest(unittest.TestCase):
    def test_fee_rules(self):
        for minutes, holiday, member, fee in ((30, False, False, 0), (31, False, False, 100), (60, False, False, 100),
                                              (61, False, False, 200), (390, False, False, 1200), (391, False, False, 1200),
                                              (391, True, False, 1300), (571, True, False, 1800), (31, False, True, 70)):
            with self.subTest(minutes=minutes, holiday=holiday, member=member):
                self.assertEqual(parking.calc_fee(minutes, holiday, member), fee)


class MinutesRulesTest(unittest.TestCase):
    def test_minutes_rules(self):
        self.assertEqual([parking.parse_minutes(t) for t in ("1", "1440")], [1, 1440])
        for text in ("0", "-5", "1441", "abc", "1.5"):
            with self.subTest(text=text), self.assertRaises(ValueError):
                parking.parse_minutes(text)


if __name__ == "__main__":
    unittest.main()
