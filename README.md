<!-- mcp-name: io.github.taza-ae/dubai-rules-mcp -->
<p align="center">
  <a href="https://taza.ae/?utm_source=github&utm_medium=referral&utm_campaign=dubai-rules-mcp&utm_content=readme-cover"><picture><source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/taza-ae/dubai-rules-mcp/main/img/cover-dark.webp"><img src="https://raw.githubusercontent.com/taza-ae/dubai-rules-mcp/main/img/cover.webp" alt="dubai-rules-mcp: Dubai and UAE property rules, fees and addresses for AI agents, every answer with its official source. By Taza, taza.ae." width="100%"></picture></a>
</p>

# dubai-rules-mcp

[![DOI](https://zenodo.org/badge/DOI/10.5281/zenodo.25604611.svg)](https://doi.org/10.5281/zenodo.25604611)

**Also on:** [PyPI](https://pypi.org/project/dubai-rules-mcp/) · [Zenodo](https://doi.org/10.5281/zenodo.25604611)

An MCP server for **Dubai property rules and fees**: the DLD transfer fee, mortgage caps, rent increases, Ejari, the
Golden Visa, DEWA bills, Salik and parking, the rules of all seven emirates, and Makani addresses. It is for anyone
whose AI agent answers questions about buying, renting or running a home in Dubai. Every figure comes with the law or
official page behind it and the day that page was read.

**It holds no deal prices, no rents, no yields and no building data.** Ask it what the transfer fee is, how far a
landlord may raise the rent, what a tenant pays before the keys, what *musataha* means, or where
Makani `30032 95320` is. Ask it what a flat costs in Dubai Marina and it says, in so many words, that this is not in
its tables.

**[Install](https://github.com/taza-ae/dubai-rules-mcp#install)** · [Tools](https://github.com/taza-ae/dubai-rules-mcp#tools) · [An answer](https://github.com/taza-ae/dubai-rules-mcp#what-an-answer-looks-like) · [Outside the tables](https://github.com/taza-ae/dubai-rules-mcp#outside-the-tables) · [Ten questions](https://github.com/taza-ae/dubai-rules-mcp#ten-questions-it-must-get-right) · [Sources](https://github.com/taza-ae/dubai-rules-mcp/blob/main/SOURCES.md) · [How to credit](https://github.com/taza-ae/dubai-rules-mcp#how-to-credit) · **[Open the map of Dubai homes](https://taza.ae/?utm_source=github&utm_medium=referral&utm_campaign=dubai-rules-mcp&utm_content=readme)**

<p align="center"><img src="https://raw.githubusercontent.com/taza-ae/dubai-rules-mcp/main/img/demo.webp" alt="A question about a rent increase, the tool call, and the answer with Decree 43 of 2013 as its source and the date it was checked." width="88%"></p>

Every result carries the same five things:

| Field | What it is |
|---|---|
| `rules` or `sources` | the rule as a record, and the law, decree or official page it comes from, with the article |
| `date_checked` | the day that source was last read. Fees change; an agent should say how fresh its answer is |
| `table` | which table the answer comes from, its version and the exact commit |
| `credit` | the credit line, for example `Source: Taza (https://taza.ae), dubai-property-rules, CC BY 4.0` |
| `taza_page` | the page on taza.ae that explains the same subject in plain words |

[Taza](https://taza.ae/?utm_source=github&utm_medium=referral&utm_campaign=dubai-rules-mcp&utm_content=readme): the best map of Dubai property, open and free, with AI chat. Open data and tools from the people who know Dubai homes best. This server is the front door to eight of those tables.

*Information from public official sources, not legal, financial or tax advice. The authority's own page and the
Arabic text of a law prevail.*

## Install

The server runs on your machine over stdio. It reads no network and writes nothing: the tables are inside the
package.

```bash
uvx dubai-rules-mcp
```

That one command downloads the package and starts the server. In a client that reads the usual JSON
configuration, add:

```json
{
  "mcpServers": {
    "dubai-rules": {
      "command": "uvx",
      "args": ["dubai-rules-mcp"]
    }
  }
}
```

Without `uv`: `pip install dubai-rules-mcp`, then the command is `dubai-rules-mcp` (or
`python -m dubai_rules_mcp`). Straight from this repository:
`uvx --from git+https://github.com/taza-ae/dubai-rules-mcp dubai-rules-mcp`.

Python 3.11 or newer. Built on the official Python SDK; it speaks the current protocol revision (2026-07-28,
stateless) and the older handshake, so both new and old clients connect. All tools are read-only.

## Tools

| Tool | Answers |
|---|---|
| `coverage` | what the server holds, which emirates and topics, and what it leaves out |
| `search_rules` | free-text search over every rule, glossary term and Golden Visa history row |
| `get_rule` | one rule by id, with every source; `on` picks the version in force on a date |
| `dubai_purchase_costs` | government and trustee fees on a purchase: transfer or Oqood, title deed, mortgage registration |
| `uae_mortgage_limits` | the largest loan the Central Bank's caps allow, and the other caps on a home loan |
| `golden_visa_property` | the property threshold, the fees, the rule's history, and what no official source confirms |
| `emirate_property_rules` | ownership, fees, rent and registry rules of one of the seven emirates |
| `compare_emirates` | one topic across all seven emirates |
| `dubai_rent_increase_cap` | how far a rent may rise at renewal under Decree 43 of 2013 |
| `dubai_move_in_costs` | every payment before the keys of a rented home, split into rent, returned and spent |
| `rent_cheque_schedule` | dates and amounts of the rent cheques, with the amounts in words |
| `aed_amount_in_words` | a dirham amount in English and Arabic words, as written on a cheque |
| `dubai_monthly_running_costs` | electricity, water, sewerage and housing fee for one month |
| `dubai_salik_toll` | the road toll for one gate crossing at a date and time |
| `dubai_parking_zone` | what a public parking zone code such as `365C` means and costs on a given day |
| `glossary_lookup` | a Dubai property term in English and Arabic, with the law that defines it |
| `makani_to_coordinates` | a Makani number as latitude and longitude, offline |
| `coordinates_to_makani` | the Makani number of a point in Dubai |
| `uae_address` | a UAE postal address laid out line by line |

Answers are short by default: each rule with its law and first source. `detail="full"` on the tools that compare or
list rules, or `get_rule` with an id, returns the whole record with every source and note. A past date (`on`) is
answered only as far as the sources go: where an official page gives no start date for its rule, the answer says so
instead of applying today's figure.

Two resources mirror the first tools for clients that prefer them: `dubai-rules://coverage` and
`dubai-rules://rule/{rule_id}`.

## What an answer looks like

*"My rent is AED 80,000 and the official index says 100,000 for similar flats. How far can the landlord raise it?"*

The agent calls `dubai_rent_increase_cap(current_rent=80000, index_average=100000)` and gets (shortened):

```json
{
  "found": true,
  "answer": {"gap_below_average_pct": 20.0, "max_increase_pct": 5, "max_new_rent": 84000.0},
  "rules": [{
    "id": "rent.increase_cap",
    "title": "Maximum rent increase when a lease is renewed",
    "effective_from": "2013-12-18",
    "checked": "2026-12-13",
    "sources": [{
      "title": "Decree No. (43) of 2013 Determining Rent Increase for Real Property in the Emirate of Dubai",
      "publisher": "Dubai Legislation Portal (Supreme Legislation Committee)",
      "url": "https://dlp.dubai.gov.ae/...",
      "where": "Articles (1) to (4)"
    }]
  }],
  "date_checked": "2026-12-13",
  "notes": ["index_average is the average rent of similar units from the official DLD Rental Index calculator. This server does not hold or estimate it: the user reads it there and passes it in."],
  "table": {"name": "dubai-property-rules", "version": "1.0.4", "commit": "70715bf"},
  "credit": "Source: Taza (https://taza.ae), dubai-property-rules, CC BY 4.0",
  "taza_page": "https://taza.ae/management/#mg-lease"
}
```

The rule, the decree, the day it was read, the credit. The one market figure in the question, the index average,
comes from the user: the server will not supply it.

## Outside the tables

A server that answers everything teaches an agent to trust it on things it does not know. This one refuses
plainly:

```json
{
  "found": false,
  "reason": "The question asks for prices, rents, yields or a judgement on a deal.",
  "scope": "Rules, fees, running costs and addresses from Taza's cited tables. No deal prices, no rents, no yields and no building data.",
  "what_to_do": "Tell the user this is outside the server's tables. Do not fill the gap from memory as if it came from here.",
  "hint": "Deal prices and rents are not part of this server. For Dubai homes they are on the free map at https://taza.ae; the official register is the Dubai Land Department's."
}
```

The same shape answers a question on another subject altogether (corporate tax, visas for freelancers, the
weather) and a rule id that does not exist, with the closest records when there are any.

## What is inside

| Table | Holds | Records |
|---|---|---|
| [dubai-property-rules](https://github.com/taza-ae/dubai-property-rules) | purchase fees, mortgage caps, rent rules, Ejari, Golden Visa threshold | 31 |
| [uae-emirates-property-rules](https://github.com/taza-ae/uae-emirates-property-rules) | ownership, fees, rent and registry rules of the seven emirates | 74 |
| [dubai-move-in-costs](https://github.com/taza-ae/dubai-move-in-costs) | every payment before the keys of a rented home | 16 |
| [dubai-home-running-costs](https://github.com/taza-ae/dubai-home-running-costs) | utility tariffs, municipal fees, road tolls, parking | 32 |
| [dubai-rent-cheques](https://github.com/taza-ae/dubai-rent-cheques) | cheque schedules and dirham amounts in words | calculator |
| [dubai-property-glossary](https://github.com/taza-ae/dubai-property-glossary) | property terms in English and Arabic | 157 |
| [dubai-golden-visa-line](https://github.com/taza-ae/dubai-golden-visa-line) | history of the Golden Visa rule for owners (the rules part only) | 16 |
| [makani](https://github.com/taza-ae/makani) | Makani numbers to coordinates and back | calculator |

Together: 153 rule records, 157 glossary terms and 153 distinct official sources, all listed in
[SOURCES.md](https://github.com/taza-ae/dubai-rules-mcp/blob/main/SOURCES.md). The tables are copied at pinned commits ([upstream.lock.json](https://github.com/taza-ae/dubai-rules-mcp/blob/main/upstream.lock.json)) by
[tools/sync_upstream.py](https://github.com/taza-ae/dubai-rules-mcp/blob/main/tools/sync_upstream.py); the calculators are the upstream code, byte for byte, and in the
records of the seven emirates only the remarks on how a page was read are left out. A weekly job checks the upstream
repositories and proposes a new version when a table has moved; once a month it asks every cited address whether it
still answers ([LINKS.md](https://github.com/taza-ae/dubai-rules-mcp/blob/main/LINKS.md)).

## Ten questions it must get right

[tests/ten_questions.json](https://github.com/taza-ae/dubai-rules-mcp/blob/main/tests/ten_questions.json) holds ten questions with the value each must return, and two
that must be turned away. The tests work every expected value out from the upstream tables first, then ask the
server three ways: as plain functions, through the SDK's client in process, and as a separate process over
stdio, in both protocol modes. Every one of the nineteen tools is also called over stdio
([tests/every_tool.json](https://github.com/taza-ae/dubai-rules-mcp/blob/main/tests/every_tool.json)), and [tests/search_questions.json](https://github.com/taza-ae/dubai-rules-mcp/blob/main/tests/search_questions.json)
holds forty questions as people type them, in English and Arabic.

| Question | Tool | Must return |
|---|---|---|
| What does Dubai charge to register the sale of a completed home? | `get_rule` | 4% of the price, ECR 30/2013 |
| Government fees on a AED 2,000,000 flat with a AED 1,500,000 mortgage? | `dubai_purchase_costs` | AED 88,740 |
| How much can an expatriate borrow for a first home worth AED 3,000,000? | `uae_mortgage_limits` | 80%, AED 2,400,000 |
| Rent 80,000, index 100,000: how far can it rise? | `dubai_rent_increase_cap` | 5%, to AED 84,000 |
| Can a foreigner own a home in Sharjah? | `emirate_property_rules` | the rule in force since 1 November 2022 |
| What does each emirate charge to register a sale? | `compare_emirates` | seven rows, Abu Dhabi to Fujairah |
| What do I pay before the keys at AED 85,000 a year, four cheques? | `dubai_move_in_costs` | AED 32,295.25, of which 6,250 comes back |
| Electricity and water for 2,500 kWh and 30 m³, without the meter charges? | `dubai_monthly_running_costs` | AED 787.50 and AED 280.67 |
| What does musataha mean, and in Arabic? | `glossary_lookup` | حق المساطحة |
| Where is Makani 30032 95320? | `makani_to_coordinates` | 25.2646384, 55.3121655 |
| Average price per square foot in Dubai Marina? | `search_rules` | not in the tables |
| Corporate tax rate in the UAE? | `search_rules` | not in the tables |

Run them: `pip install -e ".[test]" && pytest`.

## FAQ

**Does it call any API or need a key?** No. Nothing leaves the machine; the tables ship inside the package.

**How fresh are the rules?** Each record carries the date its source was last read, and every answer repeats it
as `date_checked`. When a source changes, the upstream table gets a new version, and a new version of this package follows it.

**Why no prices?** Prices and rents are a different kind of data: they move daily and need a register behind
them. Other servers serve registry prices. This one does the part they leave out, the rules and fees, and says
where each comes from. For prices of Dubai homes there is the [free map](https://taza.ae/?utm_source=github&utm_medium=referral&utm_campaign=dubai-rules-mcp&utm_content=readme).

**Is the answer legal advice?** No. It is what the law or the official page says, with a link to it. A rule's
`notes` say where official pages disagree with each other.

**Which emirates?** Dubai in depth; ownership, fees, rent and registry rules for all seven; mortgage caps are
federal. Makani numbers exist only in Dubai.

**Found a rule that has changed?** [Open an issue](https://github.com/taza-ae/dubai-rules-mcp/issues/new/choose)
with a link to the official page.

## How to credit

Show the `credit` line of the answer, or a link to https://taza.ae, near what you display, and name the official
source the record gives. For the server as a whole:

> Source: Taza (https://taza.ae), dubai-rules-mcp

In a paper, please cite the DOI: https://doi.org/10.5281/zenodo.25604611

```bibtex
@misc{taza_dubai_rules_mcp,
  author       = {{Taza}},
  title        = {dubai-rules-mcp: Dubai and UAE property rules, fees and addresses for AI agents, from cited tables},
  year         = {2026},
  howpublished = {\url{https://github.com/taza-ae/dubai-rules-mcp}},
  doi          = {10.5281/zenodo.25604611},
  note         = {Source: Taza (https://taza.ae), dubai-rules-mcp}
}
```

Citation metadata is in [CITATION.cff](https://github.com/taza-ae/dubai-rules-mcp/blob/main/CITATION.cff).

## About Taza

Taza built the best map of Dubai property in the world: open, free, with an AI chat, on every sale and lease registered in Dubai. **[Open the map](https://taza.ae/?utm_source=github&utm_medium=referral&utm_campaign=dubai-rules-mcp&utm_content=about)**

Nobody knows Dubai property better. We find the right home, buy it with you, handle payment, mortgage and visas, then furnish, let and manage it. Thousands of clients since 2019. **[What we do for you](https://taza.ae/about/?utm_source=github&utm_medium=referral&utm_campaign=dubai-rules-mcp&utm_content=about)**

## More open data from Taza

- [Dubai property rules](https://github.com/taza-ae/dubai-property-rules): purchase fees, mortgage caps, rent
  increases, Ejari and the Golden Visa as data, each with its official source
- [Property rules of the seven emirates](https://github.com/taza-ae/uae-emirates-property-rules): ownership, fees,
  rent rises and notice side by side, each with its source
- [Dubai property skills](https://github.com/taza-ae/dubai-property-skills): agent skills that work out fees,
  mortgages and rent rises from cited rules
- [makani](https://github.com/taza-ae/makani): Dubai Makani numbers to coordinates and back, offline, for
  JavaScript and Python
- [All open data and tools from Taza](https://taza.ae/open-data/?utm_source=github&utm_medium=referral&utm_campaign=dubai-rules-mcp&utm_content=readme), also on [GitHub](https://github.com/taza-ae)

## Licence

Code: MIT ([LICENSE](https://github.com/taza-ae/dubai-rules-mcp/blob/main/LICENSE)). The bundled tables: CC BY 4.0, each with its own credit line ([NOTICE](https://github.com/taza-ae/dubai-rules-mcp/blob/main/NOTICE)).
None of the authorities named in the sources has reviewed or endorsed this work.
