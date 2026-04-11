"""Transform: Convert parsed LawDocuments into Markdown files with YAML frontmatter."""

from __future__ import annotations

import logging
from pathlib import Path

import yaml

from .models import LawDocument
from .utils import atomic_write

logger = logging.getLogger(__name__)


def render_frontmatter(metadata_dict: dict) -> str:
    """Render a YAML frontmatter block."""
    # Use default_flow_style=False for readable YAML
    yml = yaml.dump(
        metadata_dict,
        default_flow_style=False,
        allow_unicode=True,
        sort_keys=False,
    ).strip()
    return f"---\n{yml}\n---"


def render_markdown(doc: LawDocument) -> str:
    """Render a full Markdown file from a LawDocument."""
    frontmatter = render_frontmatter(doc.metadata.to_frontmatter())
    body = doc.body_markdown.strip()
    return f"{frontmatter}\n\n{body}\n"


def write_law(doc: LawDocument, output_dir: Path) -> Path:
    """Write a single law document as Markdown to the output directory.

    Returns the path of the written file.
    """
    content = render_markdown(doc)
    out_path = output_dir / doc.output_path
    atomic_write(out_path, content)
    logger.info(f"Wrote {out_path}")
    return out_path


def write_laws(docs: list[LawDocument], output_dir: Path) -> list[Path]:
    """Write multiple law documents. Returns list of written paths."""
    paths = []
    for doc in docs:
        try:
            p = write_law(doc, output_dir)
            paths.append(p)
        except Exception as e:
            logger.error(f"Failed to write {doc.metadata.identifier}: {e}")
    return paths
