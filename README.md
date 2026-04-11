# legalize-ca-pipeline

Canadian legislation as Git-tracked Markdown — the conversion pipeline.

## What it does

Converts Canadian federal and provincial legislation from official XML/API sources
into Markdown files with YAML frontmatter. Each law is one file, each amendment is
a Git commit timestamped to the official promulgation date.

## Output structure

```
legalize-ca/
├── federal/
│   ├── eng/          # English federal acts + regulations (~5,800 files)
│   └── fra/          # French federal acts + regulations (~5,800 files)
├── bc/               # British Columbia acts (~884 files)
└── README.md
```

## Supported jurisdictions

| Jurisdiction | Source | Status |
|---|---|---|
| Federal (EN) | [Justice Canada XML](https://github.com/justicecanada/laws-lois-xml) | ✅ Working |
| Federal (FR) | Justice Canada XML | ✅ Working |
| British Columbia | [BC Laws CiviX API](https://www.bclaws.gov.bc.ca/civix/) | ✅ Working |
| Alberta | CanLII API | ⚠️ Experimental |

## Quick start

```bash
pip install -e .

# Federal (from local XML clone — fastest)
git clone https://github.com/justicecanada/laws-lois-xml.git
legalize-ca federal --local-xml laws-lois-xml --output-dir ../legalize-ca

# BC (from CiviX API)
legalize-ca bc --output-dir ../legalize-ca
```

## Output format

Each law is a Markdown file with YAML frontmatter:

```yaml
---
title: Access to Information Act
identifier: access-to-information-act
jurisdiction: federal
law_type: act
status: in_force
country: ca
lang: eng
last_amended: '2025-06-02'
source: https://laws-lois.justice.gc.ca/eng/acts/A-1/
---

##### 1 Purpose

The purpose of this Act is to extend the present laws...
```

## Known issues (2026-04-11)

### Federal (fixed)

| Issue | Cause | Fix |
|---|---|---|
| French files mixed in | `glob("**/*.xml")` scanned all languages | Filter to eng/ + fra/ separately with lang tag |
| source URL 404s | Used citation string as URL path | Use XML filename stem (matches Justice Canada URL) |

### British Columbia

| Issue | Cause | Fix |
|---|---|---|
| Empty body content | CiviX returns empty for base doc_id | Fetch sub-documents via `{doc_id}_01` |
| Parser crash on some XMLs | Comment/PI nodes have non-string `.tag` | Added type guard |
| Complex acts empty body | Container laws (e.g. Workers Comp) use nested dirs | **Open** — needs recursive discovery |

## Architecture

```
fetch (XML/API) → parse (LawDocument) → transform (Markdown) → commit (Git)
```

- `fetchers/federal.py` — Justice Canada XML parser
- `fetchers/bc.py` — BC Laws CiviX API client
- `fetchers/canlii.py` — CanLII API (Alberta, Ontario, Quebec)
- `models.py` — LawDocument, LawMetadata
- `transform.py` — Markdown rendering with YAML frontmatter
- `commit.py` — Git operations

## License

Federal content: Open Government Licence — Canada.
BC content: Queen's Printer Licence — BC v1.0.
Pipeline code: MIT.
