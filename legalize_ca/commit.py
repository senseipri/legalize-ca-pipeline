"""Commit module: Create Git commits with historical dates for each law.

Following legalize-dev conventions:
  - Commit date = official promulgation/amendment date
  - Commit types: [bootstrap], [reform], [new], [repeal]
  - Trailers for source tracking
"""

from __future__ import annotations

import logging
import os
import subprocess
from datetime import date, datetime
from pathlib import Path
from typing import Optional

from .models import LawDocument

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Commit types (following legalize-dev convention)
# ---------------------------------------------------------------------------

BOOTSTRAP = "[bootstrap]"
REFORM = "[reform]"
NEW = "[new]"
REPEAL = "[repeal]"
FIX = "[fix-pipeline]"


# ---------------------------------------------------------------------------
# Git helpers
# ---------------------------------------------------------------------------

def _run_git(args: list[str], cwd: Path, env: Optional[dict] = None) -> subprocess.CompletedProcess:
    """Run a git command in the given directory."""
    cmd = ["git"] + args
    merged_env = {**os.environ, **(env or {})}
    result = subprocess.run(
        cmd,
        cwd=str(cwd),
        capture_output=True,
        text=True,
        env=merged_env,
    )
    if result.returncode != 0:
        logger.error(f"git {' '.join(args)} failed: {result.stderr}")
    return result


def _date_to_git_date(d: date) -> str:
    """Convert a date to Git's date format (ISO 8601).

    For dates before Unix epoch (1970-01-01), use 1970-01-01 as the commit
    date but store the actual date in the commit message.
    """
    if d < date(1970, 1, 1):
        d = date(1970, 1, 1)
    dt = datetime(d.year, d.month, d.day, 12, 0, 0)
    return dt.strftime("%Y-%m-%dT%H:%M:%S+00:00")


# ---------------------------------------------------------------------------
# Repository management
# ---------------------------------------------------------------------------

def init_repo(repo_dir: Path) -> None:
    """Initialize a Git repository if it doesn't exist."""
    git_dir = repo_dir / ".git"
    if not git_dir.exists():
        repo_dir.mkdir(parents=True, exist_ok=True)
        _run_git(["init"], cwd=repo_dir)
        logger.info(f"Initialized git repo at {repo_dir}")

        # Create initial commit
        readme = repo_dir / "README.md"
        readme.write_text(
            "# legalize-ca\n\n"
            "Canadian legislation as Git-tracked Markdown files.\n\n"
            "Each law is a Markdown file with YAML frontmatter.\n"
            "Each amendment is a Git commit with the official promulgation date.\n\n"
            "## Jurisdictions\n\n"
            "- `federal/` — Federal Acts and Regulations\n"
            "- `bc/` — British Columbia Statutes and Regulations\n"
            "- `ab/` — Alberta (experimental, currently CanLII-backed)\n\n"
            "## Data Sources\n\n"
            "- Federal: [Justice Canada](https://laws-lois.justice.gc.ca/)\n"
            "- BC: [BC Laws (CiviX API)](https://www.bclaws.gov.bc.ca/)\n"
            "- Alberta: Alberta King's Printer (authoritative), CanLII (current bootstrap path)\n\n"
            "---\n\n"
            "Built with [legalize-ca-pipeline]"
            "(https://github.com/legalize-ca/legalize-ca-pipeline)\n"
        )
        _run_git(["add", "README.md"], cwd=repo_dir)
        _run_git(["commit", "-m", "Initial commit"], cwd=repo_dir)
        logger.info("Created initial commit with README")


def has_changed(repo_dir: Path) -> bool:
    """Check if there are uncommitted changes in the repo."""
    result = _run_git(["status", "--porcelain"], cwd=repo_dir)
    return bool(result.stdout.strip())


# ---------------------------------------------------------------------------
# Commit creation
# ---------------------------------------------------------------------------

def commit_law(
    doc: LawDocument,
    repo_dir: Path,
    commit_type: str = BOOTSTRAP,
    message_extra: str = "",
) -> Optional[str]:
    """Stage and commit a single law document.

    Uses the law's amendment/enacted date as the commit date.
    Returns the commit hash on success, None on failure.
    """
    file_path = repo_dir / doc.output_path
    rel_path = doc.output_path

    if not file_path.exists():
        logger.warning(f"File not found for commit: {file_path}")
        return None

    # Determine commit date
    commit_date = (
        doc.metadata.last_amended
        or doc.metadata.enacted_date
        or doc.metadata.in_force_date
        or date.today()
    )
    git_date = _date_to_git_date(commit_date)

    # Build commit message
    title = doc.metadata.title
    msg_lines = [
        f"{commit_type} {title}",
        "",
        f"Identifier: {doc.metadata.identifier}",
        f"Jurisdiction: {doc.metadata.jurisdiction.value}",
        f"Type: {doc.metadata.law_type.value}",
        f"Date: {commit_date.isoformat()}",
    ]
    if doc.metadata.source_url:
        msg_lines.append(f"Source: {doc.metadata.source_url}")
    if message_extra:
        msg_lines.append("")
        msg_lines.append(message_extra)

    commit_msg = "\n".join(msg_lines)

    # Stage the file
    result = _run_git(["add", rel_path], cwd=repo_dir)
    if result.returncode != 0:
        return None

    # Check if there are actual changes to commit
    result = _run_git(["diff", "--cached", "--quiet", rel_path], cwd=repo_dir)
    if result.returncode == 0:
        # No changes
        logger.debug(f"No changes for {doc.metadata.identifier}, skipping commit")
        return None

    # Commit with historical date
    env = {
        "GIT_AUTHOR_DATE": git_date,
        "GIT_COMMITTER_DATE": git_date,
    }
    result = _run_git(
        ["commit", "-m", commit_msg],
        cwd=repo_dir,
        env=env,
    )

    if result.returncode == 0:
        # Get commit hash
        hash_result = _run_git(["rev-parse", "HEAD"], cwd=repo_dir)
        commit_hash = hash_result.stdout.strip()[:8]
        logger.info(f"Committed {doc.metadata.identifier} ({commit_date}) [{commit_hash}]")
        return commit_hash

    return None


def commit_batch(
    docs: list[LawDocument],
    repo_dir: Path,
    commit_type: str = BOOTSTRAP,
) -> list[str]:
    """Commit multiple law documents. Returns list of commit hashes."""
    hashes = []

    # Sort by date for chronological commit history
    sorted_docs = sorted(
        docs,
        key=lambda d: (
            d.metadata.last_amended
            or d.metadata.enacted_date
            or d.metadata.in_force_date
            or date.today()
        ),
    )

    for doc in sorted_docs:
        h = commit_law(doc, repo_dir, commit_type=commit_type)
        if h:
            hashes.append(h)

    return hashes
