"""The ten questions of tests/ten_questions.json, and the two the server must turn away.

Each expected value in that file is first worked out here from the upstream tables
(or taken from the upstream repository's own hand-checked vectors), so a wrong
number in the file fails as loudly as a wrong number from a tool.
"""
import json
import os
import unittest

from dubai_rules_mcp import core, tables

HERE = os.path.dirname(os.path.abspath(__file__))
PKG = os.path.dirname(os.path.abspath(tables.__file__))


def load(*parts):
    with open(os.path.join(*parts), encoding="utf-8") as f:
        return json.load(f)


QUESTIONS = load(HERE, "ten_questions.json")
RULES = load(PKG, "_upstream", "dubai_property_rules", "rules.json")
EMIRATES = load(PKG, "data", "emirates_rules.json")
GLOSSARY = load(PKG, "data", "glossary.json")


def dig(obj, path):
    for key in path.split("."):
        obj = len(obj) if key == "#" else obj[int(key)] if isinstance(obj, list) else obj[key]
    return obj


def rule(rule_id):
    return next(r for r in RULES["rules"] if r["id"] == rule_id and r["effective_to"] is None)


def value(rule_id):
    return rule(rule_id)["value"]


def from_the_tables():
    """question number -> {path: value}, worked out without the server's code."""
    out = {}

    fee = rule("dld.transfer_fee")
    out[1] = {"rules.0.value": fee["value"],
              "rules.0.sources.0.publisher": RULES["sources"][fee["sources"][0]["id"]]["publisher"]}

    price, loan = 2000000, 1500000
    trustee = next(b["fee"] for b in value("dld.trustee_fee_sale") if price >= b.get("sale_value_gte", 0)
                   and price < b.get("sale_value_lt", float("inf")))
    small = value("dld.title_deed_fee") + value("dld.knowledge_fee") + value("dld.innovation_fee")
    total = (price * value("dld.transfer_fee") + small + value("dld.map_fee")["apartment_or_villa"]
             + trustee * (1 + value("uae.vat_rate"))
             + loan * value("dld.mortgage_registration_fee") + small)
    out[2] = {"answer.total_fees": round(total, 2)}

    ltv = next(b["ltv_max"] for b in value("cbuae.ltv") if b["buyer"] == "expatriate" and b["home"] == "first"
               and 3000000 < b.get("property_value_lt", float("inf")) and 3000000 > b.get("property_value_gt", 0))
    out[3] = {"answer.max_loan_to_value": ltv, "answer.max_loan": 3000000 * ltv,
              "answer.min_down_payment": 3000000 * (1 - ltv)}

    gap = round((100000 - 80000) / 100000 * 100)
    cap = next(b["max_increase"] for b in value("rent.increase_cap")
               if b.get("gap_min", 0) <= gap <= b.get("gap_max", 10 ** 9))
    out[4] = {"answer.max_increase_pct": cap, "answer.max_new_rent": 80000 * (1 + cap / 100)}

    sharjah = next(r for r in EMIRATES["records"] if r["emirate"] == "sharjah" and r["topic"] == "own.foreigners"
                   and r["status"] != "replaced")
    out[5] = {"rules.0.id": "sharjah." + sharjah["topic"], "rules.0.effective_from": sharjah["effective_from"]}

    order = [e["id"] for e in EMIRATES["emirates"]]
    out[6] = {"answer.by_emirate.#": len(order), "answer.by_emirate.0.emirate": order[0],
              "answer.by_emirate.6.emirate": order[6]}

    case = next(c for c in load(HERE, "upstream", "dubai-move-in-costs.vectors.json")["move_in_costs"]
                if c["input"] == {"annual_rent": 85000, "cheques": 4})
    out[7] = {"answer.before_keys." + k: case["expect"]["before_keys"][k] for k in ("total", "returned", "spent")}

    case = next(c for c in load(HERE, "upstream", "dubai-home-running-costs.vectors.json")["cases"]
                if c["fn"] == "dewa_bill" and c["args"] == [2500, 30])
    out[8] = {"answer.electricity.total": case["expect"]["electricity.total"],
              "answer.water.total": case["expect"]["water.total"]}

    term = next(t for t in GLOSSARY["terms"] if t["id"] == "musataha")
    out[9] = {"answer.terms.0.id": term["id"], "answer.terms.0.arabic": term["term_ar"]}

    case = next(c for c in load(HERE, "upstream", "makani.vectors.json")["decode"] if c["makani"] == "30032 95320")
    out[10] = {"answer.latitude": case["lat"], "answer.longitude": case["lon"]}
    return out


class TenQuestions(unittest.TestCase):
    def test_the_file_agrees_with_the_tables(self):
        derived = from_the_tables()
        self.assertEqual(len(QUESTIONS["answered"]), 10)
        for no, q in enumerate(QUESTIONS["answered"], 1):
            self.assertEqual(set(q["expect"]), set(derived[no]), q["question"])
            for path, want in q["expect"].items():
                self.assertAlmostEqual(want, derived[no][path], places=6, msg=q["question"]) \
                    if isinstance(want, float) else self.assertEqual(want, derived[no][path], q["question"])

    def test_ten_answers(self):
        for q in QUESTIONS["answered"]:
            with self.subTest(q["question"]):
                res = getattr(core, q["tool"])(**q["arguments"])
                self.assertIs(res["found"], True, res.get("reason"))
                for path, want in q["expect"].items():
                    self.assertEqual(dig(res, path), want, path)
                self.assertIn("Taza (https://taza.ae)", res["credit"])
                self.assertTrue(res["date_checked"])
                self.assertTrue(res.get("rules") or res.get("sources"))

    def test_two_turned_away(self):
        for q in QUESTIONS["turned_away"]:
            with self.subTest(q["question"]):
                res = getattr(core, q["tool"])(**q["arguments"])
                self.assertIs(res["found"], False)
                self.assertIn("No deal prices", res["scope"])
                self.assertNotIn("answer", res)
        prices = core.search_rules(QUESTIONS["turned_away"][0]["arguments"]["query"])
        self.assertIn("https://taza.ae", prices["hint"])


if __name__ == "__main__":
    unittest.main()
