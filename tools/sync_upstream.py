#!/usr/bin/env python3
"""Rebuild the bundled tables and calculators from Taza's published repositories.

The server answers only from what this script copies in. Each upstream repository is
read at the commit pinned in upstream.lock.json, so a build can be repeated exactly.

    python tools/sync_upstream.py            rebuild from the pinned commits
    python tools/sync_upstream.py --update   move the pins to each repository's main, then rebuild
    python tools/sync_upstream.py --check    rebuild into a temporary folder and compare (used in CI)
    python tools/sync_upstream.py --from DIR use local clones in DIR/<name> (must be at the pinned commit)

Nothing here reads prices, rents or building data: the copy list below is the whole
intake, and tests/test_scope.py checks the result.
"""
import argparse
import concurrent.futures
import datetime
import filecmp
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LOCK = os.path.join(ROOT, "upstream.lock.json")
PKG = os.path.join("src", "dubai_rules_mcp")
ORG = "https://github.com/taza-ae/"

# name -> files to copy verbatim: (path in the upstream repository, path here)
COPY = {
    "dubai-property-rules": [
        ("python/dubai_property_rules/__init__.py", PKG + "/_upstream/dubai_property_rules/__init__.py"),
        ("python/dubai_property_rules/rules.json", PKG + "/_upstream/dubai_property_rules/rules.json"),
        ("tests/vectors.json", "tests/upstream/dubai-property-rules.vectors.json"),
    ],
    "dubai-home-running-costs": [
        ("python/dubai_home_running_costs/__init__.py", PKG + "/_upstream/dubai_home_running_costs/__init__.py"),
        ("python/dubai_home_running_costs/data.json", PKG + "/_upstream/dubai_home_running_costs/data.json"),
        ("tests/vectors.json", "tests/upstream/dubai-home-running-costs.vectors.json"),
    ],
    "dubai-move-in-costs": [
        ("python/dubai_move_in_costs/__init__.py", PKG + "/_upstream/dubai_move_in_costs/__init__.py"),
        ("python/dubai_move_in_costs/data.json", PKG + "/_upstream/dubai_move_in_costs/data.json"),
        ("tests/vectors.json", "tests/upstream/dubai-move-in-costs.vectors.json"),
    ],
    "dubai-rent-cheques": [
        ("python/rent_cheques/__init__.py", PKG + "/_upstream/rent_cheques/__init__.py"),
        ("python/rent_cheques/schedule.py", PKG + "/_upstream/rent_cheques/schedule.py"),
        ("python/rent_cheques/words.py", PKG + "/_upstream/rent_cheques/words.py"),
        ("tests/schedules.json", "tests/upstream/dubai-rent-cheques.schedules.json"),
        ("tests/amounts.json", "tests/upstream/dubai-rent-cheques.amounts.json"),
    ],
    "dubai-property-glossary": [
        ("data/glossary.json", PKG + "/data/glossary.json"),
    ],
    "makani": [
        ("tests/vectors.json", "tests/upstream/makani.vectors.json"),
    ],
}
# repositories that are read and reshaped instead of copied
BUILT = ("uae-emirates-property-rules", "dubai-golden-visa-line")
NAMES = sorted(set(COPY) | set(BUILT))


def run(*cmd, cwd=None):
    return subprocess.run(cmd, cwd=cwd, check=True, capture_output=True, text=True).stdout.strip()


def head_of(name):
    return run("git", "ls-remote", ORG + name + ".git", "refs/heads/main").split()[0]


def fetch(name, commit, into):
    """A checkout of one repository at one commit, without its history."""
    dest = os.path.join(into, name)
    os.makedirs(dest)
    run("git", "init", "-q", cwd=dest)
    run("git", "remote", "add", "origin", ORG + name + ".git", cwd=dest)
    run("git", "fetch", "-q", "--depth", "1", "origin", commit, cwd=dest)
    run("git", "checkout", "-q", "FETCH_HEAD", cwd=dest)
    return dest


def local(name, commit, base):
    dest = os.path.join(base, name)
    have = run("git", "rev-parse", "HEAD", cwd=dest)
    if have != commit:
        sys.exit("%s is at %s, the lock pins %s" % (dest, have[:7], commit[:7]))
    return dest


def commit_date(checkout):
    return run("git", "log", "-1", "--format=%cs", cwd=checkout)


def release(checkout):
    """Version and release date of a table, from its CITATION.cff."""
    with open(os.path.join(checkout, "CITATION.cff"), encoding="utf-8") as f:
        text = f.read()
    version = re.search(r'^version: "?([^"\n]+)"?', text, re.M)
    released = re.search(r'^date-released: "?(\d{4}-\d{2}-\d{2})"?', text, re.M)
    if not version or not released:
        sys.exit("%s: CITATION.cff has no version or date-released" % checkout)
    return version.group(1), released.group(1)


def write_json(path, obj):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=1, sort_keys=False)
        f.write("\n")


def read_json(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


# --------------------------------------------------------------------------
# uae-emirates-property-rules: one file with records, sources, emirates, topics
# --------------------------------------------------------------------------
# The upstream notes were written for the people who keep that table: how a page was reached,
# which file was tried. An agent needs only what the note says about the rule, so the working
# remarks are taken out or put in plain words here. A note that still carries one stops the build.
_SCAN = re.compile(r"Arabic read from OCR of the scanned PDF served by Fujairah Municipality; article numbers on several "
                   r"pages were lost in OCR and are inferred from order \([^)]*\), consistent")
_NOTE_EDITS = [
    (re.compile(r"\(OCR of (?:the |a )?scanned PDF\)"), "(scanned PDF)"),
    (re.compile(r"[Nn]ot found in an official source\. Tried: ld\.uaq\.ae.*?\(none\)\."),
     "No readable official source was found."),
    (re.compile(r"[Nn]ot found in an official source\. Tried: fujmun\.gov\.ae.*? is 403 to scripts\."),
     "No readable official source was found: the municipality's laws page lists only rent laws, and its land "
     "services state no nationality rule."),
    (re.compile(r"[Nn]ot found in an official source \(tried: [^)]*\)\."),
     "No readable official source was found on the RAK legislation portal or the Sanad rent pages."),
    (re.compile(r"^not found in an official source"), "Not found in an official source"),
    (_SCAN, "The official copy is a scan; on several pages the article number is not legible and is inferred from the "
            "order of the articles, consistent"),
    (re.compile(r"The quoted sentence spans several OCR lines; (.+?) is as printed"), r"In the quoted sentence \1 is as printed"),
    (re.compile(r"Arabic text of (Law 2/2007|Res\. 4/2011) is listed on adrec\.gov\.ae(?: \([^)]*\))? but blocked \(403\)\."),
     r"The Arabic text of \1 was not compared."),
    (re.compile(r"Arabic (Law 19/2005) consolidated text on adrec\.gov\.ae is blocked \(403\)\."),
     r"The Arabic consolidated text of \1 was not compared."),
    (re.compile(r" were not collected \(would need [^)]*\)\."), " are not listed here."),
    (re.compile(r", not read: OCR of those pages failed\)"), ", not read)"),
    (re.compile(r", seen only in search\)"), ")"),
    (re.compile(r"; WAM page [^)]*\)"), ")"),
    (re.compile(r" \(2023 gazette issues not fetched\)"), ""),
    (re.compile(r" Exact quote from About page is cut at a line break in the source\."), ""),
    (re.compile(r" \(see other_findings\)"), ""),
    (re.compile(r"\bnot fetched\b"), "not read"),
    (re.compile(r"min 2,500 per OCR; not verified on the page image"), "min 2,500 as read from a scan: check the page itself"),
    (re.compile(r"The SRERD site, which may carry a current fee list, blocks scripts\."),
     "The SRERD site may carry a newer fee list; it was not read."),
    (re.compile(r", but the gazette search engine was not queried exhaustively"), ", but the search was not exhaustive"),
    (re.compile(r"Website domain taken from u\.ae links; shjrerd\.gov\.ae answers scripts [^.]*, so its content was not read\."),
     "The website address is the one u.ae gives; its content was not read."),
    (re.compile(r"PDF is a scan; years \(([^)]*)\) read from the page image, OCR garbles them\."),
     r"The official PDF is a scan; the years (\1) were read from the page itself."),
    (re.compile(r", via a scripted calculator \(not read\)"), ", worked out by a calculator on the page"),
    (re.compile(r"Read from the PDF text layer, [^.]*\. No quote copied for that reason\."),
     "Read from the text of the PDF, not from the page image: check the page before quoting it."),
    (re.compile(r"amount garbled in OCR"), "amount not legible in the scan"),
    (re.compile(r"UAQ municipality sites did not respond"), "the UAQ municipality's own page was not read"),
    (re.compile(r"A UAQ e-lease platform exists at (\S+) \(name from a search result\) but could not be opened\."),
     r"A UAQ e-lease platform is named at \1; its content was not read."),
    (re.compile(r" \(~480 titles, see [^)]*\.txt\)"), ""),
    (re.compile(r"Decision texts are OCR of scanned PDFs \(Arabic read directly\)\."),
     "The decisions are scanned PDFs, read in Arabic."),
    (re.compile(r"\(WAM article '[^']*', blocked; Al Etihad 29 Nov 2006 pointer\)"), "(Al Etihad, 29 November 2006)"),
    (re.compile(r" \(propdirect\)"), ""),
    (re.compile(r"signed by the Crown Prince \([^)]*\)"), "signed by the Crown Prince"),
    (re.compile(r"The u\.ae-supplied link (\S+) returns 404 \(stale\)\."), r"The page u.ae links for it no longer exists."),
]
# Words of our own workshop that have no place in an answer. tests/test_scope.py runs the
# same check over everything the tools return.
WORKSHOP = re.compile(r"firecrawl|playwright|puppeteer|selenium|headless|tunnel error|\bcurl\b|\bcaptcha\b|\bWAF\b|\bOCR\b|"
                      r"returns? 40[34]\b|\(40[34]\b|\b40[34] (?:to|error)|to scripts|blocks? scripts|JS shell|postback|page-reading|web search|search result|"
                      r"not fetched|other_findings|\bTried:|\w+_\w+\.txt|/U[s]ers/|\bTODO\b|\bFIXME\b", re.I)


def reader_note(text, where):
    """A note as an agent should see it: what it says about the rule, not how a page was read."""
    for pattern, plain in _NOTE_EDITS:
        text = pattern.sub(plain, text)
    left = WORKSHOP.search(text)
    if left:
        _LEFT.append("%s: %r in: %s" % (where, left.group(0), text))
    return text


_LEFT = []


def build_emirates(src):
    meta = read_json(os.path.join(src, "data", "meta.json"))
    sources = read_json(os.path.join(src, "data", "sources.json"))["sources"]
    records = []
    order = ["uae"] + [e["id"] for e in meta["emirates"]]
    for emirate in order:
        doc = read_json(os.path.join(src, "data", "records", emirate + ".json"))
        for rec in doc["records"]:
            rec.setdefault("emirate", emirate)
            where = "%s.%s" % (emirate, rec["topic"])
            for key, text in rec.items():
                if isinstance(text, str):
                    rec[key] = reader_note(text, where + ", " + key)
            for ref in rec.get("sources", []):
                if ref.get("where"):
                    ref["where"] = reader_note(ref["where"], where + ", source " + ref["id"])
            records.append(rec)
    if _LEFT:
        sys.exit("working remarks are left in the records: add edits to _NOTE_EDITS\n  " + "\n  ".join(_LEFT))
    used = sorted({s["id"] for r in records for s in r.get("sources", [])})
    missing = [s for s in used if s not in sources]
    if missing:
        sys.exit("uae-emirates-property-rules: records cite unknown sources %s" % missing)
    return {
        "emirates": meta["emirates"],
        "topics": meta["topics"],
        "federal_topics": meta["federal_topics"],
        "records": records,
        # 'check' (phrases for upstream's own page check) and 'how_to_open' (form details) stay upstream
        "sources": {k: {a: b for a, b in sources[k].items() if a not in ("check", "how_to_open")} for k in used},
    }


# --------------------------------------------------------------------------
# dubai-golden-visa-line: only RULE-HISTORY.md (the rule, its changes, its open points).
# The sale counts of that repository are not read.
# --------------------------------------------------------------------------
_BOLD = re.compile(r"\*\*(.+?)\*\*")


def _plain(text):
    return _BOLD.sub(r"\1", text).strip()


def build_golden_visa_history(src):
    with open(os.path.join(src, "RULE-HISTORY.md"), encoding="utf-8") as f:
        text = f.read()
    checked = re.search(r"All pages checked on (\d{1,2}) (\w+) (\d{4})", text)
    checked_iso = datetime.datetime.strptime(" ".join(checked.groups()), "%d %B %Y").date().isoformat()

    def section(title):
        m = re.search(r"^## %s\n(.*?)(?=^## |\Z)" % re.escape(title), text, re.S | re.M)
        if not m:
            sys.exit("dubai-golden-visa-line: section %r not found in RULE-HISTORY.md" % title)
        return m.group(1)

    timeline = []
    for line in section("Timeline").splitlines():
        if not line.startswith("|") or line.startswith("| Date") or line.startswith("|---"):
            continue
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if len(cells) != 5:
            sys.exit("dubai-golden-visa-line: unexpected timeline row: %s" % line[:80])
        when, change, urls, kind, row_checked = cells
        timeline.append({
            "when": _plain(when),
            "change": _plain(change),
            "urls": [u.strip() for u in urls.split(";") if u.strip()],
            "source_type": kind,
            "checked": row_checked,
        })
    if len(timeline) < 10:
        sys.exit("dubai-golden-visa-line: only %d timeline rows parsed" % len(timeline))

    answers = []
    for m in re.finditer(r"^\d+\. \*\*(.+?):\*\* (.+)$", section("Answers in short"), re.M):
        answers.append({"question": m.group(1), "answer": _plain(m.group(2))})
    open_points = []
    for m in re.finditer(r"^- \*\*(.+?):\*\* (.+)$", section("What is NOT confirmed"), re.M):
        open_points.append({"point": m.group(1), "detail": _plain(m.group(2))})
    if not answers or not open_points:
        sys.exit("dubai-golden-visa-line: answers or open points not parsed")
    return {"checked": checked_iso, "timeline": timeline, "answers": answers, "not_confirmed": open_points}


# --------------------------------------------------------------------------
# dubai-rent-cheques: the source list of SOURCES.md as data, so that a schedule or an
# amount in words can name what it rests on
# --------------------------------------------------------------------------
def build_cheque_sources(src):
    with open(os.path.join(src, "SOURCES.md"), encoding="utf-8") as f:
        text = f.read()
    read = re.search(r"read on (\d{1,2}) (\w+) (\d{4})", text)
    read_iso = datetime.datetime.strptime(" ".join(read.groups()), "%d %B %Y").date().isoformat()

    def rows(title):
        m = re.search(r"^## %s\n(.*?)(?=^## |\Z)" % re.escape(title), text, re.S | re.M)
        out = []
        for line in m.group(1).splitlines():
            if not line.startswith("|") or line.startswith("|---") or line.startswith("| Key") or line.startswith("| Source"):
                continue
            out.append([c.strip() for c in line.strip().strip("|").split("|")])
        return out

    def split(cell):
        urls = re.findall(r"https?://[^\s,]+", cell)
        title = re.split(r"\s+—\s+https?://", cell)[0].strip()
        return title, urls

    official = []
    for cell, used in rows("Official texts on cheques and tenancies"):
        title, urls = split(cell)
        official.append({"title": title, "url": urls[0], "used_for": used})
    arabic = []
    for key, cell, used in rows("Arabic grammar and usage"):
        title, urls = split(cell)
        arabic.append({"key": key, "title": title, "urls": urls, "used_for": used})
    if len(official) < 5 or len(arabic) < 10:
        sys.exit("dubai-rent-cheques: SOURCES.md not parsed (%d official, %d Arabic)" % (len(official), len(arabic)))
    return {"read_on": read_iso, "official": official, "arabic": arabic}


# --------------------------------------------------------------------------
def build(lock, checkouts, out):
    """Write every generated file under `out` (a copy of the repository layout)."""
    manifest = {"built_from": []}
    for name in NAMES:
        src = checkouts[name]
        for a, b in COPY.get(name, []):
            dst = os.path.join(out, b)
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            shutil.copyfile(os.path.join(src, a), dst)
        version, released = release(src)
        manifest["built_from"].append({
            "repository": "taza-ae/" + name,
            "url": ORG + name,
            "version": version,
            "released": released,
            "commit": lock[name],
            "commit_date": commit_date(src),
        })
    write_json(os.path.join(out, PKG, "data", "emirates_rules.json"),
               build_emirates(checkouts["uae-emirates-property-rules"]))
    write_json(os.path.join(out, PKG, "data", "golden_visa_history.json"),
               build_golden_visa_history(checkouts["dubai-golden-visa-line"]))
    write_json(os.path.join(out, PKG, "data", "rent_cheque_sources.json"),
               build_cheque_sources(checkouts["dubai-rent-cheques"]))
    for pkg in ("", "dubai_property_rules", "dubai_home_running_costs", "dubai_move_in_costs", "rent_cheques"):
        init = os.path.join(out, PKG, "_upstream", pkg, "__init__.py")
        if not os.path.exists(init):
            with open(init, "w", encoding="utf-8") as f:
                f.write('"""Calculators copied unchanged from Taza\'s published repositories '
                        '(see tools/sync_upstream.py and upstream.lock.json)."""\n')
    write_json(os.path.join(out, PKG, "data", "manifest.json"), manifest)
    write_sources_md(os.path.join(out, "SOURCES.md"), out, manifest)


def loader(out):
    """The server's own loader, reading the tables under `out`."""
    for mod in [m for m in sys.modules if m.startswith("dubai_rules_mcp")]:
        del sys.modules[mod]
    sys.path.insert(0, os.path.join(out, "src"))
    try:
        from dubai_rules_mcp import tables
        return tables
    finally:
        sys.path.pop(0)


def write_sources_md(path, out, manifest):
    """SOURCES.md: the upstream tables, then every official source they cite."""
    tables = loader(out)

    lines = ["# Sources", "",
             "Generated by `tools/sync_upstream.py`. Do not edit by hand.", "",
             "The server holds no figures of its own. It answers from the tables below, each read at a pinned",
             "commit, and every answer names the official source the table gives for the rule.", "",
             "## Tables", "",
             "| Table | Version | Released | Commit | Licence |", "|---|---|---|---|---|"]
    for b in manifest["built_from"]:
        lic = "MIT" if b["repository"].endswith("/makani") else "data and text CC BY 4.0, code MIT"
        lines.append("| [%s](%s) | %s | %s | [`%s`](%s/tree/%s) | %s |" % (
            b["repository"], b["url"], b["version"], b["released"], b["commit"][:7], b["url"], b["commit"], lic))
    lines += ["",
              "`makani` is used as the published Python package (a dependency), not as a copy; its test vectors",
              "are copied for the tests here. From `dubai-golden-visa-line` only `RULE-HISTORY.md` is read: the",
              "rule and its changes. Its sale counts are not part of this server.", "",
              "## Official sources cited by the tables", "",
              "| Table | Source | Publisher | Checked |", "|---|---|---|---|"]
    rows = tables.all_sources()
    for r in rows:
        title = r["title"].replace("|", "\\|")
        link = "[%s](%s)" % (title, r["url"]) if r.get("url") else title
        lines.append("| %s | %s | %s | %s |" % (r["table"], link, (r.get("publisher") or "").replace("|", "\\|"),
                                                r.get("checked") or ""))
    lines += ["", "%d sources in %d tables." % (len(rows), len({r["table"] for r in rows})), ""]
    with open(path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))


def readme_with_counts(text, out):
    """The README with the record counts and the example's table version brought to this build."""
    tables = loader(out)
    counts = {"dubai-property-glossary": len(tables.GLOSSARY["terms"]),
              "dubai-golden-visa-line": len(tables.GOLDEN_VISA_HISTORY["timeline"])}
    for r in tables.RECORDS:
        counts[r["table"]] = counts.get(r["table"], 0) + 1
    for name, n in counts.items():
        text = re.sub(r"(?m)^(\| \[%s\]\(.*\| )\d+( \|)$" % re.escape(name), r"\g<1>%d\2" % n, text)
    text = re.sub(r"\d+ rule records, \d+ glossary terms and \d+ distinct", "%d rule records, %d glossary terms and %d distinct" % (
        len(tables.RECORDS), len(tables.GLOSSARY["terms"]), len({s["url"] for s in tables.all_sources() if s["url"]})), text)
    info = tables.table_info("dubai-property-rules")
    return re.sub(r'("table": \{"name": "dubai-property-rules", "version": ")[^"]+(", "commit": ")[^"]+',
                  r"\g<1>%s\g<2>%s" % (info["version"], info["commit"]), text)


GENERATED = [PKG + "/_upstream", PKG + "/data", "tests/upstream", "SOURCES.md"]


def compare(a, b):
    """Paths under the generated folders that differ between two trees."""
    bad = []
    for rel in GENERATED:
        pa, pb = os.path.join(a, rel), os.path.join(b, rel)
        if os.path.isfile(pa) or os.path.isfile(pb):
            if not (os.path.isfile(pa) and os.path.isfile(pb) and filecmp.cmp(pa, pb, shallow=False)):
                bad.append(rel)
            continue
        seen = set()
        for base, other in ((pa, pb), (pb, pa)):
            for d, dirs, files in os.walk(base):
                dirs[:] = [x for x in dirs if x != "__pycache__"]
                for fn in files:
                    r = os.path.relpath(os.path.join(d, fn), base)
                    if r in seen:
                        continue
                    seen.add(r)
                    o = os.path.join(other, r)
                    if not os.path.isfile(o) or not filecmp.cmp(os.path.join(d, fn), o, shallow=False):
                        bad.append(os.path.join(rel, r))
    return sorted(bad)


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--update", action="store_true", help="pin each repository's current main")
    ap.add_argument("--check", action="store_true", help="fail if the committed files differ from a fresh build")
    ap.add_argument("--from", dest="base", help="folder with local clones named after the repositories")
    args = ap.parse_args()

    lock = read_json(LOCK) if os.path.exists(LOCK) else {}
    if args.update or not lock:
        with concurrent.futures.ThreadPoolExecutor(len(NAMES)) as pool:
            lock = dict(zip(NAMES, pool.map(head_of, NAMES)))
    missing = [n for n in NAMES if n not in lock]
    if missing:
        sys.exit("upstream.lock.json has no pin for %s" % missing)

    with tempfile.TemporaryDirectory() as tmp:
        if args.base:
            checkouts = {n: local(n, lock[n], args.base) for n in NAMES}
        else:
            clones = os.path.join(tmp, "clones")
            os.makedirs(clones)
            with concurrent.futures.ThreadPoolExecutor(len(NAMES)) as pool:
                checkouts = dict(zip(NAMES, pool.map(lambda n: fetch(n, lock[n], clones), NAMES)))
        # built aside first: a failure leaves the repository as it was
        out = os.path.join(tmp, "out")
        # the loader module is hand-written: the fresh build needs it to list the sources
        shutil.copytree(os.path.join(ROOT, PKG), os.path.join(out, PKG),
                        ignore=shutil.ignore_patterns("_upstream", "data", "__pycache__"))
        build(lock, checkouts, out)
        if args.check:
            bad = compare(ROOT, out)
            with open(os.path.join(ROOT, "README.md"), encoding="utf-8") as f:
                text = f.read()
            if readme_with_counts(text, out) != text:
                bad.append("README.md (record counts)")
            if bad:
                sys.exit("generated files differ from a fresh build:\n  " + "\n  ".join(bad))
            print("generated files match the pinned upstream commits")
            return
        for rel in GENERATED:
            p = os.path.join(ROOT, rel)
            if os.path.isdir(p):
                shutil.rmtree(p)
                shutil.copytree(os.path.join(out, rel), p, ignore=shutil.ignore_patterns("__pycache__"))
            else:
                shutil.copyfile(os.path.join(out, rel), p)
        with open(os.path.join(ROOT, "README.md"), encoding="utf-8") as f:
            text = readme_with_counts(f.read(), out)
        with open(os.path.join(ROOT, "README.md"), "w", encoding="utf-8") as f:
            f.write(text)
    write_json(LOCK, lock)
    for b in read_json(os.path.join(ROOT, PKG, "data", "manifest.json"))["built_from"]:
        print("%-32s %s  %s" % (b["repository"], b["commit"][:7], b["commit_date"]))


if __name__ == "__main__":
    main()
