#!/usr/bin/env python3
"""Ask every official address the server cites whether it still answers, and write LINKS.md.

    python tools/check_links.py           print what is wrong; exit 1 on a dead address
    python tools/check_links.py --write   also write LINKS.md with the date of the check

A dead address is a 404 or 410. Some official sites refuse scripts (401, 403, 429) or time out for
machines outside the UAE; those are listed as "not confirmed", not as dead: open them in a browser.
"""
import argparse
import concurrent.futures
import datetime
import os
import ssl
import sys
import urllib.error
import urllib.parse
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))
from dubai_rules_mcp import core, tables  # noqa: E402

AGENT = "dubai-rules-mcp link check (+https://github.com/taza-ae/dubai-rules-mcp)"
DEAD = (404, 410)


def addresses():
    """Every address an answer may carry -> the tables that cite it."""
    out = {}
    for row in tables.all_sources():
        if row["url"]:
            out.setdefault(row["url"], set()).add(row["table"])
    for name, sources in (("dubai-rent-cheques", core.CHEQUE_SOURCES["official"]), ("makani", core._MAKANI_SOURCES),
                          ("makani", core._ADDRESS_SOURCES), ("dubai-home-running-costs", [core._PARKING_VAT, core._SALIK_START])):
        for s in sources:
            if s["url"]:
                out.setdefault(s["url"], set()).add(name)
    for r in tables.RECORDS:
        out.setdefault(r["taza_page"].split("#")[0], set()).add("taza.ae page")
    return out


def ask(url, timeout=20):
    """HTTP status, or a short word when no answer came."""
    parts = urllib.parse.urlsplit(url)
    safe = urllib.parse.urlunsplit(parts._replace(path=urllib.parse.quote(parts.path, safe="/%:@!$&'()*+,;=~"),
                                                  query=urllib.parse.quote(parts.query, safe="/%:@!$&'()*+,;=~?"), fragment=""))
    request = urllib.request.Request(safe, headers={"User-Agent": AGENT, "Accept": "*/*"})
    try:
        try:
            with urllib.request.urlopen(request, timeout=timeout) as r:
                return r.status
        except urllib.error.URLError as e:
            if not isinstance(getattr(e, "reason", None), ssl.SSLCertVerificationError):
                raise
            # several official sites send an incomplete certificate chain, which browsers repair and
            # Python does not. Only the status is read here, and nothing is sent.
            with urllib.request.urlopen(request, timeout=timeout, context=ssl._create_unverified_context()) as r:
                return r.status
    except urllib.error.HTTPError as e:
        return e.code
    except (urllib.error.URLError, ssl.SSLError, OSError, ValueError) as e:
        return "no answer (%s)" % type(getattr(e, "reason", e)).__name__


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--write", action="store_true", help="write LINKS.md")
    args = ap.parse_args()
    cited = addresses()
    with concurrent.futures.ThreadPoolExecutor(12) as pool:
        status = dict(zip(cited, pool.map(ask, cited)))
    dead = sorted(u for u, s in status.items() if s in DEAD)
    unsure = sorted(u for u, s in status.items() if s not in DEAD and s != 200)
    print("%d addresses: %d answer, %d dead, %d not confirmed" % (len(status), len(status) - len(dead) - len(unsure),
                                                                  len(dead), len(unsure)))
    for u in dead + unsure:
        print("  %s  %s  (%s)" % (status[u], u, ", ".join(sorted(cited[u]))))
    if args.write:
        lines = ["# Are the sources still there?", "",
                 "Written by `tools/check_links.py`. Last check: %s." % datetime.date.today().isoformat(), "",
                 "%d official addresses are cited. %d answered, %d are gone, %d could not be confirmed by a script."
                 % (len(status), len(status) - len(dead) - len(unsure), len(dead), len(unsure)), ""]
        for title, urls in (("Gone", dead), ("Not confirmed: open these in a browser", unsure)):
            if urls:
                lines += ["## " + title, "", "| Address | Cited by |", "|---|---|"]
                lines += ["| <%s> | %s |" % (u, ", ".join(sorted(cited[u]))) for u in urls] + [""]
        with open(os.path.join(ROOT, "LINKS.md"), "w", encoding="utf-8") as f:
            f.write("\n".join(lines))
    return 1 if dead else 0


if __name__ == "__main__":
    sys.exit(main())
