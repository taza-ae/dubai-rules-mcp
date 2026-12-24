"""The protocol side, through the SDK's own client connected in-process."""
import asyncio
import importlib.util
import json
import os
import re
import sys
import unittest

from mcp import Client

from dubai_rules_mcp import __version__, core, tables
from dubai_rules_mcp.server import server

HERE = os.path.dirname(os.path.abspath(__file__))
with open(os.path.join(HERE, "ten_questions.json"), encoding="utf-8") as f:
    QUESTIONS = json.load(f)

TOOLS = ["coverage", "search_rules", "get_rule", "dubai_purchase_costs", "uae_mortgage_limits",
         "golden_visa_property", "emirate_property_rules", "compare_emirates", "dubai_rent_increase_cap",
         "dubai_move_in_costs", "rent_cheque_schedule", "aed_amount_in_words", "dubai_monthly_running_costs",
         "dubai_salik_toll", "dubai_parking_zone", "glossary_lookup", "makani_to_coordinates",
         "coordinates_to_makani", "uae_address"]


def run(coro):
    return asyncio.run(coro)


async def with_client(fn, mode="auto"):
    async with Client(server, mode=mode, raise_exceptions=True) as client:
        return await fn(client)


class Protocol(unittest.TestCase):
    def test_tools_are_listed_in_a_fixed_order_and_read_only(self):
        async def go(client):
            return (await client.list_tools()).tools, (await client.list_tools(cache_mode="bypass")).tools
        first, again = run(with_client(go))
        self.assertEqual([t.name for t in first], TOOLS)
        self.assertEqual([t.name for t in again], TOOLS)
        for t in first:
            self.assertTrue(t.title, t.name)
            self.assertGreater(len(t.description), 60, t.name)
            self.assertIs(t.annotations.read_only_hint, True, t.name)
            self.assertIs(t.annotations.open_world_hint, False, t.name)
            self.assertIsNotNone(t.output_schema, t.name)
            self.assertNotRegex(t.name, r"price|yield|transaction|valuation|building")
            for name, prop in t.input_schema.get("properties", {}).items():
                self.assertTrue(prop.get("description"), "%s.%s has no description" % (t.name, name))

    def test_every_tool_has_logic_behind_it(self):
        for name in TOOLS:
            self.assertTrue(callable(getattr(core, name)), name)

    def test_server_says_what_it_is(self):
        async def go(client):
            return client.server_info, client.instructions
        info, instructions = run(with_client(go, mode="legacy"))
        self.assertEqual(info.name, "dubai-rules")
        self.assertEqual(info.version, __version__)
        self.assertIn("Not here: deal prices", instructions)
        self.assertIn("https://taza.ae", instructions)

    def test_ten_questions_in_both_protocol_modes(self):
        async def go(client):
            out = []
            for q in QUESTIONS["answered"] + QUESTIONS["turned_away"]:
                out.append(await client.call_tool(q["tool"], q["arguments"]))
            return out
        for mode in ("auto", "legacy"):
            results = run(with_client(go, mode=mode))
            for q, res in zip(QUESTIONS["answered"], results):
                self.assertFalse(res.is_error, q["question"])
                data = res.structured_content
                self.assertEqual(data, getattr(core, q["tool"])(**q["arguments"]), q["question"])
                self.assertIs(data["found"], True)
                # the text block is for clients that do not read structured content
                self.assertEqual(json.loads(res.content[0].text), data)
            for res in results[len(QUESTIONS["answered"]):]:
                self.assertFalse(res.is_error)
                self.assertIs(res.structured_content["found"], False)

    def test_wrong_arguments_are_refused_by_the_schema(self):
        async def go(client):
            return await client.call_tool("compare_emirates", {"topic": "prices"})
        with_error = None
        try:
            res = run(with_client(go))
        except Exception as e:  # the SDK may raise or return an error result; both are a refusal
            with_error = e
            res = None
        self.assertTrue(with_error is not None or res.is_error)

    def test_an_argument_a_tool_does_not_have_is_refused(self):
        """Dropped in silence, a date would bring the answer of today for a question about the past."""
        async def go(client):
            listed = (await client.list_tools()).tools
            out = []
            for name, args in (("compare_emirates", {"topic": "rent.increase", "on": "2020-01-01"}),
                               ("dubai_parking_zone", {"code": "365C", "date": "2026-05-15"}),
                               ("coverage", {"on": "2020-01-01"})):
                out.append(await client.call_tool(name, args))
            return listed, out
        for mode in ("auto", "legacy"):
            listed, results = run(with_client(go, mode=mode))
            for t in listed:
                self.assertIs(t.input_schema["additionalProperties"], False, t.name)
            for res in results:
                self.assertTrue(res.is_error)
                self.assertIn("has no argument", res.content[0].text)
            self.assertIn("It takes: code, on", results[1].content[0].text)

    def test_resources(self):
        async def go(client):
            listed = await client.list_resources()
            templates = await client.list_resource_templates()
            cov = await client.read_resource("dubai-rules://coverage")
            one = await client.read_resource("dubai-rules://rule/dld.transfer_fee")
            return listed, templates, cov, one
        listed, templates, cov, one = run(with_client(go))
        self.assertEqual([str(r.uri) for r in listed.resources], ["dubai-rules://coverage"])
        self.assertEqual([t.uri_template for t in templates.resource_templates], ["dubai-rules://rule/{rule_id}"])
        self.assertEqual(json.loads(cov.contents[0].text), core.coverage())
        self.assertEqual(json.loads(one.contents[0].text)["rules"][0]["value"], 0.04)


class ReadyToPublish(unittest.TestCase):
    """What PyPI and the registry show has to stand on its own, away from the repository."""

    ROOT = os.path.dirname(HERE)

    def read(self, name):
        with open(os.path.join(self.ROOT, name), encoding="utf-8") as f:
            return f.read()

    def test_one_version_everywhere(self):
        sys.path.insert(0, os.path.join(self.ROOT, "tools"))
        import bump
        found = {v for vs in bump.versions().values() for v in vs}
        self.assertEqual(found, {__version__}, bump.versions())
        self.assertIn("## %s\n" % __version__, self.read("CHANGELOG.md"))

    def test_readme_has_no_relative_address(self):
        text = self.read("README.md")
        relative = re.findall(r"\]\((?!https?://|mailto:)[^)]*\)", text) + re.findall(
            r"(?:src|srcset|href)=\"(?!https?://)[^\"]*\"", text)
        self.assertEqual(relative, [], "PyPI shows this page: a relative link or picture is dead there")

    def test_readme_names_files_that_exist(self):
        for path in re.findall(r"dubai-rules-mcp/(?:blob/)?main/([^)\"\s]+)", self.read("README.md")):
            self.assertTrue(os.path.exists(os.path.join(self.ROOT, path)), path)

    def test_the_link_check_finds_its_addresses(self):
        """The monthly check runs on its own: a name removed from core.py must fail here, not there."""
        spec = importlib.util.spec_from_file_location("check_links", os.path.join(self.ROOT, "tools", "check_links.py"))
        links = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(links)
        cited = links.addresses()
        self.assertGreater(len(cited), 150)
        vat = next(r for r in tables.RECORDS if r["id"] == "parkin.vat")
        for s in vat["sources"]:
            self.assertIn(s["url"], cited)

    def test_readme_lists_every_tool(self):
        listed = re.findall(r"(?m)^\| `([a-z_]+)` \|", self.read("README.md"))
        self.assertEqual([t for t in listed if t in TOOLS], TOOLS)


if __name__ == "__main__":
    unittest.main()
