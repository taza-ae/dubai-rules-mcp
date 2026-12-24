"""Every tool against the source tables.

The expected values are read here from the files copied from the upstream repositories
(their records and their own test vectors), never from the tool under test.
"""
import json
import os
import re
import unittest

from dubai_rules_mcp import core, tables

HERE = os.path.dirname(os.path.abspath(__file__))
PKG = os.path.dirname(os.path.abspath(tables.__file__))


def load(*parts):
    with open(os.path.join(*parts), encoding="utf-8") as f:
        return json.load(f)


def vectors(name):
    return load(HERE, "upstream", name)


def dig(obj, path):
    for key in path.split("."):
        obj = len(obj) if key == "#" else obj[int(key)] if isinstance(obj, list) else obj[key]
    return obj


RULES = load(PKG, "_upstream", "dubai_property_rules", "rules.json")
RUNNING = load(PKG, "_upstream", "dubai_home_running_costs", "data.json")
MOVE_IN = load(PKG, "_upstream", "dubai_move_in_costs", "data.json")
EMIRATES = load(PKG, "data", "emirates_rules.json")
GLOSSARY = load(PKG, "data", "glossary.json")
HISTORY = load(PKG, "data", "golden_visa_history.json")
ISO = re.compile(r"^\d{4}-\d{2}-\d{2}$")


class Frame(unittest.TestCase):
    """What every answer must carry: rule, official source, date checked, credit, taza.ae page."""

    def check(self, res, table=None):
        self.assertIs(res["found"], True, res.get("reason"))
        self.assertRegex(res["credit"], r"^Source: Taza \(https://taza\.ae\), [a-z-]+, (CC BY 4\.0|MIT)$")
        self.assertTrue(res["taza_page"].startswith("https://taza.ae/"), res["taza_page"])
        self.assertRegex(res["date_checked"], ISO)
        self.assertIn("not legal", res["not_advice"])
        cited = [s for r in res.get("rules", []) for s in r["sources"]] + res.get("sources", [])
        self.assertTrue(cited, "an answer must name at least one source")
        for s in cited:
            self.assertTrue(s["title"])
            self.assertTrue(s["url"].startswith("http"), s)
        for r in res.get("rules", []):
            self.assertRegex(r["checked"], ISO)
            self.assertTrue(r["taza_page"].startswith("https://taza.ae/"))
        if table:
            self.assertEqual(res["table"]["name"], table)
            self.assertIn(table, res["credit"])
            self.assertRegex(res["table"]["released"], ISO)

    def test_every_tool_is_framed(self):
        calls = [
            (core.get_rule, ("dld.transfer_fee",), "dubai-property-rules"),
            (core.dubai_purchase_costs, (1500000,), "dubai-property-rules"),
            (core.uae_mortgage_limits, (3000000,), "dubai-property-rules"),
            (core.golden_visa_property, (2500000,), "dubai-property-rules"),
            (core.emirate_property_rules, ("ajman",), "uae-emirates-property-rules"),
            (core.compare_emirates, ("rent.increase",), "uae-emirates-property-rules"),
            (core.dubai_rent_increase_cap, (80000, 100000), "dubai-property-rules"),
            (core.dubai_move_in_costs, (85000,), "dubai-move-in-costs"),
            (core.rent_cheque_schedule, (120000, "2027-01-01"), "dubai-rent-cheques"),
            (core.aed_amount_in_words, ("12500.50",), "dubai-rent-cheques"),
            (core.dubai_monthly_running_costs, (2500, 30), "dubai-home-running-costs"),
            (core.dubai_salik_toll, ("2026-12-14T08:15",), "dubai-home-running-costs"),
            (core.dubai_parking_zone, ("365C",), "dubai-home-running-costs"),
            (core.glossary_lookup, ("ejari",), "dubai-property-glossary"),
            (core.makani_to_coordinates, ("30032 95320",), "makani"),
            (core.coordinates_to_makani, (25.2646384, 55.3121655), "makani"),
            (core.uae_address, ("dxb",), "makani"),
        ]
        for fn, args, table in calls:
            with self.subTest(tool=fn.__name__):
                self.check(fn(*args), table)

    def test_search_and_coverage_are_framed(self):
        for res in (core.search_rules("ejari fee"), core.coverage()):
            self.assertIs(res["found"], True)
            self.assertIn("Taza (https://taza.ae)", res["credit"])
            self.assertRegex(res["date_checked"], ISO)
            self.assertTrue(res["taza_page"].startswith("https://taza.ae/"))
        for hit in core.search_rules("ejari fee")["answer"]["results"]:
            self.assertTrue(hit["source"]["url"].startswith("http"))


class PropertyRules(unittest.TestCase):
    V = vectors("dubai-property-rules.vectors.json")

    def cases(self, fn):
        return [c for c in self.V["cases"] if c["fn"] == fn and "expect" in c]

    def test_get_rule_returns_every_record_as_it_is_in_the_table(self):
        for rec in RULES["rules"]:
            on = rec["effective_from"] or self.V["on"]
            res = core.get_rule("dubai-property-rules:" + rec["id"], on=on)
            got = res["rules"][0]
            self.assertEqual(got.get("value"), rec["value"], rec["id"])
            self.assertEqual(got["checked"], rec["checked"])
            self.assertEqual(len(got["sources"]), len(rec["sources"]))
            for mine, theirs in zip(got["sources"], rec["sources"]):
                src = RULES["sources"][theirs["id"]]
                self.assertEqual((mine["title"], mine["url"], mine["where"]),
                                 (src["title"], src["url"], theirs["where"]))

    def test_get_rule_picks_the_version_in_force(self):
        old = core.get_rule("cbuae.ltv", on="2015-06-01")["rules"]
        new = core.get_rule("cbuae.ltv", on="2026-12-13")["rules"]
        self.assertEqual(len(old), 1)
        self.assertEqual(old[0]["effective_to"], "2020-04-07")
        self.assertEqual(new[0]["effective_from"], "2020-04-08")
        self.assertEqual(len(core.get_rule("cbuae.ltv")["rules"]), 2)
        self.assertIs(core.get_rule("cbuae.ltv", on="2001-01-01")["found"], False)

    def test_purchase_costs(self):
        cases = self.cases("purchase_costs")
        self.assertGreaterEqual(len(cases), 5)
        for c in cases:
            res = core.dubai_purchase_costs(*c["args"], **{"on": self.V["on"], **c.get("kwargs", {})})
            self.assertEqual(res["answer"]["total_fees"], c["expect"]["total"], c["why"])
            ids = {r["id"] for r in res["rules"]}
            self.assertTrue({l["rule"] for l in res["answer"]["lines"]} <= ids, "every line must have its rule")

    def test_a_loan_above_the_price_is_pointed_out(self):
        self.assertIn("larger than the price", core.dubai_purchase_costs(1000000, loan=2000000)["notes"][0])
        self.assertNotIn("larger than the price", core.dubai_purchase_costs(1000000, loan=800000)["notes"][0])

    def test_mortgage_limits(self):
        cases = self.cases("max_loan")
        self.assertGreaterEqual(len(cases), 5)
        for c in cases:
            res = core.uae_mortgage_limits(*c["args"], **{"on": self.V["on"], **c.get("kwargs", {})})
            for key, want in c["expect"].items():
                mine = {"ltv": "max_loan_to_value"}.get(key, key)
                if mine in res["answer"]:
                    self.assertEqual(res["answer"][mine], want, c.get("why"))
        caps = {c["id"]: c["value"] for c in core.uae_mortgage_limits(1000000)["answer"]["other_caps"]}
        for rec in RULES["rules"]:
            if rec["id"] in caps and rec["effective_to"] is None:
                self.assertEqual(caps[rec["id"]], rec["value"])
        self.assertIn("cbuae.tenor_max", caps)

    def test_rent_increase_cap(self):
        cases = self.cases("max_rent_increase")
        self.assertGreaterEqual(len(cases), 5)
        for c in cases:
            res = core.dubai_rent_increase_cap(*c["args"], on=self.V["on"])
            a = res["answer"]
            got = {"gap_pct": a["gap_below_average_pct"], "max_increase_pct": a["max_increase_pct"],
                   "max_new_rent": a["max_new_rent"]}
            for key, want in c["expect"].items():
                self.assertEqual(got[key], want, c.get("why"))

    def test_golden_visa(self):
        threshold = next(r["value"] for r in RULES["rules"] if r["id"] == "golden_visa.property_threshold")
        fees = next(r["value"] for r in RULES["rules"] if r["id"] == "golden_visa.fees")
        res = core.golden_visa_property(detail="full")
        short = core.golden_visa_property()
        self.assertEqual([r["change"] for r in short["answer"]["history"]], [r["change"] for r in HISTORY["timeline"]])
        self.assertEqual(res["answer"]["threshold_aed"], threshold)
        self.assertEqual(res["answer"]["fees_aed"], fees)
        self.assertEqual(res["answer"]["history"], HISTORY["timeline"])
        self.assertEqual(len(res["answer"]["not_confirmed_by_an_official_source"]), len(HISTORY["not_confirmed"]))
        for c in self.cases("golden_visa_eligible"):
            got = core.golden_visa_property(*c["args"], **{"on": self.V["on"], **c.get("kwargs", {})})["answer"]["check"]
            for key, want in c["expect"].items():
                self.assertEqual(got[key], want)
        self.assertIs(core.golden_visa_property(threshold)["answer"]["check"]["eligible"], True)
        self.assertIs(core.golden_visa_property(threshold - 1)["answer"]["check"]["eligible"], False)
        kinds = {row["source_type"] for row in res["answer"]["history"]}
        self.assertEqual(kinds, {"official", "press"})


class PastDates(unittest.TestCase):
    """A rule whose source gives no start date must not be applied to an earlier day in silence."""

    def test_golden_visa_in_2020_is_not_judged_by_todays_threshold(self):
        # in 2020 the property route asked for AED 5 million and gave 5 years (history, 24 Nov 2018)
        for value in (1000000, 2000000, 9000000):
            res = core.golden_visa_property(value, on="2020-01-01")
            self.assertIsNone(res["answer"]["check"]["eligible"])
            self.assertNotIn("threshold_aed", res["answer"])
            self.assertEqual(res["answer"]["rule_on_that_date"], "not held")
            self.assertTrue(any("AED 5M" in r["change"] for r in res["answer"]["history"]))
        checked = next(r["checked"] for r in RULES["rules"] if r["id"] == "golden_visa.property_threshold")
        self.assertIs(core.golden_visa_property(2000000, on=checked)["answer"]["check"]["eligible"], True)
        self.assertIs(core.golden_visa_property(2000000, on="last year")["found"], False)

    def test_undated_rules_are_named_when_the_question_is_about_the_past(self):
        for res in (core.dubai_purchase_costs(1000000, on="2015-06-01"), core.get_rule("golden_visa.validity", on="2019-01-01"),
                    core.dubai_move_in_costs(85000, on="2026-03-01")):
            self.assertTrue(any("give no start date" in n for n in res["notes"]), res["notes"])
        self.assertFalse(any("give no start date" in n for n in core.dubai_purchase_costs(1000000).get("notes", [])))

    def test_no_time_of_day_toll_before_it_began(self):
        self.assertIs(core.dubai_salik_toll("2025-01-30T08:00")["found"], False)
        self.assertIs(core.dubai_salik_toll("2025-01-31T08:00")["found"], True)
        self.assertEqual(core.dubai_salik_toll("2026-05-31T18:00")["answer"]["vat"], 0)
        self.assertGreater(core.dubai_salik_toll("2026-06-01T18:00")["answer"]["vat"], 0)


class Size(unittest.TestCase):
    """An agent pays for every byte it reads: the default answers stay small, the full ones are on request."""

    @staticmethod
    def size(res):
        return len(json.dumps(res, ensure_ascii=False).encode("utf-8"))

    def test_default_answers_are_short(self):
        for topic in EMIRATES["topics"]:
            res = core.compare_emirates(topic["id"])
            self.assertLess(self.size(res), 8000, topic["id"])
            for r in res["rules"]:
                whole = core.get_rule("uae-emirates-property-rules:" + r["id"])["rules"][0]
                self.assertEqual([s["url"] for s in r["sources"]], [s["url"] for s in whole["sources"][:1]],
                                 "short, but never without its source")
        for e in EMIRATES["emirates"]:
            self.assertLess(self.size(core.emirate_property_rules(e["id"])), 11000, e["id"])
        self.assertLess(self.size(core.golden_visa_property(2000000)), 15000)
        self.assertLess(self.size(core.uae_mortgage_limits(2000000)), 6000)

    def test_the_full_record_is_one_call_away(self):
        for r in core.compare_emirates("own.foreigners")["rules"]:
            whole = core.get_rule("uae-emirates-property-rules:" + r["id"])["rules"][0]
            self.assertEqual(whole["sources"][0]["url"], r["sources"][0]["url"])
            self.assertEqual("note" in whole, r.get("has_note", False))


class SevenEmirates(unittest.TestCase):
    def test_every_record_is_served_unchanged(self):
        by_place = {}
        for rec in EMIRATES["records"]:
            by_place.setdefault(rec["emirate"], []).append(rec)
        self.assertEqual(len(by_place), 8)  # seven emirates and the federal level
        for place, recs in by_place.items():
            res = core.emirate_property_rules(place, include_replaced=True, detail="full")
            got = {r["id"]: r for r in res["rules"]}
            self.assertEqual(set(got), {r["id"] for r in recs})
            for rec in recs:
                mine = got[rec["id"]]
                self.assertEqual(mine.get("value"), rec.get("value"))
                self.assertEqual(mine["summary"], rec["summary_en"])
                self.assertEqual(mine["status"], rec["status"])
                self.assertEqual(mine["checked"], rec["checked"])
                for s, ref in zip(mine["sources"], rec.get("sources", [])):
                    self.assertEqual(s["url"], EMIRATES["sources"][ref["id"]]["url"])

    def test_replaced_rules_are_left_out_unless_asked(self):
        res = core.emirate_property_rules("sharjah", topic="own.foreigners")
        self.assertEqual([r["id"] for r in res["rules"]], ["sharjah.own.foreigners"])
        both = core.emirate_property_rules("sharjah", topic="own.foreigners", include_replaced=True)
        self.assertEqual(len(both["rules"]), 2)

    def test_compare_has_one_row_per_emirate_for_every_topic(self):
        order = [e["id"] for e in EMIRATES["emirates"]]
        for topic in EMIRATES["topics"]:
            res = core.compare_emirates(topic["id"])
            self.assertEqual([row["emirate"] for row in res["answer"]["by_emirate"]], order, topic["id"])
            for row in res["answer"]["by_emirate"]:
                rec = next(r for r in EMIRATES["records"] if r["emirate"] == row["emirate"]
                           and r["topic"] == topic["id"] and r["status"] != "replaced")
                self.assertEqual(row["summary"], rec["summary_en"])

    def test_emirate_names_in_many_forms(self):
        for text, want in (("Sharjah", "sharjah"), ("AE-RK", "ras_al_khaimah"), ("أبوظبي", "abu_dhabi"),
                           ("umm al quwain", "umm_al_quwain"), ("uae", "uae")):
            self.assertEqual(core.emirate_property_rules(text)["answer"]["emirate"], want)
        self.assertIs(core.emirate_property_rules("Qatar")["found"], False)


class MoveIn(unittest.TestCase):
    V = vectors("dubai-move-in-costs.vectors.json")

    def test_move_in_costs(self):
        usable = 0
        for c in self.V["move_in_costs"]:
            args = dict(c["input"])
            if set(args) - {"annual_rent", "home", "furnished", "cheques", "broker", "commission_rate",
                            "deposit_rate", "ejari", "meter", "on"}:
                continue  # extras and renewal settings are not offered by the tool
            args["cheques_count"] = args.pop("cheques", 4)
            res = core.dubai_move_in_costs(**args)
            usable += 1
            for key in ("before_keys", "housing_fee_monthly", "year_one", "move_out"):
                if key in c["expect"]:
                    self.assertEqual(res["answer"][key], c["expect"][key], c["name"])
            ids = {r["id"] for r in res["rules"]}
            self.assertTrue({i["id"] for i in res["answer"]["items"]} <= ids)
        self.assertGreaterEqual(usable, 4)

    def test_items_cite_the_table(self):
        res = core.dubai_move_in_costs(85000)
        for r in res["rules"]:
            rec = next(i for i in MOVE_IN["items"] if i["id"] == r["id"] and i.get("effective_to") is None)
            self.assertEqual(r.get("value"), rec["value"])

    def test_bad_input(self):
        for bad in self.V["errors"]:
            args = dict(bad)
            if "cheques" in args:
                args["cheques_count"] = args.pop("cheques")
            if set(args) - {"annual_rent", "home", "cheques_count", "ejari", "meter"}:
                continue
            self.assertIs(core.dubai_move_in_costs(**args)["found"], False, bad)


class RunningCosts(unittest.TestCase):
    V = vectors("dubai-home-running-costs.vectors.json")

    def cases(self, fn):
        return [c for c in self.V["cases"] if c["fn"] == fn and "expect" in c]

    def test_bills(self):
        cases = self.cases("dewa_bill")
        self.assertGreaterEqual(len(cases), 3)
        for c in cases:
            kw = dict(c.get("kwargs", {}))
            if set(kw) - {"on", "include_meter_charges"}:
                continue
            res = core.dubai_monthly_running_costs(*c["args"], on=kw.get("on"),
                                                   include_meter_charges=kw.get("include_meter_charges", False))
            for path, want in c["expect"].items():
                if path == "total":
                    want_total = res["answer"]["electricity"]["total"] + res["answer"]["water"]["total"]
                    self.assertAlmostEqual(want_total, want, places=2, msg=c.get("why"))
                elif path.split(".")[0] in ("electricity", "water"):
                    self.assertEqual(dig(res["answer"], path), want, c.get("why"))

    def test_salik(self):
        cases = self.cases("salik_toll")
        self.assertGreaterEqual(len(cases), 3)
        for c in cases:
            res = core.dubai_salik_toll(*c["args"], **c.get("kwargs", {}))
            for path, want in c["expect"].items():
                self.assertEqual(dig(res["answer"], path), want, c.get("why"))

    def test_parking(self):
        cases = self.cases("parking_code")
        self.assertGreaterEqual(len(cases), 1)
        for c in cases:
            res = core.dubai_parking_zone(*c["args"])
            for path, want in c["expect"].items():
                self.assertEqual(dig(res["answer"], path), want, c.get("why"))
        fares = [t for t in RUNNING["tables"]["parking_tariffs"] if t["zone_letters"] == "C"]
        got = core.dubai_parking_zone("365C")["answer"]["fares"]
        self.assertEqual(len(got), len(fares))
        self.assertEqual(got[0]["non_peak"], float(fares[0]["non_peak_aed"]))
        self.assertIs(core.dubai_parking_zone("not a code")["found"], False)
        for letters in {t["zone_letters"] for t in RUNNING["tables"]["parking_tariffs"]}:
            res = core.dubai_parking_zone(letters.lower())
            rows = [t for t in RUNNING["tables"]["parking_tariffs"] if t["zone_letters"] == letters]
            self.assertEqual(sum(len(t["fares"]) for t in res["answer"]["tariffs"]), len(rows), letters)
        self.assertIn("C", core.dubai_parking_zone("ZZ")["zone_letters"])

    def test_parking_fares_follow_the_date(self):
        """VAT came on top of an unchanged tariff on 1 June 2026."""
        for code in ("365C", "C"):
            before, first = (core.dubai_parking_zone(code, on=day) for day in ("2026-05-31", "2026-06-01"))
            rows = [r["answer"].get("tariffs", [r["answer"]])[0]["fares"] for r in (before, first)]
            self.assertEqual((before["answer"]["vat_included"], first["answer"]["vat_included"]), (False, True))
            for old, new in zip(*rows):
                self.assertEqual(old["hours"], new["hours"])
                for key in ("non_peak", "peak"):
                    self.assertAlmostEqual(old[key] * 1.05, new[key], places=2)
                    self.assertEqual(old[key] * 2, round(old[key] * 2), "a fare before VAT is a round one")
            self.assertIn("without VAT", before["notes"][0])
            self.assertIn("with 5% VAT", first["notes"][0])
            for res in (before, first):
                self.assertIn("2026-06-01", res["notes"][0])
                self.assertIn("parkin.vat", [r["id"] for r in res["rules"]])
        one_hour = [f for f in core.dubai_parking_zone("AP", on="2026-05-15")["answer"]["tariffs"][0]["fares"] if f["hours"] == 1]
        self.assertEqual(one_hour, [{"hours": 1.0, "non_peak": 4.0, "peak": 6.0}])
        self.assertEqual(core.dubai_parking_zone("365C")["answer"]["on"], tables.today())
        # an answer about the past must not change the table the next answer is read from
        self.assertEqual(core.dubai_parking_zone("AP", on="2026-12-13"), core.dubai_parking_zone("AP", on="2026-12-13"))
        self.assertEqual(core.dubai_parking_zone("AP", on="2026-12-13")["answer"]["tariffs"][0]["fares"][1]["peak"], 6.3)
        # not on record: other zones before VAT, every zone before the present tariff
        for code, day in (("G", "2026-05-15"), ("365C", "2025-04-03")):
            res = core.dubai_parking_zone(code, on=day)
            self.assertIs(res["found"], False)
            self.assertIn(day, res["reason"])
            self.assertTrue(res["sources"])
        self.assertIs(core.dubai_parking_zone("365C", on="15.05.2026")["found"], False)

    def test_rules_cited_are_the_table_records(self):
        res = core.dubai_monthly_running_costs(2500, 30, annual_rent=90000, on="2026-12-13")
        ids = [r["id"] for r in res["rules"]]
        self.assertIn("dm.housing_fee", ids)
        self.assertEqual(len(ids), len(set(ids)), "one version of each tariff")
        for r in res["rules"]:
            match = [x for x in RUNNING["rules"] if x["id"] == r["id"] and x["value"] == r.get("value")]
            self.assertTrue(match, r["id"])


class Cheques(unittest.TestCase):
    def test_schedules(self):
        cases = vectors("dubai-rent-cheques.schedules.json")["cases"]
        used = 0
        for c in cases:
            args = dict(c["input"])
            if set(args) - {"rent", "start", "cheques", "term_months", "weekend", "deposit"} or "result" not in c:
                continue
            args["cheques_count"] = args.pop("cheques", 4)
            rent, start = args.pop("rent"), args.pop("start")
            res = core.rent_cheque_schedule(rent, start, **args)
            self.assertEqual(res["answer"]["rows"], c["result"]["rows"], c["input"])
            self.assertEqual(sum(r["amount_fils"] for r in res["answer"]["rows"]), c["result"]["rent_fils"])
            used += 1
        self.assertGreaterEqual(used, 15)

    def test_a_number_from_json_is_read_like_its_text(self):
        want = core.rent_cheque_schedule("100000", "2027-01-01")["answer"]
        for rent in (100000, 100000.0):
            self.assertEqual(core.rent_cheque_schedule(rent, "2027-01-01")["answer"], want)
        self.assertEqual(core.rent_cheque_schedule(99999.95, "2027-01-01", cheques_count=1)["answer"]["rent_fils"], 9999995)
        self.assertEqual(core.rent_cheque_schedule(100000, "2027-01-01", deposit=0.0)["answer"]["deposit"], None)
        self.assertIs(core.rent_cheque_schedule(100000.555, "2027-01-01")["found"], False)

    def test_amounts_in_words(self):
        cases = vectors("dubai-rent-cheques.amounts.json")["cases"]
        self.assertGreaterEqual(len(cases), 3000)
        for c in cases[::7]:
            res = core.aed_amount_in_words(c["amount"])
            self.assertEqual(res["answer"]["english"], c["en"], c["amount"])
            self.assertEqual(res["answer"]["arabic"], c["ar"], c["amount"])
            self.assertEqual(res["answer"]["fils"], c["fils"])
        self.assertIs(core.aed_amount_in_words("twelve")["found"], False)

    def test_sources_are_official(self):
        res = core.rent_cheque_schedule(120000, "2027-01-01")
        hosts = " ".join(s["url"] for s in res["sources"])
        for host in ("dlp.dubai.gov.ae", "dubailand.gov.ae", "centralbank.ae"):
            self.assertIn(host, hosts)


class Glossary(unittest.TestCase):
    def test_every_term_is_found_by_id_english_and_arabic(self):
        self.assertEqual(len(GLOSSARY["terms"]), GLOSSARY["count"])
        for t in GLOSSARY["terms"]:
            for query in (t["id"], t["term_en"], t["term_ar"]):
                res = core.glossary_lookup(query, limit=10)
                self.assertIs(res["found"], True, query)
                hit = [x for x in res["answer"]["terms"] if x["id"] == t["id"]]
                self.assertTrue(hit, "%s not found by %r" % (t["id"], query))
                self.assertEqual(hit[0]["arabic"], t["term_ar"])
                self.assertEqual(hit[0]["definition"], t["definition_en"])

    def test_source_is_the_one_in_the_table(self):
        t = next(x for x in GLOSSARY["terms"] if x["id"] == "musataha")
        res = core.glossary_lookup("musataha")
        self.assertEqual(res["answer"]["terms"][0]["defined_in"], t["defined_in"])
        self.assertIn({"title": t["source_ar"], "url": t["source_ar_url"], "where": t["defined_in"]}, res["sources"])

    def test_unknown_term(self):
        res = core.glossary_lookup("blockchain")
        self.assertIs(res["found"], False)
        self.assertIn("covered", res)


class Addresses(unittest.TestCase):
    V = vectors("makani.vectors.json")

    def test_decode(self):
        self.assertGreaterEqual(len(self.V["decode"]), 300)
        for c in self.V["decode"]:
            a = core.makani_to_coordinates(c["makani"])["answer"]
            if a["ambiguous"]:  # Hatta digits that also read as mainland desert: both readings are given
                a = next(x for x in a["candidates"] if (" %s " % c["square"]) in x["mgrs"])
            self.assertAlmostEqual(a["latitude"], c["lat"], delta=self.V["tolerance_deg"])
            self.assertAlmostEqual(a["longitude"], c["lon"], delta=self.V["tolerance_deg"])
            self.assertEqual(a["region"], "hatta" if c["hatta"] else "dubai")

    def test_encode(self):
        for c in self.V["encode"]:
            res = core.coordinates_to_makani(c["lat"], c["lon"])
            self.assertEqual(res["answer"]["makani"], c["makani"], c.get("note"))
            self.assertEqual(res["answer"]["mgrs"], c["mgrs"])

    def test_ambiguous_and_outside(self):
        for c in self.V["decode_ambiguous"]:
            a = core.makani_to_coordinates(c["makani"])["answer"]
            self.assertIs(a["ambiguous"], True)
            self.assertEqual(len(a["candidates"]), len(c["squares"]))
        for number in self.V["decode_outside"]:
            self.assertIs(core.makani_to_coordinates(number)["found"], False)
        abu_dhabi = core.coordinates_to_makani(24.4539, 54.3773)
        self.assertIs(abu_dhabi["found"], False)
        self.assertIn("only in the Emirate of Dubai", abu_dhabi["reason"])

    def test_links(self):
        for c in self.V["urls"]:
            self.assertEqual(core.makani_to_coordinates(c["makani"])["answer"]["official_map"], c["makani_url"])
        res = core.makani_to_coordinates("30032 95320")
        self.assertRegex(res["taza_page"], r"^https://taza\.ae/map/#@25\.26464,55\.31217,16z$")

    def test_address_layout(self):
        for c in self.V["format_address"]:
            f = c["fields"]
            res = core.uae_address(f["emirate"], building=f.get("building"), street=f.get("street"),
                                   area=f.get("area"), unit=f.get("unit"), makani_number=f.get("makani"),
                                   po_box=f.get("po_box"), name=f.get("name"), language=c["lang"])
            self.assertEqual(res["answer"]["lines"], c["out"])
        for c in self.V["emirate"]:
            if c.get("code"):
                self.assertEqual(core.uae_address(c["in"])["answer"]["emirate"]["code"], c["code"])
        self.assertEqual(core.uae_address("Dubai")["answer"]["postcode"]["value"], "")


if __name__ == "__main__":
    unittest.main()
