"""BC Laws fetcher: Parse British Columbia legislation via CiviX API.

Data source:
  - CiviX API: https://www.bclaws.gov.bc.ca/civix/
  - API docs:  https://www.bclaws.gov.bc.ca/civix/template/complete/api/index.html
  - XML docs:  Append /xml to any document URL

Content API structure:
  /civix/content/complete/statreg/          → alphabetical dirs (-- A --, -- B --, ...)
  /civix/content/complete/statreg/{dir_id}  → document entries within that letter
  /civix/document/id/complete/statreg/{doc_id}/xml → full XML of a law
"""

from __future__ import annotations

import logging
import re
from datetime import date, datetime
from typing import Iterator, Optional

from lxml import etree

from ..models import Jurisdiction, LawDocument, LawMetadata, LawStatus, LawType
from ..utils import ThrottledClient

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# CiviX API endpoints
# ---------------------------------------------------------------------------

CIVIX_BASE = "https://www.bclaws.gov.bc.ca/civix"
CONTENT_URL = f"{CIVIX_BASE}/content/complete/statreg"
DOC_CONTENT_URL = CIVIX_BASE + "/content/complete/statreg/{doc_id}/"
DOC_XML_URL = f"{CIVIX_BASE}/document/id/complete/statreg/{{doc_id}}/xml"


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _parse_date_bc(date_str: str) -> Optional[date]:
    """Parse BC Laws date formats."""
    if not date_str:
        return None
    for fmt in ("%B %d, %Y", "%Y-%m-%d", "%Y/%m/%d", "%b %d, %Y"):
        try:
            return datetime.strptime(date_str.strip(), fmt).date()
        except ValueError:
            continue
    return None


def _classify_bc_law(title: str, doc_id: str) -> LawType:
    """Determine if a BC law is an Act or Regulation based on title/id."""
    title_lower = title.lower()
    if "regulation" in title_lower or "reg" in doc_id.lower():
        return LawType.REGULATION
    return LawType.ACT


def _bc_xml_to_markdown(xml_bytes: bytes) -> str:
    """Convert BC Laws XML to Markdown."""
    try:
        root = etree.fromstring(xml_bytes)
    except etree.XMLSyntaxError:
        try:
            root = etree.HTML(xml_bytes)
        except Exception:
            return ""
        if root is None:
            return ""

    lines = []
    _bc_element_to_md(root, lines, depth=0)
    return "\n".join(lines)


def _bc_element_to_md(el: etree._Element, lines: list[str], depth: int) -> None:
    """Recursively convert BC Laws XML elements to Markdown lines."""
    if not isinstance(el.tag, str):
        return  # skip comments, processing instructions, etc.
    tag = etree.QName(el).localname.lower()

    if tag == "part":
        title = _bc_find_text(el, "title") or _bc_find_text(el, "heading")
        num = _bc_find_text(el, "num") or _bc_find_text(el, "label")
        heading = f"{num} - {title}" if num and title else (title or num or "")
        if heading:
            lines.append(f"# {heading}")
            lines.append("")

    elif tag == "division":
        title = _bc_find_text(el, "title") or _bc_find_text(el, "heading")
        num = _bc_find_text(el, "num") or _bc_find_text(el, "label")
        heading = f"{num} - {title}" if num and title else (title or num or "")
        if heading:
            lines.append(f"### {heading}")
            lines.append("")

    elif tag == "section":
        num = _bc_find_text(el, "num") or ""
        marginal = _bc_find_text(el, "marginalnote") or ""
        heading_parts = [p for p in [num, marginal] if p]
        if heading_parts:
            lines.append(f"##### {' '.join(heading_parts)}")
            lines.append("")
        text = _bc_find_text(el, "text")
        if text:
            lines.append(text)
            lines.append("")

    elif tag == "subsection":
        num = _bc_find_text(el, "num") or ""
        text = _bc_find_text(el, "text")
        if text:
            prefix = f"**{num}** " if num else ""
            lines.append(f"{prefix}{text}")
            lines.append("")

    elif tag == "paragraph":
        num = _bc_find_text(el, "num") or ""
        text = _bc_find_text(el, "text")
        if text:
            prefix = f"  **{num}** " if num else "  "
            lines.append(f"{prefix}{text}")

    elif tag == "subparagraph":
        num = _bc_find_text(el, "num") or ""
        text = _bc_find_text(el, "text")
        if text:
            prefix = f"    **{num}** " if num else "    "
            lines.append(f"{prefix}{text}")

    elif tag == "clause":
        num = _bc_find_text(el, "num") or ""
        text = _bc_find_text(el, "text")
        if text:
            prefix = f"      **{num}** " if num else "      "
            lines.append(f"{prefix}{text}")

    elif tag == "subclause":
        num = _bc_find_text(el, "num") or ""
        text = _bc_find_text(el, "text")
        if text:
            prefix = f"        **{num}** " if num else "        "
            lines.append(f"{prefix}{text}")

    elif tag in ("definition", "defterm"):
        term = _bc_find_text(el, "defterm") or _bc_find_text(el, "term")
        if term:
            lines.append(f"**{term}**")
        text = _bc_find_text(el, "text") or _bc_find_text(el, "def")
        if text:
            lines.append(f"  {text}")
        lines.append("")

    for child in el:
        _bc_element_to_md(child, lines, depth + 1)


def _bc_find_text(el: etree._Element, child_tag: str) -> str:
    """Find a child element by local name and extract its full text."""
    for child in el:
        local = etree.QName(child).localname if isinstance(child.tag, str) else ""
        if local.lower() == child_tag.lower():
            return _bc_extract_all_text(child)
    return ""


def _bc_extract_all_text(el: etree._Element) -> str:
    """Extract all text from an element and its descendants."""
    parts = []
    if el.text:
        parts.append(el.text)
    for child in el:
        parts.append(_bc_extract_all_text(child))
        if child.tail:
            parts.append(child.tail)
    return " ".join(parts).strip()


# ---------------------------------------------------------------------------
# CiviX XML directory parsing
# ---------------------------------------------------------------------------

def _parse_civix_dir(xml_bytes: bytes) -> list[dict]:
    """Parse a CiviX directory listing XML response.

    Returns list of dicts with: doc_id, title, is_dir, doc_type
    The XML structure uses <dir> elements with child elements like:
      <CIVIX_DOCUMENT_ID>, <CIVIX_DOCUMENT_TITLE>, <CIVIX_DOCUMENT_TYPE>
    """
    entries = []
    try:
        root = etree.fromstring(xml_bytes)
    except etree.XMLSyntaxError:
        logger.error("Failed to parse CiviX directory XML")
        return entries

    # Find all <dir> elements (direct children or nested)
    for dir_el in root.iter("dir"):
        doc_id = ""
        title = ""
        doc_type = ""
        is_dir = False

        for child in dir_el:
            local = etree.QName(child).localname if isinstance(child.tag, str) else child.tag
            text = (child.text or "").strip()

            if local == "CIVIX_DOCUMENT_ID":
                doc_id = text
            elif local == "CIVIX_DOCUMENT_TITLE":
                title = text
            elif local == "CIVIX_DOCUMENT_TYPE":
                doc_type = text
                is_dir = text.lower() == "dir"
            elif local == "CIVIX_DOCUMENT_VISIBLE":
                pass  # we might filter on this later

        if doc_id:
            entries.append({
                "doc_id": doc_id,
                "title": title,
                "is_dir": is_dir,
                "doc_type": doc_type,
            })

    return entries


# ---------------------------------------------------------------------------
# Fetcher class
# ---------------------------------------------------------------------------

class BCFetcher:
    """Fetch and parse British Columbia legislation via CiviX API."""

    def __init__(self, throttle: float = 0.5):
        self.client = ThrottledClient(throttle=throttle)

    def discover_all(self) -> list[dict]:
        """Discover all BC statutes and regulations.

        CiviX API structure (3 levels):
          Level 1: /statreg/           → alphabetical dirs (-- A --, -- B --, ...)
          Level 2: /statreg/{id}/      → law dirs (each Act/Reg is also type=dir)
          Level 3: /statreg/{law_id}/  → document parts within a law

        At Level 2, each law entry is type=dir but has a meaningful title
        like "Adoption Act". We treat these as the laws to fetch.
        We distinguish letter-group dirs (titles like "-- A --") from law dirs.
        """
        logger.info("Discovering BC laws via CiviX API...")
        documents = []

        try:
            # Step 1: Get top-level alphabetical directories
            resp = self.client.get(f"{CONTENT_URL}/")
            top_entries = _parse_civix_dir(resp.content)
            # Letter dirs have titles like "-- A --"
            letter_dirs = [e for e in top_entries if e["title"].startswith("--")]
            logger.info(f"Found {len(letter_dirs)} alphabetical directories")

            # Step 2: For each letter dir, get the law entries
            for letter in letter_dirs:
                logger.debug(f"Scanning directory: {letter['title']}")
                try:
                    resp = self.client.get(f"{CONTENT_URL}/{letter['doc_id']}/")
                    entries = _parse_civix_dir(resp.content)

                    for entry in entries:
                        title = entry["title"]
                        # Skip letter-group headers (-- A --, -- B --, etc.)
                        if title.startswith("--"):
                            continue
                        # Skip empty titles
                        if not title:
                            continue

                        documents.append({
                            "doc_id": entry["doc_id"],
                            "title": title,
                            "type": _classify_bc_law(title, entry["doc_id"]),
                        })
                except Exception as e:
                    logger.error(f"Failed to scan directory {letter['title']}: {e}")

        except Exception as e:
            logger.error(f"Failed to discover BC laws: {e}")

        logger.info(f"Found {len(documents)} BC laws")
        return documents

    def _discover_sub_docs(self, doc_id: str) -> list[str]:
        """Discover sub-document IDs for a BC law (e.g., 00003 -> [00003_01])."""
        url = DOC_CONTENT_URL.format(doc_id=doc_id)
        try:
            resp = self.client.get(url)
            entries = _parse_civix_dir(resp.content)
            sub_ids = [e["doc_id"] for e in entries if not e["is_dir"] and e["doc_id"]]
            return sorted(sub_ids) if sub_ids else [f"{doc_id}_01"]
        except Exception as e:
            logger.debug(f"Could not discover sub-docs for {doc_id}: {e}")
            return [f"{doc_id}_01"]

    def fetch_document(self, doc_id: str, title: str = "") -> Optional[LawDocument]:
        """Fetch and parse a single BC law by document ID.

        CiviX stores actual content in sub-documents (e.g., 00003_01).
        We discover all sub-docs and concatenate their content.
        """
        sub_ids = self._discover_sub_docs(doc_id)

        all_md_parts = []
        first_xml = None
        for sub_id in sub_ids:
            url = DOC_XML_URL.format(doc_id=sub_id)
            try:
                xml_bytes = self.client.get_xml(url)
                if not xml_bytes:
                    continue
                if first_xml is None:
                    first_xml = xml_bytes
                md_part = _bc_xml_to_markdown(xml_bytes)
                if md_part.strip():
                    all_md_parts.append(md_part)
            except Exception as e:
                logger.error(f"Failed to fetch/parse BC sub-doc {sub_id}: {e}")

        body_md = "\n\n".join(all_md_parts)
        xml_bytes = first_xml or b""

        law_type = _classify_bc_law(title or doc_id, doc_id)

        curr_date = None
        try:
            if xml_bytes:
                root = etree.fromstring(xml_bytes)
                title_el = root.find(".//{http://www.gov.bc.ca/2013/legislation/act}title")
                if title_el is None:
                    title_el = root.find(".//title") or root.find(".//Title")
                if title_el is not None and title_el.text:
                    title = title_el.text.strip()
                curr_date_el = root.find(".//currentdate") or root.find(".//CurrentDate")
                if curr_date_el is not None and curr_date_el.text:
                    curr_date = _parse_date_bc(curr_date_el.text)
        except Exception:
            pass

        identifier = f"SBC-{doc_id}" if not doc_id.startswith("SBC") else doc_id

        metadata = LawMetadata(
            title=title or doc_id,
            identifier=identifier,
            jurisdiction=Jurisdiction.BC,
            law_type=law_type,
            status=LawStatus.IN_FORCE,
            last_amended=curr_date,
            source_url=f"https://www.bclaws.gov.bc.ca/civix/document/id/complete/statreg/{doc_id}",
        )

        return LawDocument(
            metadata=metadata,
            body_markdown=body_md,
            raw_xml=xml_bytes.decode("utf-8", errors="replace") if xml_bytes else "",
        )
    def fetch_all(self) -> Iterator[LawDocument]:
        """Fetch all BC laws. Yields LawDocument objects."""
        docs = self.discover_all()
        for doc_info in docs:
            result = self.fetch_document(doc_info["doc_id"], doc_info["title"])
            if result:
                yield result
