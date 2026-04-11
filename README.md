# legalize-ca-pipeline

> Every law a Markdown file. Every amendment a Git commit. Git becomes a legal research tool.

Pipeline that converts legislation from official government XML sources into Git-tracked Markdown files with YAML frontmatter. Each amendment is committed with its actual promulgation date, creating a full version-controlled history of the law.

Inspired by [Bundesgit](https://github.com/bundestag/gesetze) (Germany), [legalize-kr](https://github.com/legalize-kr) (Korea), and the idea that law should be as accessible as code.

---

## Supported Jurisdictions

| Status | Jurisdiction | Laws | Source | Fetcher |
|---|---|---|---|---|
| ✅ | 🇨🇦 Federal (EN) | ~8,800 | [justicecanada/laws-lois-xml](https://github.com/justicecanada/laws-lois-xml) | `federal.py` |
| ✅ | 🇨🇦 Federal (FR) | ~6,400 | Same | `federal.py` |
| ✅ | 🏔️ British Columbia | 884 | [BC Laws CiviX API](https://www.bclaws.gov.bc.ca/civix/) | `bc.py` |
| 🆕 | 🇺🇸 US Federal (USC) | 54 titles | [uscode.house.gov](https://uscode.house.gov/download/download.shtml) | `us_federal.py` |
| 🔜 | 🇺🇸 US CFR | — | [govinfo.gov](https://www.govinfo.gov) | planned |
| 🔜 | 🇨🇦 Ontario | — | [CanLII API](https://www.canlii.org) | planned |
| 🔜 | 🇨🇦 Alberta | — | CanLII API | planned |
| 🔜 | 🇨🇦 Quebec | — | CanLII API | planned |

## Data Repositories

| Repository | Contents |
|---|---|
| [legalize-ca](https://github.com/mattheogim/legalize-ca) | All Canadian legislation (federal EN/FR + provinces) |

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

Output structure:

```
legalize-ca/
├── federal/
│   ├── eng/
│   │   ├── rsc-1985-c-c-46.md         # Criminal Code
│   │   ├── sc-2001-c-27.md            # Immigration and Refugee Protection Act
│   │   ├── sor-2022-123.md            # A federal regulation
│   │   └── ...
│   └── fra/
│       ├── lrc-1985-ch-c-46.md        # Code criminel
│       ├── lc-2001-ch-27.md           # Loi sur l'immigration...
│       └── ...
```

### Canada — British Columbia

```bash
python -m legalize_ca.cli bc --output-dir ./legalize-ca
```

```
legalize-ca/
└── bc/
    ├── sbc-96001.md
    ├── sbc-96002.md
    └── ...
```

### US — Federal (US Code)

```bash
# Option 1: Download from uscode.house.gov (slow, respectful throttle)
python -m legalize_ca.cli us-federal --output-dir ./legalize-us

# Option 2: From local XML (download zip first)
# Download bulk XML from https://uscode.house.gov/download/download.shtml
python -m legalize_ca.cli us-federal \
  --local-xml ./usc-xml/ \
  --output-dir ./legalize-us
```

```
legalize-us/
└── us-federal/
    ├── usc-title-1.md      # General Provisions
    ├── usc-title-5.md      # Government Organization
    ├── usc-title-18.md     # Crimes and Criminal Procedure
    ├── usc-title-26.md     # Internal Revenue Code
    └── ...                  # 54 titles total
```

---

## File Format

Every law is a Markdown file with YAML frontmatter:

```markdown
---
title: Criminal Code
identifier: RSC-1985-c-C-46
jurisdiction: federal
lang: eng
law_type: act
status: in_force
last_amended: 2025-01-15
source: https://laws-lois.justice.gc.ca/eng/acts/C-46/
---

# Criminal Code

## Part I — General

### 1 — Short Title

This Act may be cited as the Criminal Code.

### 2 — Interpretation

In this Act, ...
```

### Frontmatter fields

| Field | Description | Example |
|---|---|---|
| `title` | Official title of the law | `Criminal Code` |
| `identifier` | Canonical citation | `RSC-1985-c-C-46` |
| `jurisdiction` | Jurisdiction slug | `federal`, `bc`, `us-federal` |
| `lang` | Language code (bilingual jurisdictions) | `eng`, `fra` |
| `law_type` | `act` or `regulation` | `act` |
| `status` | `in_force` or `not_in_force` | `in_force` |
| `last_amended` | Date of last known amendment | `2025-01-15` |
| `source` | Official source URL | `https://laws-lois.justice.gc.ca/...` |

---

## Git as a Legal Research Tool

The real power is that Git's built-in tools become legal research tools:

```bash
# Clone the data repo
git clone https://github.com/mattheogim/legalize-ca
cd legalize-ca

# Full amendment history of the Criminal Code
git log -- federal/eng/rsc-1985-c-c-46.md

# What exactly changed in the last amendment
git diff HEAD~1 -- federal/eng/rsc-1985-c-c-46.md

# Search all federal laws for a keyword
grep -r "reasonable doubt" federal/eng/

# Search in French
grep -r "doute raisonnable" federal/fra/

# All laws amended in 2024
git log --since="2024-01-01" --until="2024-12-31" --oneline

# State of the law at a specific historical date
git log --before="2020-01-01" -1 -- federal/eng/rsc-1985-c-c-46.md

# Compare two versions of a law
git diff abc1234..def5678 -- federal/eng/rsc-1985-c-c-46.md

# Who touched this law? (trace amendment provenance)
git log --format="%H %ai %s" -- federal/eng/rsc-1985-c-c-46.md
```

---

## Architecture

```
┌─────────────────────────────────────────────────────────┐
│                        Sources                          │
│                                                         │
│  Justice Canada XML    BC CiviX API    US Code USLM    │
│  (GitHub bulk)         (REST)          (uscode.house)   │
└──────────┬──────────────┬──────────────┬────────────────┘
           │              │              │
           ▼              ▼              ▼
┌─────────────────────────────────────────────────────────┐
│                    Fetchers                              │
│                                                         │
│  federal.py           bc.py          us_federal.py      │
│  - parse XML          - REST API     - parse USLM XML   │
│  - eng + fra          - sub-docs     - zip download      │
│  - acts + regs        - CiviX NS     - 54 titles         │
└──────────┬──────────────┬──────────────┬────────────────┘
           │              │              │
           ▼              ▼              ▼
┌─────────────────────────────────────────────────────────┐
│                    LawDocument                           │
│                                                         │
│  metadata: LawMetadata (title, identifier, jurisdiction,│
│            lang, law_type, status, source_url, ...)     │
│  body_markdown: str                                     │
│  raw_xml: str                                           │
└─────────────────────────┬───────────────────────────────┘
                          │
                          ▼
┌─────────────────────────────────────────────────────────┐
│                    Writer / Git                          │
│                                                         │
│  1. Write {jurisdiction}/{lang}/{slug}.md               │
│  2. git add + git commit                                │
│  3. Commit date = promulgation date                     │
└─────────────────────────────────────────────────────────┘
```

### Project structure

```
legalize-ca-pipeline/
├── legalize_ca/
│   ├── __init__.py
│   ├── cli.py                    # CLI entry point
│   ├── models.py                 # LawDocument, LawMetadata, enums
│   ├── utils.py                  # ThrottledClient, helpers
│   ├── writer.py                 # Markdown writer + Git committer
│   └── fetchers/
│       ├── __init__.py
│       ├── federal.py            # 🇨🇦 Federal (Justice Canada XML)
│       ├── bc.py                 # 🏔️ British Columbia (CiviX API)
│       └── us_federal.py         # 🇺🇸 US Code (USLM XML)
├── .github/
│   └── workflows/
│       └── update.yml            # Daily automation
├── pyproject.toml
├── README.md
└── .gitignore
```

---

## Contributing a New Jurisdiction

Want to add your province, state, or country? The pipeline is designed to be extended.

### 1. Create a fetcher

Add a new file to `legalize_ca/fetchers/`. Your fetcher should:

```python
from ..models import LawDocument, LawMetadata, Jurisdiction, LawType, LawStatus

class MyJurisdictionFetcher:
    def fetch_all(self) -> Iterator[LawDocument]:
        """Yield LawDocument for each law in this jurisdiction."""
        for law_xml in self._get_laws():
            yield LawDocument(
                metadata=LawMetadata(
                    title="...",
                    identifier="...",
                    jurisdiction=Jurisdiction.MY_JURISDICTION,
                    law_type=LawType.ACT,
                    status=LawStatus.IN_FORCE,
                    source_url="...",
                ),
                body_markdown="...",
                raw_xml="...",
            )
```

### 2. Add the jurisdiction enum

In `models.py`, add your jurisdiction:

```python
class Jurisdiction(str, Enum):
    FEDERAL = "federal"
    BC = "bc"
    US_FEDERAL = "us-federal"
    MY_JURISDICTION = "my-jurisdiction"  # ← add here
```

### 3. Register the CLI command

In `cli.py`, add a subcommand for your jurisdiction.

### 4. Open a PR

Include in your PR description:
- Data source URL and license
- Number of laws expected
- Any known limitations

### Data source checklist

Before starting a new jurisdiction, verify:

- [ ] Official XML or structured data source exists
- [ ] Data is publicly available (open government license or equivalent)
- [ ] No authentication required, or API key is freely available
- [ ] Volume is manageable (estimate file count)

---

## Commit Convention

Git commits for law files follow this pattern:

```
{action}: {law_title} ({identifier})

Source: {source_url}
Date: {promulgation_date}
```

Example:

```
add: Criminal Code (RSC-1985-c-C-46)

Source: https://laws-lois.justice.gc.ca/eng/acts/C-46/
Date: 1985-07-01
```

Pipeline infrastructure commits use conventional prefixes:

```
feat: add US Code (USLM) fetcher
fix: handle CiviX sub-document discovery for complex BC laws
docs: update README with US jurisdiction
```

---

## Known Issues

| Issue | Jurisdiction | Description |
|---|---|---|
| Complex container laws | BC | Some acts (e.g. Workers Compensation Act) have deeply nested CiviX directory structures — `_01` sub-document pattern fails, needs recursive discovery |
| Empty titles | US | Some USC title numbers are reserved or repealed — fetcher skips these gracefully |
| Historical commits | All | Only the current consolidated version is committed; per-amendment commits require amendment-level data from sources |

---

## Roadmap

- [x] Canada Federal (EN + FR)
- [x] British Columbia
- [x] US Code (54 titles)
- [ ] US Code of Federal Regulations (CFR)
- [ ] Ontario, Alberta, Quebec (CanLII)
- [ ] US state laws (starting with California, New York)
- [ ] GitHub Actions daily updates
- [ ] Contributing guide + issue templates
- [ ] Open-source community for jurisdiction plugins

---

## License

Pipeline code: MIT License
Canadian law text: Crown Copyright — [Open Government Licence – Canada](https://open.canada.ca/en/open-government-licence-canada)
BC law text: Crown Copyright (BC) — [Queen's Printer Licence – BC](https://www.bclaws.gov.bc.ca/standards/qplicence.html)
US law text: Public domain (17 U.S.C. § 105)
