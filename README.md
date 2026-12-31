# Typed Decision Interfaces in Image Processing: Search Protocol & Screening Ledger

This repository archives the literature search script, saved arXiv API query snapshot, screening ledger, and arXiv metadata records for the review article:

> Zihang Xue and Ming Zhu, "From Statistical Decision Theory to Typed Decision Interfaces: A Survey of Calibrated Endpoints in Image Processing" (manuscript under review, 2026).

Search window: **15 September 2026 to 3 December 2026** (UTC).

## Files

- `audit_search_protocol.py`: deterministic screening script implementing queries `Q1_jev` through `Q5_surveys`, exclusion rules (`E1`–`E3`), and domain grouping.
- `raw_search_snapshot_20261203.json`: saved arXiv API snapshot from 3 December 2026 merged with curated catalogue IDs (`OmniJev/awesome-jev-papers`, commit `6139c514d5`, 25 October 2026) and forward-tracked seed IDs (`2610.32478`, `2610.33702`).
- `search_ledger.json`: machine-readable PRISMA screening counts and included arXiv ID lists (corresponding to Figure 1 and Appendices A–B of the manuscript).
- `arxiv_meta.json`: verified arXiv bibliographic metadata for cited preprints.

## Reproduction

Requires Python 3.9+ (standard library only):

```bash
python3 audit_search_protocol.py
```

By default, the script reads `raw_search_snapshot_20261203.json` and writes `search_ledger.json`, reproducing:

- arXiv API queries (`Q1`–`Q5`): 705 raw hits (452 unique IDs)
- Curated catalogue (`OmniJev/awesome-jev-papers`): 228 entries (+19 new)
- Forward/seed tracking: +2 entries (`2610.32478`, `2610.33702`)
- Combined deduplicated pool: **473** unique records (462 duplicates removed)
- Exclusions: `E1` = 1 (homonym/biological), `E2` = 4 (outside typed-decision scope), `E3` = 416 (non-imaging; 23 cross-domain audits/surveys retained for comparison)
- Included imaging records: **48** core pixel/video studies + **4** text-mediated imaging-adjacent evaluations

Pass `--live` to re-query `export.arxiv.org` for `Q1`–`Q5`.

## Related Repository

The companion benchmark referenced in Section 7.4 (`ZX-Nianhua-459`) is hosted separately at https://github.com/1922733078-lab/zx-nianhua-459.

## License

MIT License (see `LICENSE`).
