# legalize-ca-pipeline

Pipeline to convert Canadian federal and provincial legislation into Git-tracked Markdown files. Every law becomes a Markdown file with YAML frontmatter, and every amendment becomes a Git commit dated to the official promulgation date.

Part of the [Legalize](https://legalize.dev/) ecosystem — legislation as code.

## Supported Jurisdictions

| Jurisdiction | Primary source | Status |
|---|---|---|
| Federal | [Justice Canada XML](https://github.com/justicecanada/laws-lois-xml) | ✅ Implemented |
| British Columbia | [BC Laws CiviX API](https://www.bclaws.gov.bc.ca/civix/) | ✅ Implemented |
| Alberta | Alberta King's Printer (official) / CanLII (current bootstrap path) | ⚠️ Experimental |

## Quick Start

```bash
# Install
pip install -e .

# Fetch federal Acts (bootstrap)
legalize-ca federal --output-dir ./legalize-ca --limit 10

# Fetch BC legislation
legalize-ca bc --output-dir ./legalize-ca --limit 10

# Fetch Alberta legislation via CanLII (current bootstrap path)
legalize-ca ab --api-key "$CANLII_API_KEY" --output-dir ./legalize-ca-ab --limit 10

# Fetch everything
legalize-ca all --output-dir ./legalize-ca

# Faster: use local clone of Justice Canada XML
git clone https://github.com/justicecanada/laws-lois-xml.git
legalize-ca federal --local-xml ./laws-lois-xml --output-dir ./legalize-ca
```

## Output Format

Each law is a Markdown file with YAML frontmatter:

```markdown
---
title: Canada Labour Code
identifier: R.S.C., 1985, c. L-2
jurisdiction: federal
law_type: act
status: in_force
country: ca
last_amended: '2024-06-20'
source: https://laws-lois.justice.gc.ca/eng/acts/R.S.C., 1985, c. L-2/
---

## PART I - Industrial Relations

##### 1 Purpose

The purpose of this Part is to promote industrial peace.

**(1)** This Part applies to employees in the federal jurisdiction.
```

## Architecture

```
Fetch (jurisdiction-specific)
  │  Federal: Justice Canada XML / GitHub bulk
  │  BC: CiviX REST API → XML
  ▼
Transform (shared)
  │  XML → Markdown + YAML frontmatter
  ▼
Commit (shared)
  │  Git commit with historical date
  │  Commit types: [bootstrap], [reform], [new], [repeal]
  ▼
Output: Git repository with legislative history
```

## Source Hierarchy

- Federal: Justice Canada is the authoritative online source for consolidated federal Acts and regulations, and Justice Canada directly publishes the bulk XML repository used here.
- British Columbia: BC Laws / CiviX is the authoritative machine-readable source operated by the King's Printer. The online consolidation is government-operated, but BC distinguishes its official print versions from the web consolidation.
- Alberta: Alberta King's Printer is the authoritative source. This project does not yet have a direct Alberta King's Printer fetcher, so the current `ab` command uses CanLII as a bootstrap path until an official-machine-readable Alberta integration is added.
- Ontario / Quebec: current support is CanLII-based and should be treated as bootstrap-grade until jurisdiction-specific official source integrations are added.

## Project Structure

```
legalize_ca/
├── __init__.py
├── models.py          # LawMetadata, LawDocument, enums
├── utils.py           # HTTP client, rate limiting, atomic I/O
├── transform.py       # XML → Markdown rendering
├── commit.py          # Git operations with historical dates
├── cli.py             # Click CLI entry point
└── fetchers/
    ├── __init__.py
    ├── federal.py     # Justice Canada XML parser
    └── bc.py          # BC Laws CiviX API client
```

## Adding a New Province

1. Create `legalize_ca/fetchers/{province}.py`
2. Implement a fetcher class with `discover_all()` and `fetch_document()` methods
3. Return `LawDocument` objects with proper `LawMetadata`
4. Add a CLI command in `cli.py`
5. Add tests in `tests/`

## Development

```bash
pip install -e ".[dev]"
pytest tests/ -v
ruff check .
```

## Data Sources & Licenses

- **Federal**: Open Government Licence — Canada (commercial + non-commercial OK)
- **BC**: Queen's Printer Licence — BC v1.0 (commercial + non-commercial OK)
- **Alberta**: authoritative source is Alberta King's Printer; current pipeline integration is CanLII-backed

## Related Projects

- [legalize-dev](https://github.com/legalize-dev) — Multi-country legislation as code
- [legalize-kr](https://github.com/legalize-kr/legalize-kr) — South Korean laws as Git
- [legalize-es](https://github.com/legalize-dev/legalize-es) — Spanish legislation (12,000+ norms)

## License

MIT
