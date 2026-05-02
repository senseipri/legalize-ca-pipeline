"""Texas statutes fetcher: Parse Texas legislation via statutes.capitol.texas.gov.

Data source:
  - Bulk XML: https://statutes.capitol.texas.gov/docs/{CODE}/xml/{CODE}.xml
  - Browse:   https://statutes.capitol.texas.gov/
  - Starting with Penal Code (PE); expand to all ~30 codes once parser is verified.

Output:
    One .md file per code with YAML frontmatter generated via LawMetadata + transform.py:

    ---
    title: Texas Penal Code
    identifier: PE
    jurisdiction: us-tx
    type: statute
    source_url: https://statutes.capitol.texas.gov/docs/PE/htm/PE.htm
    ---

Example:
    python -m legalize_ca.cli texas --limit 1
"""

from __future__ import annotations

import logging
from typing import Iterator, Optional

from lxml import etree

from ..models import Jurisdiction, LawDocument, LawMetadata, LawStatus, LawType
from ..utils import ThrottledClient

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Endpoints
# ---------------------------------------------------------------------------

TX_BASE = "https://statutes.capitol.texas.gov"
TX_XML_URL = TX_BASE + "/docs/{code_id}/xml/{code_id}.xml"
TX_BROWSE_URL = TX_BASE + "/docs/{code_id}/htm/{code_id}.htm"

# Starting with Penal Code to validate the parser.
# Expand this list once the output is verified.
TX_CODES: list[tuple[str, str]] = [
    ("PE", "Penal Code"),
]


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _classify_tx_law(title: str) -> LawType:
    """Determine LawType for a Texas code."""
    if "constitution" in title.lower():
        return LawType.ACT  # closest analog; extend LawType if needed
    return LawType.ACT


def _tx_xml_to_markdown(xml_bytes: bytes) -> str:
    """Convert Texas statute XML to Markdown."""
    try:
        root = etree.fromstring(xml_bytes)
    except etree.XMLSyntaxError:
        try:
            root = etree.HTML(xml_bytes)
        except Exception:
            return ""
        if root is None:
            return ""

    lines: list[str] = []
    _element_to_md(root, lines, depth=0)
    return "\n".join(lines)


def _element_to_md(el: etree._Element, lines: list[str], depth: int) -> None:
    """Recursively convert Texas statute XML elements to Markdown lines."""
    if not isinstance(el.tag, str):
        return  # skip comments, processing instructions, etc.
    tag = etree.QName(el).localname.lower()

    if tag == "title":
        label   = (el.get("label") or "").strip()
        caption = (el.get("caption") or el.get("heading") or "").strip()
        heading = f"{label} — {caption}" if label and caption else (label or caption or "")
        if heading:
            lines.append(f"# {heading}")
            lines.append("")

    elif tag == "chapter":
        label   = (el.get("label") or "").strip()
        caption = (el.get("caption") or el.get("heading") or "").strip()
        heading = f"{label} — {caption}" if label and caption else (label or caption or "")
        if heading:
            lines.append(f"## {heading}")
            lines.append("")

    elif tag == "subchapter":
        caption = (el.get("caption") or el.get("heading") or "").strip()
        if caption:
            lines.append(f"### {caption}")
            lines.append("")

    elif tag == "section":
        label   = (el.get("label") or "").strip()
        caption = (el.get("caption") or "").strip()
        heading_parts = [p for p in [f"Sec. {label}" if label else "", caption] if p]
        if heading_parts:
            lines.append(f"### {'  '.join(heading_parts)}")
            lines.append("")

    elif tag == "subsection":
        label = (el.get("label") or "").strip()
        text  = _find_text(el, "text")
        if text:
            prefix = f"**{label}** " if label else ""
            lines.append(f"{prefix}{text}")
            lines.append("")

    elif tag == "paragraph":
        label = (el.get("label") or "").strip()
        text  = _find_text(el, "text")
        if text:
            lines.append(f"- **{label}** {text}" if label else f"- {text}")

    elif tag == "subparagraph":
        label = (el.get("label") or "").strip()
        text  = _find_text(el, "text")
        if text:
            lines.append(f"  - **{label}** {text}" if label else f"  - {text}")

    elif tag == "item":
        label = (el.get("label") or "").strip()
        text  = _find_text(el, "text")
        if text:
            lines.append(f"    - **{label}** {text}" if label else f"    - {text}")

    elif tag == "text":
        # Bare <text> not already consumed by a parent handler above
        body = " ".join(el.itertext()).strip()
        if body:
            lines.append(body)
            lines.append("")

    for child in el:
        _element_to_md(child, lines, depth + 1)


def _find_text(el: etree._Element, child_tag: str) -> str:
    """Find a direct child element by local name and extract its full text."""
    for child in el:
        local = etree.QName(child).localname if isinstance(child.tag, str) else ""
        if local.lower() == child_tag.lower():
            return " ".join(child.itertext()).strip()
    return ""


# ---------------------------------------------------------------------------
# Fetcher class
# ---------------------------------------------------------------------------

class TexasFetcher:
    """Fetch and parse Texas statutes from statutes.capitol.texas.gov."""

    def __init__(self, throttle: float = 1.0):
        self.client = ThrottledClient(throttle=throttle)

    def discover_all(self) -> list[dict]:
        """Return the static list of Texas codes as discovery entries.

        Texas does not expose a machine-readable index, so the code list is
        hard-coded from the site's navigation.  Each entry has:
          code_id  – short identifier used in URLs and filenames (e.g. "PE")
          title    – human-readable name (e.g. "Penal Code")
          type     – LawType classification
        """
        logger.info("Enumerating %d Texas codes...", len(TX_CODES))
        return [
            {
                "code_id": code_id,
                "title":   title,
                "type":    _classify_tx_law(title),
            }
            for code_id, title in TX_CODES
        ]

    def fetch_document(self, code_id: str, title: str = "") -> Optional[LawDocument]:
        """Fetch and parse a single Texas code by its short identifier.

        Downloads the bulk XML for the code, converts to Markdown, and
        returns a LawDocument.  Returns None on unrecoverable fetch errors.

        YAML frontmatter (title, identifier, jurisdiction, type, source_url)
        is populated via LawMetadata and serialized by transform.py, not here.
        """
        url = TX_XML_URL.format(code_id=code_id)
        logger.info("Fetching %s (%s)...", title or code_id, url)

        try:
            xml_bytes = self.client.get_xml(url)
        except Exception as e:
            logger.error("Failed to fetch Texas code %s: %s", code_id, e)
            return None

        if not xml_bytes:
            logger.error("Empty response for Texas code %s", code_id)
            return None

        body_md = _tx_xml_to_markdown(xml_bytes)

        # Try to extract the enacted title from the XML itself
        resolved_title = title or code_id
        try:
            root = etree.fromstring(xml_bytes)
            title_el = root.find(".//title") or root.find(".//Title")
            if title_el is not None and title_el.text:
                resolved_title = title_el.text.strip()
        except Exception:
            pass

        metadata = LawMetadata(
            title=resolved_title,
            identifier=code_id,
            jurisdiction=Jurisdiction.US_TX,
            law_type=_classify_tx_law(resolved_title),
            status=LawStatus.IN_FORCE,
            source_url=TX_BROWSE_URL.format(code_id=code_id),
        )

        return LawDocument(
            metadata=metadata,
            body_markdown=body_md,
            raw_xml=xml_bytes.decode("utf-8", errors="replace"),
        )

    def fetch_all(self) -> Iterator[LawDocument]:
        """Fetch all Texas codes.  Yields LawDocument objects."""
        codes = self.discover_all()
        for entry in codes:
            result = self.fetch_document(entry["code_id"], entry["title"])
            if result:
                yield result