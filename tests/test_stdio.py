"""The real thing: the server started as a separate process and asked over stdio."""
import asyncio
import json
import os
import sys
import unittest

from mcp import Client, StdioServerParameters

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(os.path.dirname(HERE), "src")
with open(os.path.join(HERE, "ten_questions.json"), encoding="utf-8") as f:
    QUESTIONS = json.load(f)
with open(os.path.join(HERE, "every_tool.json"), encoding="utf-8") as f:
    EVERY_TOOL = json.load(f)["calls"]


def dig(obj, path):
    for key in path.split("."):
        obj = len(obj) if key == "#" else obj[int(key)] if isinstance(obj, list) else obj[key]
    return obj


def params():
    env = dict(os.environ)
    env["PYTHONPATH"] = SRC + os.pathsep + env.get("PYTHONPATH", "")
    return StdioServerParameters(command=sys.executable, args=["-m", "dubai_rules_mcp"], env=env)


async def ask(mode):
    async with Client(params(), mode=mode) as client:
        tools = await client.list_tools()
        answers = []
        for q in QUESTIONS["answered"] + QUESTIONS["turned_away"]:
            answers.append(await client.call_tool(q["tool"], q["arguments"]))
        return client.protocol_version, tools.tools, answers


class OverStdio(unittest.TestCase):
    def check(self, mode):
        version, tools, answers = asyncio.run(ask(mode))
        self.assertEqual(len(tools), 19)
        good = 0
        for q, res in zip(QUESTIONS["answered"], answers):
            self.assertFalse(res.is_error, q["question"])
            data = res.structured_content
            self.assertIs(data["found"], True, q["question"])
            for path, want in q["expect"].items():
                self.assertEqual(dig(data, path), want, "%s: %s" % (q["question"], path))
            self.assertIn("Taza (https://taza.ae)", data["credit"])
            self.assertTrue(data["taza_page"].startswith("https://taza.ae/"))
            self.assertRegex(data["date_checked"], r"^\d{4}-\d{2}-\d{2}$")
            good += 1
        self.assertEqual(good, 10)
        for q, res in zip(QUESTIONS["turned_away"], answers[10:]):
            self.assertIs(res.structured_content["found"], False, q["question"])
        return version

    def test_ten_questions_current_protocol(self):
        version = self.check("auto")
        self.assertGreaterEqual(version, "2026-07-28")

    def test_ten_questions_handshake_clients(self):
        version = self.check("legacy")
        self.assertLess(version, "2026-07-28")


    def test_every_tool_answers_over_stdio(self):
        """Arguments travel as JSON here, so a number the schema turns into a float is seen as the tool sees it."""
        async def go():
            async with Client(params()) as client:
                names = [t.name for t in (await client.list_tools()).tools]
                return names, [await client.call_tool(c["tool"], c["arguments"]) for c in EVERY_TOOL]
        names, results = asyncio.run(go())
        self.assertEqual(set(names), {c["tool"] for c in EVERY_TOOL}, "every tool needs a call in every_tool.json")
        for call, res in zip(EVERY_TOOL, results):
            with self.subTest(call["tool"], arguments=call["arguments"]):
                self.assertFalse(res.is_error, res.content)
                data = res.structured_content
                self.assertIs(data["found"], True, data.get("reason"))
                for path, want in call["expect"].items():
                    self.assertEqual(dig(data, path), want, path)


if __name__ == "__main__":
    unittest.main()
