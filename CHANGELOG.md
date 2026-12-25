# Changes

## Not yet released

- Tables brought to dubai-property-rules 1.0.4, dubai-property-glossary 1.0.2 and dubai-golden-visa-line 1.1.2. The
  Dubai Land Department took its Golden Visa service page off dubailand.gov.ae (seen on 25 December 2026): the Golden
  Visa answers now name GDRFA Dubai's live page first and the Internet Archive's copy of the DLD page of 23 December
  2026, and the Arabic term is cited from GDRFA's page. No figure changed. The package on PyPI is still 0.1.2.

## 0.1.2

The rules and the tools are those of 0.1.1. The weekly check against the source repositories acts on changed tables only.
The release is archived on Zenodo, so that this work can be cited by DOI.

## 0.1.1

- `rent_cheque_schedule` works: in 0.1.0 it refused every rent, because a number sent as JSON reached the calculator as a float.
- Tables brought to the current commits of their repositories. The dead u.ae address behind the Sharjah rule is replaced, and the records no longer carry technical remarks such as the error code a page gave. In `uae-emirates-property-rules` 1.0.2 the notes say more plainly what was looked at where no official rule was found; no value, article or source changed with it.
- `golden_visa_property` with a past date no longer applies today's threshold to it: the official pages give no start date, so the answer is the history of the rule. Other tools name the rules whose start date is not stated when asked about the past. `dubai_salik_toll` gives no time-of-day toll for days before 31 January 2025.
- Search: "DLD fee", "رسوم نقل الملكية" and other everyday names in English and Arabic lead to the rule itself; the service charge of a building and taxes the tables do not hold are turned away with the right reason.
- `dubai_parking_zone` reads zone letters alone (`AP`) as well as a full code, and takes a date: before 1 June 2026 the fares are without VAT, and the answer says so.
- An argument a tool does not have is refused with the list of those it takes. Before, it was dropped in silence, so a date sent to a tool without dates brought the answer of today.
- Shorter answers by default for `compare_emirates` (from about 30 KB to under 8 KB), `emirate_property_rules`, `golden_visa_property` and `uae_mortgage_limits`; `detail="full"` returns whole records.
- A loan larger than the price is pointed out.
- Every tool is now tested over stdio, every record is searched for workshop words, and `tools/check_links.py` asks every cited address whether it still answers (`LINKS.md`).

## 0.1.0

First version.

- Nineteen read-only tools over eight tables: rules, purchase and mortgage, the seven emirates, rent, move-in
  costs, cheques, running costs, tolls and parking, the glossary, Makani numbers and addresses.
- Every answer carries the rule, its official source, the date checked, the table version and a credit line.
- A firm `found: false` answer for prices, rents, yields and anything else outside the tables.
- stdio transport; current protocol revision and the older handshake.
- Tables bundled at pinned commits, rebuilt by `tools/sync_upstream.py`.
