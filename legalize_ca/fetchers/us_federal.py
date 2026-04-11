"""US Federal fetcher: Parse US Code (USC) from USLM XML.

Data sources:
 - Bulk XML download: https://uscode.house.gov/download/download.shtml
 - USLM schema: https://github.com/usgpo/uslm
 - GovInfo API: https://www.govinfo.gov/features/beta-uslm-xml

Usage:
  # From a local directory of extracted USLM XML files:
  fetcher = USFederalFetcher()
  for doc in fetcher.fetch_from_local_xml(Path("usc-xml/")):
      print(doc.metadata.title, doc.output_path)

  # From the web (downloads per-title zips):
  for doc in fetcher.fetch_all():
      print(doc.metadata.title)
"""

from __future__ import annotations

import logging
import re
import zipfile
import io
from datetime import date
from pathlib import Path
from typing import Iterator, Optional

from lxml import etree

from ..models import Jurisdiction, LawDocument, LawMetadata, LawStatus, LawType
from ..utils import ThrottledClient

logger = logging.getLogger(__name__)

# Constants
USCODE_BASE = "https://uscode.house.gov"
DOWNLOAD_PAGE = f"{USCODE_BASE}/download/download.shtml"

# Release-point URL pattern — titles 1–54, zero-padded to 2 digits
# Example: xml_usc01@119-73.zip for Title 1 at PL 119-73
# The release point (e.g. "119-73") changes with each public law update.
TITLE_ZIP_TEMPLATE = f"{USCODE_BASE}/download/releasepoints/us/pl/{{release}}/xml_usc{{title_num}}@{{release}}.zip"

# All 54 current USC title numbers (some are reserved/empty but included for completeness)
USC_TITLES = list(range(1, 55))

# USLM namespace
USLM_NS = "http://schemas.gpo.gov/xml/uslm"
USLM_NS_V1 = "http://xml.house.gov/schemas/uslm/1.0"
DC_NS = "http://purl.org/dc/elements/1.1/"
NS = {
    "uslm": USLM_NS,
    "dc": DC_NS,
}


# ---------------------------------------------------------------------------
# XML → Markdown conversion
# ---------------------------------------------------------------------------

def _extract_text(el: Optional[etree._Element]) -> str:
    """Recursively extract all text content from an element."""
    if el is None:
        return ""
    parts = []
    if el.text:
        parts.append(el.text)
    for child in el:
        if not isinstance(child.tag, str):
            if child.tail:
                parts.append(child.tail)
            continue
        local = etree.QName(child).localname
        child_text = _extract_text(child)
        if local in ("ref", "externalRef"):
            parts.append(child_text)
        elif local in ("i", "emphasis"):
            parts.append(f"*{child_text}*")
        elif local in ("b", "bold"):
            parts.append(f"**{child_text}**")
        else:
            parts.append(child_text)
        if child.tail:
            parts.append(child.tail)
    return "".join(parts).strip()



def _ns_of(el) -> str:
    """Get the namespace URI of an element."""
    if isinstance(el.tag, str) and el.tag.startswith("{"):
        return el.tag.split("}")[0] + "}"
    return ""


def _find(el, tag):
    """Find child element by local tag name, namespace-agnostic."""
    ns = _ns_of(el)
    result = el.find(f"{ns}{tag}")
    if result is None:
        result = el.find(tag)
    return result


def _findall(el, tag):
    """Find all child elements by local tag name, namespace-agnostic."""
    ns = _ns_of(el)
    results = el.findall(f"{ns}{tag}")
    if not results:
        results = el.findall(tag)
    return results


def _findall_recursive(el, tag):
    """Find all descendant elements by local tag name."""
    ns = _ns_of(el)
    results = el.findall(f".//{ns}{tag}")
    if not results:
        results = el.findall(f".//{tag}")
    return results


def _num_text(el: etree._Element) -> str:
    """Get the <num> value from an element, or empty string."""
    num = _find(el, "num")
    if num is not None:
        val = num.get("value", "") or _extract_text(num)
        return val.strip()
    return ""


def _heading_text(el: etree._Element) -> str:
    """Get the <heading> text from an element."""
    heading = _find(el, "heading")
    if heading is not None:
        return _extract_text(heading)
    return ""


def _level_to_md(el: etree._Element, depth: int = 0) -> str:
    """Convert a USLM hierarchical <level>, <section>, <subsection>, etc. to Markdown.

    USLM uses a generic <level> element (or named variants like <section>,
    <subsection>, <paragraph>, <subparagraph>, <chapter>, <subchapter>)
    at arbitrary depth.  Each may contain:
      - <num>       — section/paragraph number
      - <heading>   — optional heading
      - <chapeau>   — introductory text before sub-levels
      - <text>      — content text
      - <content>   — wrapper around mixed text / sub-levels
      - child levels
    """
    if not isinstance(el.tag, str):
        return ""

    local = etree.QName(el).localname
    lines: list[str] = []

    num = _num_text(el)
    heading = _heading_text(el)

    # Determine Markdown heading level from depth
    # depth 0 = title/part → #, depth 1 = chapter → ##, depth 2 = subchapter → ###
    # depth 3+ = section-level → ##### (flat, matching Canadian style)
    if depth <= 3:
        md_level = "#" * min(depth + 1, 4)
    else:
        md_level = "#####"

    # Build heading line
    heading_parts = []
    if num:
        heading_parts.append(num)
    if heading:
        heading_parts.append(heading)

    # Named structural levels get headings
    structural = {
        "title", "subtitle", "part", "subpart", "chapter", "subchapter",
        "division", "subdivision", "article", "subarticle",
    }
    section_like = {
        "section", "subsection", "paragraph", "subparagraph",
        "clause", "subclause", "item", "subitem",
    }

    if local in structural and heading_parts:
        lines.append(f"{md_level} {' — '.join(heading_parts)}")
        lines.append("")
    elif local in section_like and heading_parts:
        if depth <= 3:
            lines.append(f"##### {' '.join(heading_parts)}")
            lines.append("")
        else:
            # Inline label for deep nesting
            label = f"**{num}**" if num else ""
            if heading:
                label += f" {heading}" if label else heading
            if label:
                lines.append(label)
                lines.append("")
    elif local == "level" and heading_parts:
        lines.append(f"{md_level} {' '.join(heading_parts)}")
        lines.append("")

    # Chapeau (introductory text before sub-elements)
    for chapeau in _findall(el, "chapeau"):
        txt = _extract_text(chapeau)
        if txt:
            lines.append(txt)
            lines.append("")
    # Direct <text> or <p> children
    for tag in ("text", "p"):
        for text_el in _findall(el, tag):
            txt = _extract_text(text_el)
            if txt:
                if local in section_like and num and depth > 3:
                    lines.append(f"**{num}** {txt}")
                else:
                    lines.append(txt)
                lines.append("")
    # <content> wrapper — recurse into its children
    for content in _findall(el, "content"):
        lines.append(_level_to_md(content, depth))
    # Child levels (recursive)
    all_level_tags = structural | section_like | {"level"}
    for child in el:
        if not isinstance(child.tag, str):
            continue
        child_local = etree.QName(child).localname
        if child_local in all_level_tags:
            child_md = _level_to_md(child, depth + 1)
            if child_md.strip():
                lines.append(child_md)

    # Continuation (text after sub-elements)
    for cont in _findall(el, "continuation"):
        txt = _extract_text(cont)
        if txt:
            lines.append(txt)
            lines.append("")

    return "\n".join(lines)


def _notes_to_md(el: etree._Element) -> str:
    """Convert statutory notes sections to markdown."""
    lines = []
    for note in _findall_recursive(el, "note"):
        heading = _heading_text(note)
        if heading:
            lines.append(f"#### {heading}")
            lines.append("")
        for text_el in _findall_recursive(note, "text"):
            txt = _extract_text(text_el)
            if txt:
                lines.append(txt)
                lines.append("")
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# Main parse function
# ---------------------------------------------------------------------------

def _detect_ns(root):
    """Detect the USLM namespace from the root element."""
    ns = root.nsmap.get(None, "")
    if ns:
        return ns
    # Fallback
    for candidate in [USLM_NS_V1, USLM_NS]:
        if f"{{{candidate}}}" in root.tag:
            return candidate
    return USLM_NS


def parse_uslm_xml(xml_bytes: bytes) -> LawDocument:
    """Parse a USLM XML file (single USC title) into a LawDocument.

    Handles both USLM 1.0 (<uscDoc>) and 2.0+ (<lawDoc>) formats.
    """
    root = etree.fromstring(xml_bytes)
    ns = _detect_ns(root)

    # --- Metadata ---
    title_text = ""
    identifier = ""
    title_num = ""

    # Try <meta> block
    meta = root.find(f"{{{ns}}}meta")
    if meta is None:
        meta = root.find("meta")

    if meta is not None:
        dc_title = meta.find(f"{{{DC_NS}}}title")
        if dc_title is not None and dc_title.text:
            title_text = dc_title.text.strip()

        # docNumber is reliable in v1.0 files
        doc_num = meta.find(f"{{{ns}}}docNumber")
        if doc_num is None:
            doc_num = meta.find("docNumber")
        if doc_num is not None and doc_num.text:
            title_num = doc_num.text.strip()

    # Try the root identifier attribute (e.g. identifier="/us/usc/t1")
    root_id = root.get("identifier", "")
    if root_id and not title_num:
        m = re.search(r"/t(\d+)$", root_id)
        if m:
            title_num = m.group(1)

    # Try <main> > <title> > <num> and <heading> for the full title name
    main = root.find(f"{{{ns}}}main")
    if main is None:
        main = root.find("main")
    if main is not None:
        title_el = main.find(f"{{{ns}}}title")
        if title_el is None:
            title_el = main.find("title")
        if title_el is not None:
            heading_el = title_el.find(f"{{{ns}}}heading")
            if heading_el is None:
                heading_el = title_el.find("heading")
            if heading_el is not None:
                h = _extract_text(heading_el)
                if h:
                    title_text = f"Title {title_num} — {h}" if title_num else h

    # Fallback: extract number from dc:title
    if not title_num and title_text:
        m = re.search(r"Title\s+(\d+)", title_text, re.IGNORECASE)
        if m:
            title_num = m.group(1)

    # Build identifier
    if title_num:
        identifier = f"usc-title-{title_num}"
    else:
        identifier = "unknown"

    if not title_text:
        title_text = f"United States Code — Title {title_num}" if title_num else identifier

    # Source URL
    source_url = f"https://uscode.house.gov/view.xhtml?path=/prelim@title{title_num}&edition=prelim" if title_num else ""

    metadata = LawMetadata(
        title=title_text,
        identifier=identifier,
        jurisdiction=Jurisdiction.US_FEDERAL,
        law_type=LawType.ACT,  # USC titles are codified statutes
        status=LawStatus.IN_FORCE,
        source_url=source_url,
    )

    # --- Body ---
    main = root.find(f"{{{ns}}}main")
    if main is None:
        main = root.find("main")
    body_md = ""
    if main is not None:
        body_md = _level_to_md(main, depth=0)

    # Notes / appendix
    notes = root.find(f"{{{USLM_NS}}}notes") or root.find("notes")
    if notes is not None:
        notes_md = _notes_to_md(notes)
        if notes_md.strip():
            body_md += f"\n\n---\n\n## Statutory Notes\n\n{notes_md}"

    return LawDocument(
        metadata=metadata,
        body_markdown=body_md,
        raw_xml=xml_bytes.decode("utf-8", errors="replace"),
    )


# ---------------------------------------------------------------------------
# Fetcher class
# ---------------------------------------------------------------------------

class USFederalFetcher:
    """Fetch and parse US federal legislation (US Code) from USLM XML."""

    def __init__(self, throttle: float = 1.0):
        """Initialize with throttle delay (seconds between requests).

        Default is 1.0s — be respectful to government servers.
        """
        self.client = ThrottledClient(throttle=throttle)
        self._release: Optional[str] = None

    def discover_release_point(self) -> str:
        """Discover the latest release point from the download page.

        Returns a string like '119-73' (Public Law number).
        """
        if self._release:
            return self._release

        logger.info("Discovering latest USC release point...")
        html = self.client.get_text(DOWNLOAD_PAGE)

        # Look for release point pattern in download links
        # e.g. xml_usc01@119-73.zip → release = "119-73"
        matches = re.findall(r"xml_usc\d+@([\d]+-[\d]+)\.zip", html)
        if matches:
            # Most recent release is the most common one
            from collections import Counter
            self._release = Counter(matches).most_common(1)[0][0]
            logger.info(f"Latest release point: PL {self._release}")
            return self._release

        raise RuntimeError(
            "Could not determine USC release point from download page. "
            "Check https://uscode.house.gov/download/download.shtml manually."
        )

    def _title_zip_url(self, title_num: int, release: str) -> str:
        """Build the download URL for a single title's XML zip."""
        return TITLE_ZIP_TEMPLATE.format(
            release=release,
            title_num=f"{title_num:02d}",
        )

    def fetch_title(self, title_num: int) -> Optional[LawDocument]:
        """Fetch and parse a single USC title by number (1–54)."""
        release = self.discover_release_point()
        url = self._title_zip_url(title_num, release)

        try:
            logger.info(f"Downloading USC Title {title_num} from {url}")
            zip_bytes = self.client.get_bytes(url)

            with zipfile.ZipFile(io.BytesIO(zip_bytes)) as zf:
                # Find the main XML file inside the zip
                xml_names = [n for n in zf.namelist() if n.endswith(".xml")]
                if not xml_names:
                    logger.warning(f"No XML found in zip for Title {title_num}")
                    return None

                # Usually one main file per zip
                xml_bytes = zf.read(xml_names[0])
                doc = parse_uslm_xml(xml_bytes)
                logger.info(f"Parsed: {doc.metadata.title}")
                return doc

        except Exception as e:
            logger.error(f"Failed to fetch/parse USC Title {title_num}: {e}")
            return None

    def fetch_all(self, titles: Optional[list[int]] = None) -> Iterator[LawDocument]:
        """Fetch all (or selected) USC titles.

        Args:
            titles: List of title numbers to fetch. Defaults to all 54.

        Yields:
            LawDocument for each successfully parsed title.
        """
        target_titles = titles or USC_TITLES
        release = self.discover_release_point()
        logger.info(f"Fetching {len(target_titles)} USC titles (PL {release})")

        for title_num in target_titles:
            doc = self.fetch_title(title_num)
            if doc:
                yield doc

    def fetch_from_local_xml(self, xml_dir: Path) -> Iterator[LawDocument]:
        """Parse USC titles from a local directory of USLM XML files.

        Supports two layouts:
          1. Flat directory of .xml files (one per title)
          2. Extracted zip structure with nested XML

        This is faster than downloading from the web.

        Args:
            xml_dir: Path to directory containing USLM XML files.

        Yields:
            LawDocument for each successfully parsed file.
        """
        if not xml_dir.exists():
            raise FileNotFoundError(f"XML directory not found: {xml_dir}")

        # Collect all XML files
        xml_files = sorted(xml_dir.glob("**/*.xml"))
        logger.info(f"Found {len(xml_files)} XML files in {xml_dir}")

        for xml_file in xml_files:
            try:
                xml_bytes = xml_file.read_bytes()
                doc = parse_uslm_xml(xml_bytes)
                logger.info(f"Parsed: {doc.metadata.title}")
                yield doc
            except Exception as e:
                logger.error(f"Failed to parse {xml_file}: {e}")
