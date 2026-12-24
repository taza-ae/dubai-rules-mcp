"""The protocol side: the tools of core.py offered over the Model Context Protocol.

Kept thin. Each tool here is a typed signature and a description for the agent; the
work is in core.py. The server reads no network and writes nothing: every answer
comes from the tables bundled in the package.
"""
from typing import Annotated, Any, Literal, Optional

from mcp.server import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import ToolAnnotations
from pydantic import Field

from . import __version__, core, tables

INSTRUCTIONS = """\
Dubai and UAE property rules, fees, running costs and addresses, from Taza's published, cited tables.

Use these tools for: what a rule says, what a fee is, what a purchase or a move-in costs in fees, what a \
landlord may do at renewal, how the seven emirates differ, what a Dubai property term means in English and \
Arabic, and turning a Dubai Makani number into coordinates or back.

Not here: deal prices, price per square foot, rents, yields, buildings, projects or developers. For those, \
say so; the free map at https://taza.ae shows prices and rents of Dubai homes.

When you answer from a tool result:
- give the rule and name the official source in 'rules' or 'sources', with its link;
- say when it was checked ('date_checked'), because fees change;
- keep the 'credit' line and link the 'taza_page';
- if 'found' is false, tell the user the question is outside these tables. Do not fill the gap from memory \
as if it came from here.
- 'notes' say where official pages disagree or a figure is custom, not law. Pass that on.

This is information from public sources, not legal, financial or tax advice.
"""


class Server(MCPServer):
    """Refuses an argument a tool does not have. The library drops such an argument without a word, and a question
    about a past day would then get the answer of today."""

    async def list_tools(self):
        tools = await super().list_tools()
        for t in tools:
            t.input_schema = dict(t.input_schema, additionalProperties=False)
        return tools

    async def call_tool(self, name, arguments, context=None):
        known = next((t.input_schema.get("properties", {}) for t in await super().list_tools() if t.name == name), None)
        extra = sorted(set(arguments) - set(known)) if known is not None else []
        if extra:
            raise ToolError("%s has no argument %s. It takes: %s." % (
                name, ", ".join(repr(a) for a in extra), ", ".join(known) or "none"))
        return await super().call_tool(name, arguments, context)


server = Server(
    name="dubai-rules",
    title="Dubai rules by Taza",
    description="Dubai and UAE property rules, fees, running costs and addresses from cited tables. No prices.",
    instructions=INSTRUCTIONS,
    website_url="https://taza.ae/",
    version=__version__,
    log_level="WARNING",
)

READ_ONLY = ToolAnnotations(read_only_hint=True, destructive_hint=False, idempotent_hint=True, open_world_hint=False)

Result = dict[str, Any]
OnDate = Annotated[Optional[str], Field(
    description="Date as YYYY-MM-DD to use the rules in force that day. Leave out for today.")]
Emirate = Literal["abu_dhabi", "dubai", "sharjah", "ajman", "umm_al_quwain", "ras_al_khaimah", "fujairah", "uae"]
Detail = Annotated[Literal["short", "full"], Field(
    description="'short' keeps the answer small: each rule with its law and first source. 'full' returns whole "
                "records with every source and note.")]
Topic = Literal["own.foreigners", "fee.sale_registration", "fee.mortgage_registration", "rent.increase",
                "rent.change_notice", "rent.eviction_notice", "rent.registration", "body.register", "body.disputes"]


def tool(title):
    return server.tool(title=title, annotations=READ_ONLY, structured_output=True)


@tool("What this server covers")
def coverage() -> Result:
    """List the tables behind this server, their topics and release dates, and what is not held
    (prices, rents, yields, buildings). Call it first when unsure whether a question fits."""
    return core.coverage()


@tool("Search the rules")
def search_rules(
    query: Annotated[str, Field(description="The question or the name of a fee, rule or term, in English or Arabic.")],
    place: Annotated[Optional[Emirate], Field(description="Limit to one emirate, or 'uae' for federal rules.")] = None,
    limit: Annotated[int, Field(ge=1, le=15, description="How many results.")] = 6,
) -> Result:
    """Search every rule, fee, cost item, glossary term and Golden Visa history row by words.
    Returns short results with ids; get_rule gives the full record. A question about prices, rents or
    whether a deal is good returns found=false: those are not in the tables."""
    return core.search_rules(query, place=place, limit=limit)


@tool("One rule with its sources")
def get_rule(
    rule_id: Annotated[str, Field(description="A rule id such as 'dld.transfer_fee', or 'table:id' from a search result.")],
    on: OnDate = None,
) -> Result:
    """The full record of one rule: value, who it applies to, the date it applies from, the official
    source with article or section, an archived copy where one exists, and the date it was checked.
    A rule that changed keeps its id; 'on' picks the version in force on a date."""
    return core.get_rule(rule_id, on=on)


@tool("Fees to register a purchase in Dubai")
def dubai_purchase_costs(
    price: Annotated[float, Field(gt=0, description="Sale value in AED, given by the user.")],
    loan: Annotated[float, Field(ge=0, description="Mortgage amount in AED; 0 for a cash purchase.")] = 0,
    off_plan: Annotated[bool, Field(description="True for a first sale by a developer, registered in Oqood.")] = False,
    property_kind: Annotated[Literal["apartment_or_villa", "land_unified_map", "land_outside_dm"],
                             Field(description="Sets the map fee.")] = "apartment_or_villa",
    mortgage_same_day: Annotated[bool, Field(
        description="Completed homes: the mortgage is registered on the day of the sale.")] = True,
    on: OnDate = None,
) -> Result:
    """Dubai Land Department and trustee fees on buying a home in Dubai, line by line with the rule
    behind each line: transfer or Oqood fee, title deed, map, knowledge and innovation fees, trustee
    fee with VAT, and mortgage registration when there is a loan. Agency, bank and developer charges
    are not included. The price is the user's own figure; the server holds no prices."""
    return core.dubai_purchase_costs(price, loan=loan, off_plan=off_plan, property_kind=property_kind,
                                     mortgage_same_day=mortgage_same_day, on=on)


@tool("Mortgage caps in the UAE")
def uae_mortgage_limits(
    price: Annotated[float, Field(gt=0, description="Property value in AED, given by the user.")],
    buyer: Annotated[Literal["expatriate", "uae_national"], Field(description="Who borrows.")] = "expatriate",
    first_home: Annotated[bool, Field(description="First home to live in; False for a second home or investment.")] = True,
    off_plan: Annotated[bool, Field(description="Property still under construction.")] = False,
    on: OnDate = None,
    detail: Detail = "short",
) -> Result:
    """The largest home loan the Central Bank of the UAE allows for this buyer and property, the
    smallest down payment, and the other caps on a mortgage (term, age, debt burden, income multiple,
    early settlement fee). Federal rules: they apply in all seven emirates."""
    return core.uae_mortgage_limits(price, buyer=buyer, first_home=first_home, off_plan=off_plan, on=on,
                                    detail=detail)


@tool("Golden Visa through property")
def golden_visa_property(
    total_value: Annotated[Optional[float], Field(
        gt=0, description="Value in AED of the applicant's qualifying property in Dubai, to check against the threshold.")] = None,
    own_share_value: Annotated[Optional[float], Field(
        gt=0, description="For jointly owned property: the value of the applicant's own share.")] = None,
    on: Annotated[Optional[str], Field(
        description="Date as YYYY-MM-DD. The official pages give no start date for today's rule, so for a past date the "
                    "answer is the history of the rule, not a check against the threshold. Leave out for today.")] = None,
    detail: Detail = "short",
) -> Result:
    """The rule for the 10-year residence permit through owning property in Dubai: the threshold, the
    conditions (several properties, mortgage, joint ownership), the fees, how the rule changed since
    2018, and the points no official source confirms. Official and press sources are kept apart."""
    return core.golden_visa_property(total_value=total_value, own_share_value=own_share_value, on=on, detail=detail)


@tool("Property rules of one emirate")
def emirate_property_rules(
    emirate: Annotated[Emirate, Field(description="The emirate, or 'uae' for the federal rules.")],
    topic: Annotated[Optional[Topic], Field(description="One of the nine questions; leave out for all of them.")] = None,
    include_replaced: Annotated[bool, Field(description="Also return rules no longer in force.")] = False,
    detail: Annotated[Optional[Literal["short", "full"]], Field(
        description="Leave out for whole records on one topic and short ones on all topics; 'full' or 'short' to choose.")] = None,
) -> Result:
    """Who may own property and where, the fees to register a sale and a mortgage, rent increase and
    notice rules, tenancy registration, and the authorities for registration and rent disputes, for
    one of the seven emirates, each with the law and article. Dubai's rules do not apply elsewhere."""
    return core.emirate_property_rules(emirate, topic=topic, include_replaced=include_replaced, detail=detail)


@tool("Compare the seven emirates")
def compare_emirates(
    topic: Annotated[Topic, Field(description="The question to compare.")],
    detail: Detail = "short",
) -> Result:
    """One question answered for all seven emirates side by side, for example the fee to register a
    sale or how far a landlord may raise the rent. A 'gap' status means no readable official source
    was found for that emirate, not that there is no rule."""
    return core.compare_emirates(topic, detail=detail)


@tool("Rent increase cap in Dubai")
def dubai_rent_increase_cap(
    current_rent: Annotated[float, Field(gt=0, description="Yearly rent now, in AED.")],
    index_average: Annotated[float, Field(
        gt=0, description="Average yearly rent of similar units from the official DLD Rental Index calculator, "
                          "read there by the user. The server does not hold it.")],
    on: OnDate = None,
) -> Result:
    """The highest rent a Dubai landlord may ask when a lease is renewed, under Decree No. 43 of 2013:
    the gap to the official index average sets a maximum increase of 0, 5, 10, 15 or 20 percent."""
    return core.dubai_rent_increase_cap(current_rent, index_average, on=on)


@tool("Costs of moving into a rented home in Dubai")
def dubai_move_in_costs(
    annual_rent: Annotated[float, Field(gt=0, description="Yearly rent in AED, given by the user.")],
    home: Annotated[Literal["flat", "villa"], Field(description="Sets the utility deposit.")] = "flat",
    furnished: Annotated[bool, Field(description="Sets the customary security deposit.")] = False,
    cheques_count: Annotated[int, Field(ge=1, le=24, description="Number of rent cheques; the first is paid before the keys.")] = 4,
    broker: Annotated[bool, Field(description="False when renting directly from the owner.")] = True,
    commission_rate: Annotated[float, Field(ge=0, le=1, description="Broker's commission as a share of the yearly rent.")] = 0.05,
    deposit_rate: Annotated[Optional[float], Field(
        ge=0, le=1, description="The contract's security deposit as a share of the rent, to replace the custom.")] = None,
    ejari: Annotated[Literal["online", "trustee_centre"], Field(description="Where the tenancy is registered.")] = "online",
    meter: Annotated[Literal["small", "large"], Field(description="Size of the utility meter.")] = "small",
    on: OnDate = None,
) -> Result:
    """Everything a tenant pays before the keys in Dubai, split into rent paid ahead, deposits that come
    back and fees that are gone, with year one, year two and move-out. Each item names its source and
    says whether it is set by law, by a provider's tariff or only by custom."""
    return core.dubai_move_in_costs(annual_rent, home=home, furnished=furnished, cheques_count=cheques_count,
                                    broker=broker, commission_rate=commission_rate, deposit_rate=deposit_rate,
                                    ejari=ejari, meter=meter, on=on)


@tool("Rent cheque schedule")
def rent_cheque_schedule(
    rent: Annotated[float, Field(gt=0, description="Rent for the whole term in AED.")],
    start: Annotated[str, Field(description="First day of the tenancy, YYYY-MM-DD.")],
    cheques_count: Annotated[int, Field(ge=1, le=12, description="Number of cheques, 1 to 12.")] = 4,
    term_months: Annotated[int, Field(ge=1, le=24, description="Length of the tenancy in months.")] = 12,
    weekend: Annotated[Literal["keep", "next", "previous"], Field(
        description="What to do with a date on the UAE weekend: keep it, or move to the next or previous working day.")] = "keep",
    deposit: Annotated[Optional[float], Field(ge=0, description="Security deposit in AED, to add a deposit line.")] = None,
) -> Result:
    """The dates and amounts of the rent cheques of a tenancy, adding up exactly to the rent, each with
    the period it covers and the amount in English and Arabic words as written on a cheque."""
    return core.rent_cheque_schedule(rent, start, cheques_count=cheques_count, term_months=term_months,
                                     weekend=weekend, deposit=deposit)


@tool("Dirham amount in words")
def aed_amount_in_words(
    amount: Annotated[str, Field(description="An amount in dirhams, for example '120000' or '12,500.50'.")],
) -> Result:
    """A dirham amount in English and in Arabic words, in the form used on UAE cheques."""
    return core.aed_amount_in_words(amount)


@tool("Monthly running costs of a home in Dubai")
def dubai_monthly_running_costs(
    kwh: Annotated[float, Field(ge=0, description="Electricity used in the month, in kWh.")],
    water_m3: Annotated[float, Field(ge=0, description="Water used in the month, in cubic metres.")],
    annual_rent: Annotated[Optional[float], Field(
        gt=0, description="Yearly rent in AED, to add the municipal housing fee. Leave out for an owner-occupier.")] = None,
    on: OnDate = None,
    include_meter_charges: Annotated[bool, Field(description="Add the monthly meter service charges.")] = True,
) -> Result:
    """One month of utility bills for a Dubai home: electricity and water by slab with the fuel
    surcharge and VAT, the sewerage fee and the housing fee, each line with the tariff behind it.
    District cooling is not included; it is priced per building."""
    return core.dubai_monthly_running_costs(kwh, water_m3, annual_rent=annual_rent, on=on,
                                            include_meter_charges=include_meter_charges)


@tool("Salik road toll")
def dubai_salik_toll(
    when: Annotated[str, Field(description="Local date and time of the crossing, YYYY-MM-DDTHH:MM.")],
    ramadan: Annotated[bool, Field(description="Use the Ramadan timings.")] = False,
    holiday_or_event: Annotated[bool, Field(description="A public holiday or major event day.")] = False,
) -> Result:
    """The toll for one crossing of a Salik gate in Dubai at a given time, by the variable pricing bands
    in force since 31 January 2025; VAT is added from 1 June 2026."""
    return core.dubai_salik_toll(when, ramadan=ramadan, holiday_or_event=holiday_or_event)


@tool("Public parking zone")
def dubai_parking_zone(
    code: Annotated[str, Field(description="The code on a parking sign, such as '365C', or only its zone letters, such as 'C' or 'AP'.")],
    on: Annotated[Optional[str], Field(
        description="Date as YYYY-MM-DD, for the fares of that day: with 5% VAT from 1 June 2026, without it before. "
                    "Leave out for today.")] = None,
) -> Result:
    """Read a Dubai public parking zone code: the community it belongs to, its tariff, charging hours
    and the fare for each ticket length at peak and other hours. Zone letters alone give the tariff
    without the community. Fares are those of the day asked about, today by default."""
    return core.dubai_parking_zone(code, on=on)


@tool("Property term in English and Arabic")
def glossary_lookup(
    term: Annotated[str, Field(description="A term in English, Arabic or transliteration, for example 'musataha' or 'إيجاري'.")],
    limit: Annotated[int, Field(ge=1, le=10, description="How many terms.")] = 5,
) -> Result:
    """A Dubai property or tenancy term in English and Arabic, with a short definition, the law and
    article that define it, and the official Arabic source it is spelt from."""
    return core.glossary_lookup(term, limit=limit)


@tool("Makani number to coordinates")
def makani_to_coordinates(
    makani_number: Annotated[str, Field(description="The 10-digit number on a Dubai building plate, for example '30032 95320'.")],
) -> Result:
    """Turn a Dubai Makani number into latitude and longitude, offline. Makani is Dubai's official
    address system: the number is a one-metre grid reference. The result names no building."""
    return core.makani_to_coordinates(makani_number)


@tool("Coordinates to Makani number")
def coordinates_to_makani(
    latitude: Annotated[float, Field(ge=-90, le=90, description="Latitude in degrees, WGS 84.")],
    longitude: Annotated[float, Field(ge=-180, le=180, description="Longitude in degrees, WGS 84.")],
) -> Result:
    """The Makani number of a point in Dubai. Outside Dubai there is no Makani number, and the
    result says so."""
    return core.coordinates_to_makani(latitude, longitude)


@tool("Lay out a UAE address")
def uae_address(
    emirate: Annotated[str, Field(description="The emirate in any common form: 'Dubai', 'DXB', 'AE-SH', 'رأس الخيمة'.")],
    building: Annotated[Optional[str], Field(description="Building name or number.")] = None,
    street: Annotated[Optional[str], Field(description="Street.")] = None,
    area: Annotated[Optional[str], Field(description="Area or community.")] = None,
    unit: Annotated[Optional[str], Field(description="Flat, villa or office number.")] = None,
    makani_number: Annotated[Optional[str], Field(description="Makani number, Dubai only.")] = None,
    po_box: Annotated[Optional[str], Field(description="P.O. Box number.")] = None,
    name: Annotated[Optional[str], Field(description="Addressee.")] = None,
    language: Annotated[Literal["en", "ar"], Field(description="Language of the emirate and country lines.")] = "en",
) -> Result:
    """Lay out a UAE postal address line by line with the emirate's official name and ISO code, and
    say what to put in a postcode field (the UAE has no postal codes)."""
    return core.uae_address(emirate, building=building, street=street, area=area, unit=unit,
                            makani_number=makani_number, po_box=po_box, name=name, language=language)


@server.resource("dubai-rules://coverage", title="What this server covers", mime_type="application/json")
def coverage_resource() -> str:
    """The tables behind the server, with versions, release dates and what is not held."""
    return core.to_text(core.coverage())


@server.resource("dubai-rules://rule/{rule_id}", title="One rule with its sources", mime_type="application/json")
def rule_resource(rule_id: str) -> str:
    """A rule record by id, for clients that read resources."""
    return core.to_text(core.get_rule(rule_id))


def main():
    """Run over standard input and output, the local transport."""
    server.run("stdio")


__all__ = ["server", "main", "tables"]
