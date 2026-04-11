# Contributing to legalize-ca-pipeline

Thanks for your interest in contributing! This project aims to make legislation and case law accessible as open data through Git.

## Ways to contribute

### Add a new jurisdiction

This is the most impactful contribution. Each jurisdiction needs a **fetcher** — a Python module that downloads legislation from an official source and converts it to Markdown.

**Before you start:**

1. Open an issue with the title `[Jurisdiction] Country/Province name`
2. Include: data source URL, license, estimated number of laws, language(s)
3. Wait for a thumbs-up before writing code

**Steps:**

1. Fork the repo and create a branch: `git checkout -b feat/add-jurisdiction-name`
2. Create `legalize_ca/fetchers/your_jurisdiction.py`
3. Add the jurisdiction to `Jurisdiction` enum in `models.py`
4. Add a CLI command in `cli.py`
5. Test with a small sample (`--limit 10`)
6. Open a PR

**Your fetcher should:**

- Yield `LawDocument` objects (for legislation) or `CaseDocument` objects (for case law)
- Handle errors gracefully (skip bad files, log warnings)
- Respect rate limits on government APIs (use `ThrottledClient`)
- Include docstring with data source URL and usage example

### Fix bugs or improve existing fetchers

Check the [Issues](https://github.com/mattheogim/legalize-ca-pipeline/issues) tab for known bugs. Some good first issues:

- BC: complex container laws with nested CiviX directories
- Better HTML → Markdown conversion for case law
- Handling edge cases in XML parsing

### Improve documentation

- Fix typos, clarify instructions
- Add examples for using Git as a legal research tool
- Translate README sections

## Development setup

```bash
git clone https://github.com/mattheogim/legalize-ca-pipeline
cd legalize-ca-pipeline
python -m venv venv && source venv/bin/activate
pip install -e ".[dev]"
```

## Code style

- Python 3.11+
- Type hints on function signatures
- Docstrings with data source URLs
- `logger.info` for progress, `logger.error` for failures
- No print statements in library code

## Commit messages

Infrastructure:

```
feat: add Ontario legislation fetcher
fix: handle empty XML response from CiviX API
docs: add contributing guide
```

## Pull request checklist

- [ ] Fetcher yields valid `LawDocument` or `CaseDocument` objects
- [ ] Tested with `--limit 10` and output looks correct
- [ ] Added jurisdiction to `Jurisdiction` enum
- [ ] Added CLI command
- [ ] Updated README jurisdiction table
- [ ] No API keys or secrets committed

## Data source guidelines

We only include data that is:

- From an **official government source** (not third-party aggregators)
- **Freely available** under an open license or public domain
- **Structured** (XML, JSON, or well-formed HTML)

If your jurisdiction's data requires a paid API or is behind a paywall, open an issue to discuss alternatives.

## Questions?

Open an issue or start a discussion. We're happy to help you get started.
