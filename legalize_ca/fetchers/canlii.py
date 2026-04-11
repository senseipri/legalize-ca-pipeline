"""CanLII-based fetcher for provincial legislation (Ontario, Alberta, Quebec).

Data source:
  - CanLII API: https://api.canlii.org/v1/
  - API docs:   https://github.com/canlii/API_documentation
  - API key:    https://www.canlii.org/en/ → Contact → API access request

This fetcher is a practical bootstrap path, not an authoritative-source integration.
Use jurisdiction-operated sources where machine-readable official feeds exist.

Jurisdiction database codes:
  Ontario:  statutes = "ons", regulations = "onr"
  Alberta:  statutes = "abs", regulations = "abr"
  Quebec:   statutes = "qcs", regulations = "qcr"

API endpoints used:
  List laws:     GET /legislationBrowse/en/{db}/?api_key={key}
  Law metadata:  GET /legislationBrowse/en/{db}/{id}/?api_key={key}
  Law HTML:      scraped from https://www.canlii.org/en/{prov}/laws/stat/{id}/latest/
"""

from __future__ import annotations

import logging
import re
from datetime import date, datetime
from typing import Iterator, Optional

import requests
from lxml import etree

from ..models import Jurisdiction, LawDocument, LawMetadata, LawStatus, LawType
from ..utils import ThrottledClient

logger = logging.getLogger(__name__)

CANLII_API_BASE = "https://api.canlii.org/v1"
CANLII_WEB_BASE = "https://www.canlii.org"

# Map province code → Jurisdiction enum
PROVINCE_JURISDICTION = {
    "on": Jurisdiction.ON,
    "ab": Jurisdiction.AB,
    "qc": Jurisdiction.QC,
}

# Map province code → human name for logging
PROVINCE_NAME = {
    "on": "Ontario",
    "ab": "Alberta",
    "qc": "Quebec",
}


def _parse_date_canlii(date_str: str) -> Optional[date]:
    """Parse CanLII date formats (YYYY-MM-DD or similar)."""
    if not date_str:
        return None
    for fmt in ("%Y-%m-%d", "%B %d, %Y", "%Y/%m/%d"):
        try:
            return datetime.strptime(date_str.strip()[:10], fmt[:len(date_str.strip())]).date()
        except ValueError:
            continue
    # Try just year-month-day prefix
    try:
        return datetime.strptime(date_str.strip()[:10], "%Y-%m-%d").date()
    except ValueError:
        return None


def _classify_law_type(title: str, db_id: str) -> LawType:
    """Classify as Act or Regulation based on title and database."""
    if db_id.endswith("r"):  # regulation database
        return LawType.REGULATION
    title_lower = title.lower()
    if any(word in title_lower for word in ["regulation", "règlement", "order", "règle"]):
        return LawType.REGULATION
    return LawType.ACT


def _html_to_markdown(html_bytes: bytes) -> str:
    """Convert CanLII HTML legislation page to Markdown."""
    try:
        # Try to use html2text if available
        import html2text
        h = html2text.HTML2Text()
        h.ignore_links = True
        h.ignore_images = True
        h.body_width = 0
        text = html_bytes.decode("utf-8", errors="replace")
        md = h.handle(text)
        # Clean up excessive blank lines
        md = re.sub(r"\n{3,}", "\n\n", md)
        return md.strip()
    except ImportError:
        pass

    # Fallback: simple lxml-based extraction
    try:
        root = etree.HTML(html_bytes)
        if root is None:
            return ""
        # Try to find the main content area
        content = (
            root.find(".//div[@id='legislationContent']")
            or root.find(".//div[@class='act-content']")
            or root.find(".//article")
            or root.find(".//main")
            or root.find(".//body")
        )
        if content is None:
            return ""
        lines = []
        _extract_text_recursive(content, lines)
        return "\n".join(lines).strip()
    except Exception as e:
        logger.error(f"HTML parse error: {e}")
        return ""


def _extract_text_recursive(el: etree._Element, lines: list[str]) -> None:
    """Recursively extract text from HTML, converting headings to Markdown."""
    tag = (el.tag or "").lower() if isinstance(el.tag, str) else ""

    if tag in ("script", "style", "nav", "header", "footer"):
        return

    if tag in ("h1",):
        text = "".join(el.itertext()).strip()
        if text:
            lines.append(f"# {text}\n")
    elif tag in ("h2",):
        text = "".join(el.itertext()).strip()
        if text:
            lines.append(f"## {text}\n")
    elif tag in ("h3", "h4", "h5", "h6"):
        text = "".join(el.itertext()).strip()
        if text:
            lines.append(f"### {text}\n")
    elif tag == "p":
        text = "".join(el.itertext()).strip()
        if text:
            lines.append(f"{text}\n")
        return
    elif tag in ("li",):
        text = "".join(el.itertext()).strip()
        if text:
            lines.append(f"- {text}")
        return
    else:
        for child in el:
            _extract_text_recursive(child, lines)
        return

    for child in el:
        _extract_text_recursive(child, lines)


class CanLIIFetcher:
    """Fetch provincial legislation via CanLII API.

    Supports Ontario (on), Alberta (ab), Quebec (qc).
    """

    def __init__(self, api_key: str, province: str, throttle: float = 1.0):
        """
        Args:
            api_key: CanLII API key (get at https://www.canlii.org)
            province: Two-letter province code: "on", "ab", or "qc"
            throttle: Seconds between requests
        """
        if province not in PROVINCE_JURISDICTION:
            raise ValueError(f"Unknown province: {province}. Use one of: {list(PROVINCE_JURISDICTION.keys())}")

        self.api_key = api_key
        self.province = province
        self.jurisdiction = PROVINCE_JURISDICTION[province]
        self.client = ThrottledClient(throttle=throttle)

        # CanLII database IDs
        self.db_statutes = f"{province}s"
        self.db_regs = f"{province}r"

    def _api_url(self, path: str) -> str:
        return f"{CANLII_API_BASE}{path}?api_key={self.api_key}"

    def list_legislation(self, db_id: str) -> list[dict]:
        """List all laws in a CanLII legislation database."""
        url = self._api_url(f"/legislationBrowse/en/{db_id}/")
        try:
            resp = self.client.get(url)
            data = resp.json()
            # CanLII returns {"legislations": [...]}
            return data.get("legislations", data.get("legislation", []))
        except Exception as e:
            logger.error(f"Failed to list legislation in {db_id}: {e}")
            return []

    def get_law_metadata(self, db_id: str, law_id: str) -> Optional[dict]:
        """Get metadata for a specific law."""
        url = self._api_url(f"/legislationBrowse/en/{db_id}/{law_id}/")
        try:
            resp = self.client.get(url)
            return resp.json()
        except Exception as e:
            logger.error(f"Failed to get metadata for {law_id}: {e}")
            return None

    def get_law_content_html(self, province: str, law_id: str, db_id: str) -> bytes:
        """Fetch the HTML content of a law from CanLII website."""
        # Statutes and regulations have different URL patterns
        if db_id.endswith("r"):
            url = f"{CANLII_WEB_BASE}/en/{province}/laws/regu/{law_id}/latest/"
        else:
            url = f"{CANLII_WEB_BASE}/en/{province}/laws/stat/{law_id}/latest/"

        try:
            resp = self.client.get(url)
            return resp.content
        except Exception as e:
            logger.error(f"Failed to fetch HTML for {law_id}: {e}")
            return b""

    def _build_law_document(self, item: dict, db_id: str) -> Optional[LawDocument]:
        """Build a LawDocument from a CanLII listing item."""
        law_id = item.get("legislationId", "")
        title = item.get("title", law_id)

        if not law_id:
            return None

        # Get metadata (includes dates, citation, etc.)
        meta = self.get_law_metadata(db_id, law_id)

        last_amended = None
        enacted_date = None
        citation = law_id

        if meta:
            citation = meta.get("citation", law_id)
            # Try various date fields
            for date_field in ["lastAmendedDate", "dateAmended", "amended"]:
                d = meta.get(date_field)
                if d:
                    last_amended = _parse_date_canlii(str(d))
                    break
            for date_field in ["dateInForce", "dateEnacted", "enacted"]:
                d = meta.get(date_field)
                if d:
                    enacted_date = _parse_date_canlii(str(d))
                    break

        # Fetch HTML content
        html_bytes = self.get_law_content_html(self.province, law_id, db_id)
        body_md = _html_to_markdown(html_bytes) if html_bytes else ""

        law_type = _classify_law_type(title, db_id)

        # Build identifier (e.g. "ON-RSO-1990-C-A1" from citation)
        identifier = f"{self.province.upper()}-{citation}".replace(" ", "-").replace("/", "-")

        if db_id.endswith("r"):
            source_url = f"{CANLII_WEB_BASE}/en/{self.province}/laws/regu/{law_id}/latest/"
        else:
            source_url = f"{CANLII_WEB_BASE}/en/{self.province}/laws/stat/{law_id}/latest/"

        metadata = LawMetadata(
            title=title,
            identifier=identifier,
            jurisdiction=self.jurisdiction,
            law_type=law_type,
            status=LawStatus.IN_FORCE,
            last_amended=last_amended,
            enacted_date=enacted_date,
            source_url=source_url,
        )

        return LawDocument(
            metadata=metadata,
            body_markdown=body_md,
        )

    def fetch_all(self, include_regulations: bool = False) -> Iterator[LawDocument]:
        """Fetch all legislation for this province.

        Args:
            include_regulations: Also fetch regulations (default: statutes only)
        """
        prov_name = PROVINCE_NAME[self.province]
        databases = [self.db_statutes]
        if include_regulations:
            databases.append(self.db_regs)

        for db_id in databases:
            logger.info(f"Listing {prov_name} laws from database: {db_id}")
            items = self.list_legislation(db_id)
            logger.info(f"Found {len(items)} laws in {db_id}")

            for item in items:
                try:
                    doc = self._build_law_document(item, db_id)
                    if doc:
                        logger.info(f"Parsed: {doc.metadata.title}")
                        yield doc
                except Exception as e:
                    law_id = item.get("legislationId", "?")
                    logger.error(f"Failed to process {law_id}: {e}")
