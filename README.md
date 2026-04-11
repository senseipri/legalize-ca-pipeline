# legalize-ca-pipeline

> Every law a Markdown file. Every amendment a Git commit. Git becomes a legal research tool.

## Why Git for Law?

Legislation changes constantly. But traditional legal databases make it hard to see *what* changed, *when*, and *why*. Law is text, and Git is the most powerful tool ever built for tracking how text changes over time.

This pipeline converts legislation from official government sources into Markdown files with YAML frontmatter, and commits each law with its actual promulgation date. On top of this data, familiar Git commands become legal research tools:

- **`git log`** — full amendment history of any law
- **`git diff`** — exactly what changed between amendments
- **`grep`** — search the entire body of law instantly
- **`git blame`** — which amendment introduced a specific provision
- Anyone can **fork**, **clone**, and **analyze** as open data

## Case law too

Legislation tells you what the law says. Case law tells you what it *means*. This pipeline also fetches court decisions and manages them the same way — Markdown files with YAML frontmatter, committed with the decision date. Search statutes and case law together with the same Git commands.

---

## Data Sources

All legislation and case law data comes from official government sources. Texts are public domain or freely available under open government licenses.

### Legislation

| Status | Jurisdiction | Laws | Source | Fetcher |
|---|---|---|---|---|
| ✅ | 🇨🇦 Federal (EN) | ~8,800 | [justicecanada/laws-lois-xml](https://github.com/justicecanada/laws-lois-xml) | `federal.py` |
| ✅ | 🇨🇦 Federal (FR) | ~6,400 | Same | `federal.py` |
| ✅ | 🏔️ British Columbia | 884 | [BC Laws CiviX API](https://www.bclaws.gov.bc.ca/civix/) | `bc.py` |
| ✅ | 🇺🇸 US Code | 58 titles | [uscode.house.gov](https://uscode.house.gov/download/download.shtml) | `us_federal.py` |
| 🔜 | 🇺🇸 US CFR | — | [govinfo.gov](https://www.govinfo.gov) | planned |
| 🔜 | 🇨🇦 Ontario, Alberta, Quebec | — | [CanLII API](https://www.canlii.org) | planned |

### Case Law

| Status | Jurisdiction | Cases | Source | Fetcher |
|---|---|---|---|---|
| ✅ | 🇺🇸 SCOTUS + Circuits | 150+ | [CourtListener v4 API](https://www.courtlistener.com/api/rest/v4/) | `courtlistener.py` |
| 🔜 | 🇨🇦 All courts | — | [CanLII API](https://github.com/canlii/API_documentation) | `canlii_cases.py` (ready, awaiting API key) |

## Data Repositories

| Repository | Contents |
|---|---|
| [legalize-ca](https://github.com/mattheogim/legalize-ca) | Canadian legislation (federal EN/FR + BC) |
| [legalize-us](https://github.com/mattheogim/legalize-us) | US Code (54 titles + appendices) |
| [precedent-us](https://github.com/mattheogim/precedent-us) | US court opinions (SCOTUS + 13 circuit courts) |
| [precedent-ca](https://github.com/mattheogim/precedent-ca) | Canadian court opinions (awaiting CanLII API key) |

---

## Quick Start

```bash
git clone https://github.com/mattheogim/legalize-ca-pipeline
cd legalize-ca-pipeline
python -m venv venv && source venv/bin/activate
pip install -e .
```

### Canada — Federal (English + French)

```bash
# Clone Justice Canada's bulk XML (one-time, ~2 GB)
git clone https://github.com/justicecanada/laws-lois-xml

# Run the pipeline
python -m legalize_ca.cli federal \
  --local-xml ./laws-lois-xml \
  --output-dir ./legalize-ca
```

### Canada — British Columbia

```bash
python -m legalize_ca.cli bc --output-dir ./legalize-ca
```

### US — Federal (US Code)

```bash
# Download bulk XML from https://uscode.house.gov/download/download.shtml
python -m legalize_ca.cli us-federal \
  --local-xml ./usc-xml/ \
  --output-dir ./legalize-us
```

---

## Legislation File Format

Each law is a Markdown file with YAML frontmatter:

```markdown
---
title: Criminal Code
identifier: RSC-1985-c-C-46
jurisdiction: federal
lang: eng
law_type: act
status: in_force
country: ca
last_amended: 2025-01-15
source: https://laws-lois.justice.gc.ca/eng/acts/C-46/
---

# Criminal Code

## Part I — General

### 1 — Short Title

This Act may be cited as the Criminal Code.
```

### Frontmatter fields

| Field | Description | Example |
|---|---|---|
| `title` | Official title of the law | `Criminal Code` |
| `identifier` | Canonical citation | `RSC-1985-c-C-46` |
| `jurisdiction` | Jurisdiction slug | `federal`, `bc`, `us-federal` |
| `lang` | Language code | `eng`, `fra` |
| `law_type` | `act` or `regulation` | `act` |
| `status` | `in_force` or `not_in_force` | `in_force` |
| `country` | Country code | `ca`, `us` |
| `source` | Official source URL | `https://laws-lois.justice.gc.ca/...` |

## Case Law File Format (planned)

```markdown
---
case_name: R. v. Jordan
citation: 2016 SCC 27
court: Supreme Court of Canada
court_level: supreme
case_type: criminal
decision_date: 2016-07-08
docket: 36068
source: https://www.canlii.org/en/ca/scc/doc/2016/2016scc27/2016scc27.html
---

# R. v. Jordan

## Headnote

The right to be tried within a reasonable time...

## Judgment

...
```

## Directory Structure

### Legislation

```
legalize-ca/
├── federal/
│   ├── eng/
│   │   ├── rsc-1985-c-c-46.md         # Criminal Code
│   │   ├── sor-2022-123.md            # A federal regulation
│   │   └── ...
│   └── fra/
│       ├── lrc-1985-ch-c-46.md        # Code criminel
│       └── ...
├── bc/
│   ├── sbc-96001.md
│   └── ...

legalize-us/
└── us-federal/
    ├── usc-title-1.md                  # General Provisions
    ├── usc-title-18.md                 # Crimes and Criminal Procedure
    └── ...                              # 58 files total
```

### Case Law (planned)

```
precedent-ca/
├── supreme-court/
│   ├── 2016scc27.md                    # R. v. Jordan
│   └── ...
├── federal-court-appeal/
│   └── ...
├── on-court-appeal/                    # Ontario Court of Appeal
│   └── ...

precedent-us/
├── supreme-court/
│   ├── 410-us-113.md                   # Roe v. Wade
│   └── ...
├── 1st-circuit/
│   └── ...
```

---

## Using Git as a Legal Research Tool

### Search legislation

```bash
git clone https://github.com/mattheogim/legalize-ca
cd legalize-ca

# Search all federal laws for a keyword
grep -r "reasonable doubt" federal/eng/

# Same search in French
grep -r "doute raisonnable" federal/fra/

# Search BC laws
grep -r "strata" bc/
```

### Track amendments

```bash
# Full amendment history of the Criminal Code
git log -- federal/eng/rsc-1985-c-c-46.md

# What exactly changed in the last amendment
git diff HEAD~1 -- federal/eng/rsc-1985-c-c-46.md

# All laws amended in 2024
git log --since="2024-01-01" --until="2024-12-31" --oneline

# State of a law at a specific date
git log --before="2020-01-01" -1 -- federal/eng/rsc-1985-c-c-46.md
```

### Search case law (planned)

```bash
# Search Canadian Supreme Court decisions for a legal concept
grep -rl "reasonable expectation of privacy" precedent-ca/supreme-court/

# Find all cases citing a specific statute
grep -rl "Criminal Code" precedent-ca/

# Track when a case was added
git log -- precedent-ca/supreme-court/2016scc27.md
```

### Legislation + case law together

```bash
# Find the statute AND the cases that interpret it
grep -rl "s. 11(b)" federal/eng/ precedent-ca/
```

---

## Architecture

```
┌──────────────────────────────────────────────────────────────────┐
│                          Sources                                 │
│                                                                  │
│  Justice Canada    BC CiviX    US Code     CanLII    CourtListener│
│  (XML)             (REST)     (USLM XML)  (REST)    (Bulk CSV)   │
└────┬──────────────┬──────────┬───────────┬──────────┬────────────┘
     │              │          │           │          │
     ▼              ▼          ▼           ▼          ▼
┌──────────────────────────────────────────────────────────────────┐
│                        Fetchers                                  │
│                                                                  │
│  federal.py     bc.py    us_federal.py  canlii.py  courtlistener│
│  (legislation)  (legis)  (legislation)  (cases)    (cases)      │
└────────────────────────────┬─────────────────────────────────────┘
                             │
                             ▼
┌──────────────────────────────────────────────────────────────────┐
│              LawDocument / CaseDocument                           │
│                                                                  │
│  YAML frontmatter + Markdown body + raw source                   │
└────────────────────────────┬─────────────────────────────────────┘
                             │
                             ▼
┌──────────────────────────────────────────────────────────────────┐
│                      Writer / Git                                │
│                                                                  │
│  1. Write Markdown file to output directory                      │
│  2. git add + git commit                                         │
│  3. Commit date = promulgation date (laws) or decision date      │
└──────────────────────────────────────────────────────────────────┘
```

### Project structure

```
legalize-ca-pipeline/
├── legalize_ca/
│   ├── __init__.py
│   ├── cli.py                    # CLI entry point
│   ├── models.py                 # LawDocument, CaseDocument, enums
│   ├── utils.py                  # ThrottledClient, helpers
│   ├── writer.py                 # Markdown writer + Git committer
│   └── fetchers/
│       ├── __init__.py
│       ├── federal.py            # 🇨🇦 Federal legislation
│       ├── bc.py                 # 🏔️ British Columbia legislation
│       ├── us_federal.py         # 🇺🇸 US Code
│       ├── canlii.py             # 🇨🇦 Canadian case law (planned)
│       └── courtlistener.py      # 🇺🇸 US case law (planned)
├── .github/
│   └── workflows/
│       └── update.yml            # Daily automation
├── pyproject.toml
├── README.md
└── .gitignore
```

---

## Commit Convention

### Legislation commits

```
add: Criminal Code (RSC-1985-c-C-46)

Source: https://laws-lois.justice.gc.ca/eng/acts/C-46/
Date: 1985-07-01
```

### Case law commits

```
case: R. v. Jordan (2016 SCC 27)

Source: https://www.canlii.org/en/ca/scc/doc/2016/2016scc27/2016scc27.html
Decision: 2016-07-08
Court: Supreme Court of Canada
```

### Infrastructure commits

```
feat: add US Code (USLM) fetcher
fix: handle CiviX sub-document discovery for complex BC laws
docs: update README with case law support
```

---

## Contributing a New Jurisdiction

Want to add your province, state, or country? The pipeline is designed to be extended.

### 1. Create a fetcher

Add a new file to `legalize_ca/fetchers/`. Your fetcher should yield `LawDocument` (for legislation) or `CaseDocument` (for case law) objects.

### 2. Add the jurisdiction enum

In `models.py`, add your jurisdiction to the `Jurisdiction` enum.

### 3. Register the CLI command

In `cli.py`, add a subcommand for your jurisdiction.

### 4. Open a PR

Include: data source URL, license, expected volume, and any known limitations.

### Data source checklist

- [ ] Official or authoritative data source
- [ ] Freely available (open government license or equivalent)
- [ ] Structured format (XML, JSON, or scrapeable HTML)
- [ ] Volume is manageable (estimate file count)

---

## Known Issues

| Issue | Jurisdiction | Description |
|---|---|---|
| Complex container laws | BC | Some acts have deeply nested CiviX directory structures |
| Historical commits | All | Only current consolidated version; per-amendment commits need amendment-level data |
| Unix epoch limit | All | Git doesn't support dates before 1970-01-01; older laws use 1970-01-01 as commit date |

---

## Roadmap

- [x] Canada Federal (EN + FR) — 15,200 laws
- [x] British Columbia — 884 laws
- [x] US Code — 58 titles
- [x] US case law via CourtListener v4 API (SCOTUS + circuits)
- [ ] Canadian case law via CanLII API (fetcher ready, awaiting key)
- [ ] US Code of Federal Regulations (CFR)
- [ ] Ontario, Alberta, Quebec legislation
- [ ] US state laws
- [x] GitHub Actions — daily legislation + weekly precedent sync
- [x] Open-source community — CONTRIBUTING.md, issue templates, help-wanted issues

---

## Changelog

### 2026-04-11

**CourtListener v4 migration**
- New accounts restricted from v3 API; migrated all endpoints to v4
- Cursor-based pagination (v4) replaces page-based (v3)
- Full opinion text via `/api/rest/v4/opinions/?cluster={id}`
- Bootstrapped 20 SCOTUS opinions + 130 circuit court opinions into precedent-us

**Subparagraph fix (BC + Federal)**
- BC fetcher (`bc.py`): was dropping `<subparagraph>`, `<clause>`, `<subclause>` XML elements — all (i), (ii), (A), (B) sub-items were missing from Markdown output
- Federal fetcher (`federal.py`): same issue — `Subparagraph`, `Clause`, `Subclause` elements within `Paragraph` were not being converted
- Both fetchers now handle full nesting depth: section → subsection → paragraph → subparagraph → clause → subclause
- BC Residential Tenancy Act grew from 130KB to 146KB+ after fix

**GitHub Actions**
- Added weekly precedent sync jobs (US via CourtListener, CA via CanLII)
- US Code release point auto-detection (no more hardcoded `119-73`)
- Workflow dispatch with granular target selection (legislation/precedents/per-jurisdiction)

**USLM XML namespace fix (previous session)**
- Real USLM v1.0 uses namespace `http://xml.house.gov/schemas/uslm/1.0`, not `http://schemas.gpo.gov/xml/uslm` (v2.0)
- Added `_detect_ns()` for namespace-agnostic XML parsing
- Fixed line 361 bug: `USLM_NS` → `ns` variable — was causing empty body for all 58 US Code titles

## Inspired By

- [legalize-kr](https://github.com/legalize-kr) — Korean legislation + case law as Git
- [Bundesgit](https://github.com/bundestag/gesetze) — German federal law as Git
- [legalize-dev](https://github.com/legalize-dev) — Spanish legislation as Git

---

## License

Pipeline code: MIT License
Canadian law text: Crown Copyright — [Open Government Licence – Canada](https://open.canada.ca/en/open-government-licence-canada)
BC law text: Crown Copyright (BC) — [Queen's Printer Licence – BC](https://www.bclaws.gov.bc.ca/standards/qplicence.html)
US law text: Public domain ([17 U.S.C. § 105](https://www.law.cornell.edu/uscode/text/17/105))
US case law: Public domain
Canadian case law: Freely available via [CanLII](https://www.canlii.org)
