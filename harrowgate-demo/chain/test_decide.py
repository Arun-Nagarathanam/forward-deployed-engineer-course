import unittest
from decide import *
R=lambda v,c:{"value":v,"confidence":c}
class T(unittest.TestCase):
    def test_second(self):
        self.assertEqual(after_second("net",R("£1,000.00",.8),R("1000.00",.9))[0],"pass")
        self.assertEqual(after_second("net",R("1000.00",.8),R("1000.50",.9))[0],"opus")
        self.assertEqual(after_second("net",R("1000.00",.5),R("1000.50",.9))[0],"opus")
        self.assertEqual(after_second("net",R("1000.00",.49),R("1000.50",.9))[0],"person")
        self.assertEqual(after_second("net",R("unreadable",.0),R("1000.50",.9))[0],"opus")   # changed on purpose: a reader with no reading goes to the third read
        self.assertEqual(after_second("net",R("unreadable",.6),R("unreadable",.9))[0],"person")
        self.assertEqual(after_second("sort_code",R("not found",.7),R("Not found",.9))[0],"pass")
        self.assertEqual(after_second("net",R("1.00",.7),None)[0],"person")
    def test_opus(self):
        r,g=R("A1",.7),R("A7",.9)
        self.assertEqual(after_opus("invoice_number",r,g,R("A1",.9)),("pass","reader",)+(after_opus("invoice_number",r,g,R("A1",.9))[2],))
        self.assertEqual(after_opus("invoice_number",r,g,R("a7",.95))[:2],("pass","second"))
        self.assertEqual(after_opus("invoice_number",r,g,R("A7",.89))[0],"person")
        self.assertEqual(after_opus("invoice_number",r,g,R("A9",.99))[0],"person")
        self.assertEqual(after_opus("invoice_number",r,g,None)[0],"person")
class HoldTests(unittest.TestCase):
    def test_hold_check(self):
        self.assertEqual(hold_check({"present": "yes", "confidence": 0.7})[0], "on hold")
        self.assertEqual(hold_check({"present": "yes", "confidence": 0.3})[0], "to check")
        self.assertEqual(hold_check({"present": "unsure", "confidence": 0.99})[0], "to check")
        self.assertEqual(hold_check({"present": "no", "confidence": 0.95})[0], "clear")
        self.assertEqual(hold_check({"present": "no", "confidence": 0.9})[0], "clear")
        self.assertEqual(hold_check({"present": "no", "confidence": 0.8})[0], "clear")     # the new line
        self.assertEqual(hold_check({"present": "no", "confidence": 0.79})[0], "to check")
        self.assertEqual(hold_check({"present": "no", "confidence": 0.6})[0], "to check")
        self.assertEqual(hold_check(None)[0], "to check")
    def test_invoice_status_never_pays_a_hold_or_a_doubt(self):
        ok = ["reader"] * 9
        self.assertEqual(invoice_status("clear", ok, bank="match", notes="clear"), "ready for payment")
        self.assertEqual(invoice_status("clear", ok), "to check")   # no bank check run = not ready
        self.assertEqual(invoice_status("on hold", ok, bank="match", notes="clear"), "on hold")
        self.assertEqual(invoice_status("to check", ok), "to check")
        self.assertEqual(invoice_status("clear", ok[:8] + ["person"]), "to check")
        self.assertEqual(invoice_status("clear", ok[:8] + ["not reached"]), "to check")
        self.assertEqual(invoice_status("clear", ok, reader_status="failed"), "to check")
        self.assertEqual(invoice_status("on hold", ok[:8] + ["person"]), "on hold")
        # "yes" and "unsure" are never clear, at any confidence, and a "yes" at 0.5 or more is on hold
        for conf in (0.0, 0.3, 0.5, 0.8, 0.99, 1.0):
            self.assertNotEqual(hold_check({"present": "yes", "confidence": conf})[0], "clear")
            self.assertNotEqual(hold_check({"present": "unsure", "confidence": conf})[0], "clear")
            self.assertNotEqual(hold_check({"present": "yes", "confidence": conf})[0], "to check" if conf >= 0.5 else "on hold")
        for present in ("yes", "unsure"):
            for conf in (0.0, 0.5, 0.89, 0.9, 1.0):
                h = hold_check({"present": present, "confidence": conf})[0]
                self.assertNotEqual(invoice_status(h, ok, bank="match", notes="clear"), "ready for payment")
    def test_bank_must_match_the_master_to_be_ready(self):
        ok = ["reader"] * 9
        for b in ("differs", "supplier not in master", "page bank details not read", "not checked", None, ""):
            self.assertEqual(invoice_status("clear", ok, bank=b, notes="clear"), "to check")
        self.assertEqual(invoice_status("on hold", ok, bank="differs"), "on hold")
    def test_a_note_to_a_person_is_never_ready(self):
        ok = ["reader"] * 9
        for n in ("to a person", "not checked", None, ""):
            self.assertEqual(invoice_status("clear", ok, bank="match", notes=n), "to check")
        self.assertEqual(invoice_status("on hold", ok, bank="match", notes="to a person"), "on hold")

class CreditNoteTests(unittest.TestCase):
    def test_a_credit_note_is_never_ready(self):
        ok = ["reader"] * 7
        self.assertEqual(invoice_status("clear", ok, "read", "match", "clear", "invoice"), "ready for payment")
        self.assertEqual(invoice_status("clear", ok, "read", "match", "clear", "credit note"), "to check")
        self.assertEqual(invoice_status("clear", ok, "read", "match", "clear", "Credit Note"), "to check")
        self.assertEqual(invoice_status("on hold", ok, "read", "match", "clear", "credit note"), "on hold")



class AddUpTests(unittest.TestCase):
    def test_amounts_add_up(self):
        self.assertTrue(amounts_add_up("8,911.68", "1,782.34", "10,694.02"))
        self.assertFalse(amounts_add_up("8,911.68", "1,782.34", "10,694.20"))
        self.assertTrue(amounts_add_up("£2,531.02", "£506.20", "3037.22"))
        self.assertIsNone(amounts_add_up("1.00", None, "2.00"))
        self.assertIsNone(amounts_add_up("1.00", "1.00", "<unreadable>"))


if __name__=="__main__": unittest.main()


class DoubtedTests(unittest.TestCase):
    def rec(self, conf, stage):
        return {"reader": {"value": "x", "confidence": conf}, "stage": stage}
    def test_doubted(self):
        self.assertTrue(doubted(self.rec(0.89, "second")))     # doubt that passed because the second read agreed
        self.assertTrue(doubted(self.rec(0.6, "opus")))
        self.assertTrue(doubted(self.rec(0.95, "person")))     # settled by a rule, e.g. net + VAT, still goes to a person
        self.assertTrue(doubted(self.rec(0.95, "not reached")))
        self.assertFalse(doubted(self.rec(0.9, "reader")))
        self.assertFalse(doubted(self.rec(0.99, "reader")))
    def test_outcome_words(self):
        self.assertTrue(to_check_outcome(self.rec(0.5, "person")).startswith("A person must"))
        self.assertTrue(to_check_outcome(self.rec(0.5, "second")).startswith("Settled"))


class NoReadingTests(unittest.TestCase):
    def test_reader_no_reading_goes_to_opus(self):
        self.assertEqual(after_second("currency", R("unreadable", .0), R("GBP", .99))[0], "opus")
        self.assertEqual(after_second("total", R("unreadable", .3), R("1,000.00", .95))[0], "opus")
        self.assertEqual(after_second("total", R("unreadable", .0), R("unreadable", .95))[0], "person")   # neither could read it
        self.assertEqual(after_second("total", R("unreadable", .0), None)[0], "person")                    # second read failed
        self.assertEqual(after_second("total", R("1,000.00", .3), R("1,200.00", .95))[0], "person")        # a real, different reading below 0.5 still goes to a person
    def test_opus_must_still_reach_0_9(self):
        r, g = R("unreadable", 0), R("GBP", .99)
        self.assertEqual(after_opus("currency", r, g, R("GBP", .95))[:2], ("pass", "second"))
        self.assertEqual(after_opus("currency", r, g, R("GBP", .8))[0], "person")
        self.assertEqual(after_opus("currency", r, g, R("EUR", .95))[0], "person")


class ThreeWayTotalTests(unittest.TestCase):
    """Net + VAT + printed total rule (decide.settle_total). Wording agreed with the desk 2026-11-25."""
    N = lambda self, v, st="reader": {"stage": st, "value": v}
    def settle(self, net, vat, readings, nst="reader", vst="second"):
        return settle_total(self.N(net, nst), self.N(vat, vst), readings)[0]
    def test_settles_when_both_certain_known_rate_and_digits_agree(self):
        from decimal import Decimal as D
        self.assertEqual(self.settle("5,748.40", "1,149.68", ["6,898.??", "unreadable"]), D("6898.08"))   # 20% of 5,748.40 = 1,149.68
        self.assertIsNone(self.settle("5,748.40", "1,149.68", ["6,897.??"]))   # the visible digits say 6,897: they disagree
        self.assertEqual(self.settle("1,000.00", "50.00", ["unreadable"]), D("1050.00"))                  # 5% rate
        self.assertEqual(self.settle("1,000.00", "200.00", ["1,2?0.00", None]), D("1200.00"))
    def test_net_or_vat_not_certain_never_settles(self):
        self.assertIsNone(self.settle("1,000.00", "200.00", ["unreadable"], nst="person"))
        self.assertIsNone(self.settle("1,000.00", "200.00", ["unreadable"], vst="person"))
        self.assertIsNone(self.settle("1,000.00", "200.00", ["unreadable"], vst="not reached"))
    def test_cut_off_pence_is_not_certain(self):     # AP-174 shape: net 6,543 and VAT 1,308 with the pence off the page
        self.assertIsNone(self.settle("6,543", "1,308", ["7,851", "unreadable"]))
        self.assertIsNone(self.settle("6,543.??", "1,308.??", ["7,851.??"]))
    def test_vat_must_be_a_known_rate_to_the_penny(self):
        self.assertIsNone(self.settle("1,000.00", "200.01", ["unreadable"]))
        self.assertIsNone(self.settle("1,000.00", "100.00", ["unreadable"]))   # 10% is not a known rate
        self.assertIsNone(self.settle("1,000.00", "150.00", ["unreadable"]))
    def test_a_visible_digit_that_disagrees_blocks_it(self):
        self.assertIsNone(self.settle("1,000.00", "200.00", ["1,300.00"]))
        self.assertIsNone(self.settle("1,000.00", "200.00", ["1,2?0.01"]))
        self.assertIsNone(self.settle("1,000.00", "200.00", ["1,200.00", "977.82"]))   # any one reading that disagrees
        self.assertIsNone(self.settle("1,000.00", "200.00", ["1,300"]))                 # whole pounds seen, and wrong
    def test_whole_pounds_only_agree_on_whole_pounds(self):
        from decimal import Decimal as D
        self.assertEqual(self.settle("6,543.20", "1,308.64", ["7,851"]), D("7851.84"))
    def test_european_figures(self):
        from decimal import Decimal as D
        self.assertEqual(self.settle("1.000,00", "200,00", ["1.2?0,00"]), D("1200.00"))
    def test_digits_agree(self):
        from decimal import Decimal as D
        self.assertTrue(digits_agree("unreadable", D("10.00")))
        self.assertTrue(digits_agree("not found", D("10.00")))
        self.assertTrue(digits_agree("9?3.87", D("983.87")))
        self.assertFalse(digits_agree("9?3.87", D("1983.87")))     # different length
    def test_rule_stage_counts_as_settled_for_status(self):
        ok = ["reader"] * 8 + ["rule"]
        self.assertEqual(invoice_status("clear", ok, bank="match", notes="clear"), "ready for payment")
        self.assertEqual(to_check_outcome({"stage": "rule"}).startswith("Settled by the net + VAT rule"), True)
        self.assertTrue(amounts_add_up("1,000.00", "200.00", "1,300.00") is False)   # a legible total that disagrees is still caught


class CurrencyRuleTests(unittest.TestCase):
    """Round 1 rule: reader unread + second read >= 0.90 + agrees with the supplier master -> settled. Otherwise a person."""
    def test_agreement_settles(self):                      # AP-072 shape
        self.assertEqual(settle_currency(R("unreadable", 0.0), R("GBP", .95), "GBP")[0], "GBP")
        self.assertEqual(settle_currency(R("unreadable", 0.0), R("EUR", .90), "EUR")[0], "EUR")   # 0.90 itself passes
        self.assertEqual(settle_currency(R("unreadable", 0.0), R("£", .99), "GBP")[0], "GBP")    # symbol normalises
    def test_mismatch_with_master_goes_to_a_person(self):
        self.assertIsNone(settle_currency(R("unreadable", 0.0), R("EUR", .99), "GBP")[0])
        self.assertIsNone(settle_currency(R("unreadable", 0.0), R("GBP", .99), "EUR")[0])
    def test_low_confidence_goes_to_a_person(self):
        self.assertIsNone(settle_currency(R("unreadable", 0.0), R("GBP", .89), "GBP")[0])
        self.assertIsNone(settle_currency(R("unreadable", 0.0), R("GBP", .5), "GBP")[0])
    def test_rule_does_not_stretch(self):
        self.assertIsNone(settle_currency(R("€", .7), R("GBP", .99), "GBP")[0])        # AP-185 shape: reader read something
        self.assertIsNone(settle_currency(R("unreadable", 0.0), R("GBP", .99), None)[0])      # supplier not settled / not on master
        self.assertIsNone(settle_currency(R("unreadable", 0.0), None, "GBP")[0])              # second read failed
        self.assertIsNone(settle_currency(R("unreadable", 0.0), R("unreadable", .99), "GBP")[0])
    def test_rule_stage_wording_and_status(self):
        rec = {"field": "currency", "stage": "rule", "reader": R("unreadable", 0.0)}
        self.assertTrue(to_check_outcome(rec).startswith("Settled by the currency rule"))
        self.assertEqual(invoice_status("clear", ["reader", "rule"], "read", "match", "clear"), "ready for payment")
