"""Ticket 13d helper: read agreement dates from the GIA/WMPA PDFs that the PJM Cycle export links to.

The Cycle export's 'EPA/GIA/WMPA Report' column links a PDF per project. For TC1 these PDFs open with the
FERC acceptance order (letter order under 18 C.F.R. 375.307), which states:
  - the filing date ('On <date>, PJM ... submitted an executed GIA'),
  - the requested and accepted effective date ('accepted for filing, effective <date>'),
  - for TC1, the common tender date ('On December 17, 2025, PJM contemporaneously issued 134 service agreements').
The FERC effective date is the date the executed agreement takes effect; PJM requests it as the date the last
party signed. It is used here as the execution date.
The linked PDF is PJM's latest filing for the agreement, so for some projects it is an amendment, a cancellation
or an errata notice, not the original. doc_type records which; for those, original_effective_date is the date of
the agreement being amended/cancelled/corrected when the text states it. 'unexecuted GIA' = filed unexecuted at the
developer's request (in effect, not signed). 'E&P agreement' = Engineering & Procurement agreement, not a GIA.

Needs pypdf, which is not in the pinned model env, so run it from a separate venv:
    python3 -m venv <scratch>/pdfenv && <scratch>/pdfenv/bin/pip install pypdf==4.3.1
    <scratch>/pdfenv/bin/python -I out/dp/ticket13d_gia_pdfs.py --urls <q_id url list> --pdf-dir <cache dir>
Downloads are not done here (and the PDFs are not kept in the repo); pass a folder of already-downloaded PDFs
named as in the URL. Writes out/dp/ticket13d_gia_pdf_dates.csv.
"""
import argparse
import csv
import re
from datetime import datetime
from pathlib import Path

from pypdf import PdfReader

DIR = Path(__file__).resolve().parent
MONTHS = "January|February|March|April|May|June|July|August|September|October|November|December"
DATE = rf"((?:{MONTHS})\d{{1,2}},20\d\d)"   # applied to whitespace-free text
DATE_NC = rf"(?:{MONTHS})\d{{1,2}},20\d\d"


def to_date(s):
    try:
        return datetime.strptime(s, "%B%d,%Y").date().isoformat() if s else ""
    except ValueError:
        return ""


def first(pat, t):
    m = re.search(pat, t)
    return m.group(1) if m else None


def doc_type(head):
    """head: whitespace-free text of the first ~2,000 characters."""
    h = head.lower()
    if "correctstheeffectivedate" in h or "errata" in h:
        return "errata"
    if "engineeringandprocurement" in h[:800]:
        return "E&P agreement"
    if "unexecuted" in h:
        return "unexecuted GIA"
    if "cancellation" in h:
        return "cancellation"
    if "amended" in h or "amendment" in h:
        return "amendment"
    return "original"


def parse(path):
    try:
        r = PdfReader(str(path))
        n = len(r.pages)
        raw = "\n".join((r.pages[i].extract_text() or "") for i in range(min(n, 4)))
    except Exception as e:                                      # truncated / unreadable file
        return dict(pdf_ok=False, pdf_error=type(e).__name__)
    t = re.sub(r"\s+", "", raw)
    ferc = "FEDERALENERGYREGULATORYCOMMISSION" in t[:400].upper()
    kind = doc_type(t[:2000])
    eff = first(r"acceptedforfiling,?(?:to?be)?effective" + DATE, t) or first(r"accept(?:ed)?the.{0,40}?,effective" + DATE, t) \
        or first(r"effectivedateof" + DATE, t) or first(r"requests?that.{0,120}?effective" + DATE, t) \
        or first(r"EffectiveDate:" + DATE, t)
    # the agreement this filing amends / cancels / corrects: its own effective date
    orig = first(r"correctstheeffectivedateto" + DATE, t) \
        or first(r"DocketNo\.?ER[\d-]+,?\d{0,2},?effective" + DATE, t) \
        or first(r"acceptedthePrior.{0,60}?effective" + DATE, t)
    filed = first(r"On" + DATE + r",?(?:assupplementedon" + DATE_NC + r")?,?PJM", t)
    tender = first(r"On" + DATE + r",PJMcontemporaneouslyissued", t)
    issued = first(r"Issued:?\(?" + DATE, t) or first(r"\(Issued" + DATE, t)
    docket = first(r"DocketNos?\.?(ER\d\d-\d+-\d+)", t)
    agr = "GIA" if "GenerationInterconnectionAgreement" in t else ("WMPA" if "WholesaleMarketParticipation" in t
                                                                    else "other")
    return dict(pdf_ok=True, pages=n, has_ferc_order=ferc, agreement=agr, doc_type=kind, ferc_docket=docket,
                effective_date=to_date(eff), original_effective_date=to_date(orig) if kind != "original" else "",
                filed_date=to_date(filed), tendered_date=to_date(tender), order_issued=to_date(issued),
                snippet=re.sub(r"\s+", " ", raw)[:300])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--urls", required=True, help="text file: '<q_id> <url>' per line")
    ap.add_argument("--pdf-dir", required=True)
    a = ap.parse_args()
    rows = []
    for line in Path(a.urls).read_text().split("\n"):
        if not line.strip():
            continue
        q, u = line.split()
        f = Path(a.pdf_dir) / u.rsplit("/", 1)[1]
        rec = dict(q_id=q, pdf_url=u)
        rec.update(parse(f) if f.exists() and f.stat().st_size else dict(pdf_ok=False, pdf_error="not downloaded"))
        rows.append(rec)
    cols = ["q_id", "pdf_url", "pdf_ok", "pdf_error", "pages", "has_ferc_order", "agreement", "doc_type", "ferc_docket",
            "effective_date", "original_effective_date", "filed_date", "tendered_date", "order_issued", "snippet"]
    with open(DIR / "ticket13d_gia_pdf_dates.csv", "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=cols)
        w.writeheader()
        for r in rows:
            w.writerow({k: r.get(k, "") for k in cols})
    for r in rows:
        print(r["q_id"], r.get("pdf_ok"), r.get("agreement", ""), r.get("doc_type", ""), r.get("ferc_docket", ""), "eff", r.get("effective_date", ""),
              "orig", r.get("original_effective_date", ""),
              "filed", r.get("filed_date", ""), "tender", r.get("tendered_date", ""), r.get("pdf_error", ""))
    print("\nreadable", sum(bool(r.get("pdf_ok")) for r in rows), "of", len(rows), "| with effective date",
          sum(bool(r.get("effective_date")) for r in rows))


if __name__ == "__main__":
    main()
