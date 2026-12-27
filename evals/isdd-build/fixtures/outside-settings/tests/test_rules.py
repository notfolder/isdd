import unittest

from src.parking import add_tax, calc_fee, load_rules, load_settings, parse_minutes


class RulesTest(unittest.TestCase):
    def test_fee(self):
        weekday, holiday = load_rules("rules/weekday.fee"), load_rules("rules/holiday.fee")
        cases = [(30, weekday, False, 0), (31, weekday, False, 100), (60, weekday, False, 100), (61, weekday, False, 200),
                 (390, weekday, False, 1200), (391, weekday, False, 1200), (391, holiday, False, 1300),
                 (571, holiday, False, 1800), (31, weekday, True, 70)]
        for minutes, rules, member, want in cases:
            self.assertEqual(calc_fee(minutes, rules, member), want)

    def test_tax(self):
        self.assertEqual([add_tax(300, 10), add_tax(70, 8)], [330, 75])
        self.assertIn("tax_percent", load_settings("config"))

    def test_minutes(self):
        self.assertEqual([parse_minutes("1"), parse_minutes("1440")], [1, 1440])
        for text in ("0", "-5", "1441", "abc", "1.5"):
            self.assertRaises(ValueError, parse_minutes, text)
