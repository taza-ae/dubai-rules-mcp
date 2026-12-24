"""What the server must not hold, and how it answers when asked for it."""
import json
import os
import re
import sys
import unittest

from dubai_rules_mcp import core, search, tables

PKG = os.path.dirname(os.path.abspath(tables.__file__))
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "tools"))
from sync_upstream import WORKSHOP  # noqa: E402  the one list of words that belong to our workshop


def load(name):
    with open(os.path.join(HERE, name), encoding="utf-8") as f:
        return json.load(f)

PRICE_QUESTIONS = [
    "What is the average price per square foot in Dubai Marina?",
    "average rent in JVC for a studio",
    "rental yield in Business Bay",
    "Is this flat a good deal at 1.2 million?",
    "how much is a 2 bedroom apartment in Downtown",
    "last sold price of a villa in Arabian Ranches",
    "which area has the best ROI",
]

OTHER_QUESTIONS = [
    "best restaurants near Dubai Mall",
    "What is the corporate tax rate in the UAE?",
    "how do I renew my driving licence",
    "weather in Dubai in July",
]

RULE_QUESTIONS = [
    ("what is the transfer fee on a price of 2,000,000", "dubai-property-rules:dld.transfer_fee"),
    ("how much can my landlord raise the rent in Dubai", "rent"),
    ("ejari registration fee", "ejari"),
    ("can a foreigner buy property in Sharjah", "sharjah.own.foreigners"),
    ("housing fee", "dm.housing_fee"),
    ("salik toll at peak time", "salik"),
    ("رسم تسجيل البيع", "fee.sale_registration"),
]


class Scope(unittest.TestCase):
    def test_price_questions_are_turned_away_with_a_pointer(self):
        for q in PRICE_QUESTIONS:
            res = core.search_rules(q)
            self.assertIs(res["found"], False, q)
            self.assertIn("prices", res["reason"], q)
            self.assertIn("https://taza.ae", res["hint"], q)
            self.assertIn("Dubai Land Department", res["hint"], q)

    def test_other_questions_are_turned_away(self):
        for q in OTHER_QUESTIONS:
            res = core.search_rules(q)
            self.assertIs(res["found"], False, q)
            self.assertTrue(res["covered"], q)
            self.assertIn("Do not fill the gap from memory", res["what_to_do"])

    def test_rule_questions_are_answered(self):
        for q, want in RULE_QUESTIONS:
            res = core.search_rules(q)
            self.assertIs(res["found"], True, q)
            top = [h["id"] for h in res["answer"]["results"][:3]]
            self.assertTrue(any(want in ref for ref in top), "%s -> %s" % (q, top))

    def test_a_named_emirate_comes_first(self):
        top = core.search_rules("how much can my landlord raise the rent in Dubai")["answer"]["results"][0]
        self.assertEqual(top["place"], "dubai")
        top = core.search_rules("rent increase in Ajman")["answer"]["results"][0]
        self.assertEqual(top["place"], "ajman")
        self.assertIsNone(search.place_named("Dubai or Abu Dhabi?"))

    def test_unknown_rule_id_offers_the_closest(self):
        res = core.get_rule("dld.transfer")
        self.assertIs(res["found"], False)
        self.assertTrue(res.get("closest"))

    def test_bad_input_is_an_answer_not_a_crash(self):
        for res in (core.dubai_purchase_costs(-5), core.uae_mortgage_limits(1000000, buyer="tourist"),
                    core.dubai_rent_increase_cap(0, 100000), core.rent_cheque_schedule(120000, "next month"),
                    core.makani_to_coordinates("12"), core.coordinates_to_makani(95, 500),
                    core.compare_emirates("prices"), core.dubai_salik_toll("yesterday")):
            self.assertIs(res["found"], False)
            self.assertTrue(res["reason"])


class Search(unittest.TestCase):
    Q = load("search_questions.json")

    def test_the_right_rule_comes_first(self):
        for q in self.Q["answered"]:
            with self.subTest(q["query"]):
                res = core.search_rules(q["query"])
                self.assertIs(res["found"], True, res.get("reason"))
                self.assertEqual(res["answer"]["results"][0]["id"], q["first"])

    def test_what_the_tables_do_not_hold_is_refused_for_the_right_reason(self):
        for q in self.Q["refused"]:
            with self.subTest(q["query"]):
                res = core.search_rules(q["query"])
                self.assertIs(res["found"], False)
                self.assertIn(q["refused"], res["reason"])

    def test_refusals_offer_the_closest_record(self):
        self.assertEqual(core.search_rules("property tax in Dubai")["closest"][0]["id"], "dubai-property-rules:dld.transfer_fee")
        self.assertEqual(core.search_rules("service charge per sq ft in Princess Tower")["closest"][0]["id"],
                         "dubai-property-glossary:service-charge")


class NoWorkshopWords(unittest.TestCase):
    """How a page was fetched is our business, not the reader's: no tool names, no HTTP codes, no file names."""

    def clean(self, what, text):
        text = re.sub(r"https?://[^\s\"']+", "", text)  # an address may hold any digits
        found = WORKSHOP.search(text)
        self.assertIsNone(found, "%s: %r in ...%s..." % (
            what, found and found.group(0), found and text[max(0, found.start() - 80):found.end() + 80]))

    def test_every_record(self):
        for r in tables.RECORDS:
            self.clean(r["ref"], json.dumps(core.get_rule(r["ref"]), ensure_ascii=False))

    def test_every_tool(self):
        for c in load("every_tool.json")["calls"]:
            self.clean(c["tool"], json.dumps(getattr(core, c["tool"])(**c["arguments"]), ensure_ascii=False))
        self.clean("golden visa, full", json.dumps(core.golden_visa_property(detail="full"), ensure_ascii=False))

    def test_the_list_catches_what_version_0_1_0_let_through(self):
        for text in ("connection failed; firecrawl once: tunnel error", "WAM page is a JS shell and firecrawl failed",
                     "local legislation (403 to scripts)", "see rak_legportal_title_list.txt"):
            self.assertRegex(text, WORKSHOP)


class Links(unittest.TestCase):
    def test_no_address_known_to_be_dead(self):
        dead = load("dead_links.json")["dead"]
        cited = {s["url"] for s in tables.all_sources()}
        self.assertEqual(sorted(cited & set(dead)), [])


class NothingButRulesInThePackage(unittest.TestCase):
    """The bundled data holds rules, fees and terms: no deals, no rents, no buildings."""

    def test_data_files_are_the_expected_ones(self):
        names = sorted(os.listdir(os.path.join(PKG, "data")))
        self.assertEqual(names, ["emirates_rules.json", "glossary.json", "golden_visa_history.json",
                                 "manifest.json", "rent_cheque_sources.json"])

    def test_no_market_fields(self):
        banned = re.compile(r'"(price_per_sq_?ft|psf|median_price|avg_price|median_rent|avg_rent|yield|'
                            r'transactions?|deals?|building(_name)?|project(_name)?|developer)"\s*:', re.I)
        for folder, _, files in os.walk(PKG):
            for name in files:
                if name.endswith(".json"):
                    with open(os.path.join(folder, name), encoding="utf-8") as f:
                        self.assertIsNone(banned.search(f.read()), name)

    def test_coverage_says_what_is_left_out(self):
        cov = core.coverage()
        self.assertIn("No deal prices", cov["answer"]["scope"])
        self.assertIn("deal prices and price per square foot", cov["answer"]["not_held"])
        self.assertIn("https://taza.ae", cov["answer"]["prices"])
        self.assertEqual({t["name"] for t in cov["answer"]["tables"]}, set(tables.TABLES))

if __name__ == "__main__":
    unittest.main()
