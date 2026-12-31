#!/usr/bin/env python3
"""Literature search and screening ledger script for the image-processing
typed-decision survey (cutoff: 3 December 2026).

Default mode reads raw_search_snapshot_20261203.json and regenerates
search_ledger.json deterministically. Pass --live to re-run Q1-Q5 against
export.arxiv.org and merge with the pinned curated-catalogue and seed IDs.
"""
import argparse
import json
import re
import time
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
SNAP = HERE / "raw_search_snapshot_20261203.json"
LEDGER = HERE / "search_ledger.json"

CUTOFF_DATE = "2026-12-03"
WINDOW_START = "2026-09-15"

ARXIV_QUERIES = [
    ("Q1_jev", 'all:"Jev" AND submittedDate:[202609150000 TO 202612032359]'),
    (
        "Q2_system_one",
        '(ti:"system one" OR abs:"system one" OR ti:"System-One" OR abs:"System-One") '
        'AND (ti:"decision" OR abs:"decision") AND submittedDate:[202609150000 TO 202612032359]',
    ),
    (
        "Q3_typed_decision",
        '(ti:"typed decision" OR abs:"typed decision" OR ti:"typed decisions" OR abs:"typed decisions") '
        'AND submittedDate:[202609150000 TO 202612032359]',
    ),
    (
        "Q4_decision_model",
        '(ti:"decision model" OR ti:"decision models") AND submittedDate:[202609150000 TO 202612032359]',
    ),
    (
        "Q5_surveys",
        '(all:"Jev" OR abs:"system one" OR abs:"typed decision") '
        'AND (ti:survey OR ti:review OR ti:overview OR ti:SoK) '
        'AND submittedDate:[202609150000 TO 202612032359]',
    ),
]

# Domain labels assigned via title-and-abstract screening (3 December 2026)
IMAGING_CORE = {
    # Visual interfaces, shared prefix, encoders, multimodal retrieval reranking
    "2609.25845": "Visual interfaces & encoders",
    "2609.29283": "Visual interfaces & encoders",
    "2610.33702": "Visual interfaces & encoders",
    "2610.11316": "Visual interfaces & encoders",
    "2610.11379": "Visual interfaces & encoders",
    "2610.22131": "Visual interfaces & encoders",
    "2610.28435": "Visual interfaces & encoders",
    "2611.37375": "Visual interfaces & encoders",
    "2612.03252": "Visual interfaces & encoders",
    # Medical & biological imaging
    "2610.00381": "Medical & biological imaging",
    "2610.13675": "Medical & biological imaging",
    "2610.32478": "Medical & biological imaging",
    "2610.40752": "Medical & biological imaging",
    "2611.03360": "Medical & biological imaging",
    "2611.11359": "Medical & biological imaging",
    "2611.20992": "Medical & biological imaging",
    "2611.22879": "Medical & biological imaging",
    "2611.28766": "Medical & biological imaging",
    # Quality, industrial inspection & forensics
    "2609.24395": "Quality, inspection & forensics",
    "2610.09328": "Quality, inspection & forensics",
    "2610.41199": "Quality, inspection & forensics",
    "2611.02654": "Quality, inspection & forensics",
    "2611.21604": "Quality, inspection & forensics",
    "2611.40165": "Quality, inspection & forensics",
    "2611.41318": "Quality, inspection & forensics",
    # Remote sensing & earth observation
    "2610.15742": "Remote sensing & earth observation",
    "2611.03371": "Remote sensing & earth observation",
    "2611.08879": "Remote sensing & earth observation",
    # Video understanding, embodied vision & spatial/pointing endpoints
    "2609.34969": "Video, embodied & spatial endpoints",
    "2610.18615": "Video, embodied & spatial endpoints",
    "2610.22276": "Video, embodied & spatial endpoints",
    "2610.33718": "Video, embodied & spatial endpoints",
    "2610.35010": "Video, embodied & spatial endpoints",
    "2611.28635": "Video, embodied & spatial endpoints",
    "2611.33368": "Video, embodied & spatial endpoints",
    "2611.35786": "Video, embodied & spatial endpoints",
    "2611.38857": "Video, embodied & spatial endpoints",
    "2611.38866": "Video, embodied & spatial endpoints",
    # Multimodal calibration, bias, coherence & robustness benchmarks
    "2610.19118": "Multimodal calibration, bias & robustness",
    "2610.25784": "Multimodal calibration, bias & robustness",
    "2611.25435": "Multimodal calibration, bias & robustness",
    "2611.26557": "Multimodal calibration, bias & robustness",
    "2611.28535": "Multimodal calibration, bias & robustness",
    "2611.28924": "Multimodal calibration, bias & robustness",
    "2611.29773": "Multimodal calibration, bias & robustness",
    "2611.30096": "Multimodal calibration, bias & robustness",
    "2611.37999": "Multimodal calibration, bias & robustness",
    "2611.41675": "Multimodal calibration, bias & robustness",
}

TEXT_MEDIATED_IMAGING_ADJ = {
    "2609.34180": "Text-mediated video anomaly captions",
    "2609.27607": "Radiology report clinical factuality",
    "2610.40327": "Radiology guideline decision graph",
    "2610.30947": "Ophthalmic PubMed clinical QA",
}

CROSS_DOMAIN_AUDITS_AND_SURVEYS = {
    "2609.22753", "2609.26550", "2609.30216", "2609.32160", "2610.01231",
    "2610.02076", "2610.06425", "2610.19619", "2610.19811", "2610.31521",
    "2610.32318", "2610.33410", "2610.34329", "2610.35826", "2610.36006",
    "2610.36311", "2610.38623", "2610.38895", "2610.39747", "2611.12521",
    "2611.39947", "2611.40528", "2612.00235",
}

NON_TYPED_FALSE_POSITIVES = {"2610.21111", "2611.12076", "2612.01631", "2612.04053"}
JEV_VIRUS_RE = re.compile(r"encephalitis|vaccine|mosquito|flavivirus|\bvirus\b", re.I)


def fetch_live_arxiv():
    ns = {
        "a": "http://www.w3.org/2005/Atom",
        "opensearch": "http://a9.com/-/spec/opensearch/1.1/",
    }
    raw_counts, records = {}, {}
    for qid, q in ARXIV_QUERIES:
        start, total, q_ids = 0, None, []
        while True:
            url = (
                "https://export.arxiv.org/api/query?search_query="
                + urllib.parse.quote(q)
                + f"&start={start}&max_results=100&sortBy=submittedDate&sortOrder=descending"
            )
            req = urllib.request.Request(url, headers={"User-Agent": "typed-decision-survey/1.0"})
            with urllib.request.urlopen(req, timeout=30) as r:
                root = ET.fromstring(r.read())
            if total is None:
                total = int(root.findtext("opensearch:totalResults", "0", ns))
            entries = root.findall("a:entry", ns)
            if not entries:
                break
            for e in entries:
                m = re.search(r"abs/([0-9]{4}\.[0-9]{4,5})", e.findtext("a:id", "", ns))
                if not m:
                    continue
                aid = m.group(1)
                q_ids.append(aid)
                if aid not in records:
                    records[aid] = {
                        "id": aid,
                        "title": re.sub(r"\s+", " ", e.findtext("a:title", "", ns)).strip(),
                        "authors": [a.findtext("a:name", "", ns).strip() for a in e.findall("a:author", ns)],
                        "published": e.findtext("a:published", "", ns)[:10],
                        "updated": e.findtext("a:updated", "", ns)[:10],
                        "summary": re.sub(r"\s+", " ", e.findtext("a:summary", "", ns)).strip(),
                        "queries": [],
                    }
                if qid not in records[aid]["queries"]:
                    records[aid]["queries"].append(qid)
            start += len(entries)
            if start >= total:
                break
            time.sleep(3.1)
        raw_counts[qid] = {"totalResults": total, "fetched": len(q_ids), "unique_in_q": len(set(q_ids))}
        time.sleep(3.1)
    return raw_counts, records


def run_screening(snap, out_path):
    records = snap["records"]
    raw_counts = snap["raw_counts"]
    omni_ids = set(snap["omnijev_ids"])
    seed_ids = set(snap["seed_ids"])

    n_arxiv_raw_hits = sum(x["fetched"] for x in raw_counts.values())
    n_arxiv_unique = len(records)
    n_omni = len(omni_ids)
    n_seed = len(seed_ids)

    e1_homonym, e2_non_wave, e3_non_imaging = [], [], []
    included_imaging, included_text_adj, included_cross_domain = [], [], []

    for aid, rec in sorted(records.items()):
        txt = rec["title"] + " " + rec["summary"]
        if JEV_VIRUS_RE.search(txt):
            e1_homonym.append(aid)
        elif aid in NON_TYPED_FALSE_POSITIVES:
            e2_non_wave.append(aid)
        elif aid in IMAGING_CORE:
            included_imaging.append(aid)
        elif aid in TEXT_MEDIATED_IMAGING_ADJ:
            included_text_adj.append(aid)
        else:
            e3_non_imaging.append(aid)
            if aid in CROSS_DOMAIN_AUDITS_AND_SURVEYS:
                included_cross_domain.append(aid)

    domain_counts = Counter(IMAGING_CORE[aid] for aid in included_imaging)
    n_unique_combined = len(records)
    n_screened_wave = n_unique_combined - len(e1_homonym) - len(e2_non_wave)

    ledger = {
        "cutoff_date": CUTOFF_DATE,
        "window": f"{WINDOW_START} to {CUTOFF_DATE}",
        "queries": [{"id": qid, "query": q, **raw_counts[qid]} for qid, q in ARXIV_QUERIES],
        "curated_catalogue": {
            "repo": "OmniJev/awesome-jev-papers",
            "commit": "6139c514d5",
            "commit_date": "2026-10-25",
            "arxiv_entries": n_omni,
            "not_in_arxiv_queries": len(omni_ids - set(snap["arxiv_query_ids"])),
        },
        "forward_seed_additions": sorted(seed_ids),
        "prisma_counts": {
            "arxiv_raw_hits": n_arxiv_raw_hits,
            "arxiv_unique_records": n_arxiv_unique - len(omni_ids - set(snap["arxiv_query_ids"])) - n_seed,
            "curated_catalogue_entries": n_omni,
            "forward_seed_entries": n_seed,
            "combined_unique_records": n_unique_combined,
            "duplicates_removed": (n_arxiv_raw_hits + n_omni + n_seed) - n_unique_combined,
            "excluded_E1_homonym_collision": len(e1_homonym),
            "excluded_E2_outside_typed_wave": len(e2_non_wave),
            "wave_records_screened_for_modality": n_screened_wave,
            "excluded_E3_non_imaging_or_unselected": len(e3_non_imaging),
            "included_imaging_pixel_video_core": len(included_imaging),
            "included_text_mediated_imaging_adjacent": len(included_text_adj),
            "included_cross_domain_audits_cited": len(included_cross_domain),
        },
        "imaging_domain_breakdown": dict(domain_counts),
        "included_imaging_ids": included_imaging,
        "included_text_adj_ids": included_text_adj,
        "included_cross_domain_ids": included_cross_domain,
    }
    out_path.write_text(json.dumps(ledger, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(ledger["prisma_counts"], indent=2))
    print("Imaging domains:", ledger["imaging_domain_breakdown"])


def main():
    ap = argparse.ArgumentParser(description="Reproduce the survey search and screening ledger.")
    ap.add_argument("--snapshot", type=Path, default=SNAP, help="Input JSON snapshot path.")
    ap.add_argument("--output", type=Path, default=LEDGER, help="Output ledger JSON path.")
    ap.add_argument("--live", action="store_true", help="Re-query arXiv API for Q1-Q5 before screening.")
    args = ap.parse_args()

    snap = json.loads(args.snapshot.read_text(encoding="utf-8"))
    if args.live:
        raw_counts, live_records = fetch_live_arxiv()
        merged = dict(snap["records"])
        merged.update(live_records)
        snap = {
            **snap,
            "raw_counts": raw_counts,
            "arxiv_query_ids": sorted(live_records.keys()),
            "records": merged,
        }
    run_screening(snap, args.output)


if __name__ == "__main__":
    main()
