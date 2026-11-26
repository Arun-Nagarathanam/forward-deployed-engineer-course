import unittest
from normalize import normalize as n, same, UNREADABLE, NOT_FOUND

class T(unittest.TestCase):
    def test_dates(self):
        for v in ["17/08/2026", "17/08/26", "170826", "17-Aug-26", "17.08.2026", "17 August 2026", "17th Aug 2026", "17 Aug 2026"]:
            self.assertEqual(n("invoice_date", v), "17/08/2026", v)
        self.assertEqual(n("invoice_date", "5 Sept 2026"), "05/09/2026")
        self.assertIsNone(n("invoice_date", "17/08"))
    def test_amounts(self):
        for v in ["£10,446.32", "10446.32", "10.446,32", "€ 10 446.32".replace(" 446", ",446"), "£ 10,446.32", "GBP 10,446.32"]:
            self.assertEqual(n("net", v), "10446.32", v)
        self.assertEqual(n("vat", "9,99"), "9.99")
        self.assertEqual(n("vat", "0.00"), "0.00")
        self.assertEqual(n("vat", "1,234"), "1234.00")
        self.assertEqual(n("vat", "(25.00)"), "-25.00")
        self.assertEqual(n("vat", "-25.00"), "-25.00")
        self.assertEqual(n("vat", "9,999."), "9999.00")
        self.assertNotEqual(n("net", "1719.36"), n("net", "1719.38"))
    def test_currency(self):
        for v in ["£", "GBP", "UK£"]: self.assertEqual(n("currency", v), "GBP")
        self.assertEqual(n("currency", "US$"), "USD"); self.assertEqual(n("currency", "€"), "EUR")
    def test_bank(self):
        self.assertEqual(n("sort_code", "20-45-67"), n("sort_code", "204567"))
        self.assertEqual(n("account_number", "0012 3456"), "00123456")
        self.assertFalse(same("account_number", "00123456", "00123458"))
    def test_text(self):
        self.assertTrue(same("supplier", "SKELDERBY FASTENERS LIMITED", "Skelderby Fasteners Limited"))
        self.assertFalse(same("supplier", "Lissadoon Precision", "Lissadoon Precision Ltd"))
        self.assertTrue(same("invoice_number", "INV 004258", "inv004258"))
        self.assertFalse(same("invoice_number", "SI010146", "S1010146"))
    def test_markers(self):
        self.assertEqual(n("net", "unreadable"), UNREADABLE)
        self.assertEqual(n("net", "Not found"), NOT_FOUND)
        self.assertFalse(same("net", "garbage", "garbage"))

if __name__ == "__main__": unittest.main()
