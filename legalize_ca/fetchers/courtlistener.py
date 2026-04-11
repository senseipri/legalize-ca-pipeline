"""US case law fetcher: Fetch court opinions from CourtListener (Free Law Project).

Data sources:
 - Bulk data: https://www.courtlistener.com/help/api/bulk-data/
 - REST API: https://www.courtlistener.com/api/rest/v4/
 - Free Law Project: https://free.law/

CourtListener provides bulk CSV files via S3 containing opinions from 2,000+ courts
and 9M+ decisions. All US court opinions are public domain.

Usage:
  # From bulk data (CSV files downloaded from CourtListener):
  fetcher = CourtListenerFetcher()
  for doc in fetcher.fetch_from_bulk(Path("courtlistener-bulk/")):
      print(doc.metadata.case_name)

  # From REST API (slower, but always up-to-date):
  fetcher = CourtListenerFetcher(api_token="optional-token")
  for doc in fetcher.fetch_court("scotus", limit=100):
      print(doc.metadata.case_name)
"""

from __future__ import annotations

import csv
import io
import json
import logging
import re
from datetime import date, datetime
from pathlib import Path
from typing import Iterator, Optional

from ..utils import ThrottledClient

logger = logging.getLogger(__name__)

# CourtListener API
CL_BASE = "https://www.courtlistener.com"
CL_API = f"{CL_BASE}/api/rest/v4"

# Court hierarchy mapping for directory structure
COURT_LEVELS = {
    # US Supreme Court
    "scotus": ("supreme-court", "Supreme Court of the United States"),
    # Federal Circuit Courts
    "ca1": ("1st-circuit", "First Circuit"),
    "ca2": ("2nd-circuit", "Second Circuit"),
    "ca3": ("3rd-circuit", "Third Circuit"),
    "ca4": ("4th-circuit", "Fourth Circuit"),
    "ca5": ("5th-circuit", "Fifth Circuit"),
    "ca6": ("6th-circuit", "Sixth Circuit"),
    "ca7": ("7th-circuit", "Seventh Circuit"),
    "ca8": ("8th-circuit", "Eighth Circuit"),
    "ca9": ("9th-circuit", "Ninth Circuit"),
    "ca10": ("10th-circuit", "Tenth Circuit"),
    "ca11": ("11th-circuit", "Eleventh Circuit"),
    "cadc": ("dc-circuit", "D.C. Circuit"),
    "cafc": ("federal-circuit", "Federal Circuit"),
}


class CaseDocument:
    """A court decision/opinion as a structured document."""

    def __init__(
        self,
        case_name: str,
        citation: str,
        court_id: str,
        court_name: str,
        decision_date: Optional[date],
        docket_number: str,
        body_markdown: str,
        source_url: str,
        case_type: str = "",
        judges: str = "",
        raw_text: str = "",
    ):
        self.case_name = case_name
        self.citation = citation
        self.court_id = court_id
        self.court_name = court_name
        self.decision_date = decision_date
        self.docket_number = docket_number
        self.body_markdown = body_markdown
        self.source_url = source_url
        self.case_type = case_type
        self.judges = judges
        self.raw_text = raw_text

    @property
    def slug(self) -> str:
        """Generate a filesystem-safe slug from the citation or case name."""
        text = self.citation or self.case_name
        slug = re.sub(r"[^\w\s-]", "", text.lower())
        slug = re.sub(r"[\s_]+", "-", slug).strip("-")
        return slug[:120]  # Cap length

    @property
    def output_dir(self) -> str:
        """Directory path based on court hierarchy."""
        court_dir, _ = COURT_LEVELS.get(
            self.court_id,
            (self.court_id, self.court_name),
        )
        return court_dir

    @property
    def output_path(self) -> str:
        """Full output path: {court_dir}/{slug}.md"""
        return f"{self.output_dir}/{self.slug}.md"

    def to_frontmatter(self) -> dict:
        """Generate YAML frontmatter dict."""
        fm = {
            "case_name": self.case_name,
            "citation": self.citation,
            "court": self.court_name,
            "court_id": self.court_id,
            "decision_date": str(self.decision_date) if self.decision_date else "",
            "docket_number": self.docket_number,
            "country": "us",
            "source": self.source_url,
        }
        if self.case_type:
            fm["case_type"] = self.case_type
        if self.judges:
            fm["judges"] = self.judges
        return fm

    def to_markdown(self) -> str:
        """Generate full Markdown file content."""
        fm = self.to_frontmatter()
        lines = ["---"]
        for k, v in fm.items():
            if isinstance(v, str) and (":" in v or '"' in v or "\n" in v):
                lines.append(f'{k}: "{v}"')
            else:
                lines.append(f"{k}: {v}")
        lines.append("---")
        lines.append("")
        lines.append(f"# {self.case_name}")
        lines.append("")
        if self.body_markdown.strip():
            lines.append(self.body_markdown)
        return "\n".join(lines)


def _html_to_markdown(html: str) -> str:
    """Simple HTML → Markdown conversion for opinion text.

    CourtListener stores opinions as HTML. This does a basic conversion
    suitable for legal text (paragraphs, headings, lists).
    """
    if not html:
        return ""

    text = html

    # Remove script/style tags
    text = re.sub(r"<(script|style)[^>]*>.*?</\1>", "", text, flags=re.DOTALL)

    # Convert common HTML to Markdown
    text = re.sub(r"<h1[^>]*>(.*?)</h1>", r"# \1\n", text, flags=re.DOTALL)
    text = re.sub(r"<h2[^>]*>(.*?)</h2>", r"## \1\n", text, flags=re.DOTALL)
    text = re.sub(r"<h3[^>]*>(.*?)</h3>", r"### \1\n", text, flags=re.DOTALL)
    text = re.sub(r"<h4[^>]*>(.*?)</h4>", r"#### \1\n", text, flags=re.DOTALL)

    # Paragraphs
    text = re.sub(r"<p[^>]*>(.*?)</p>", r"\1\n\n", text, flags=re.DOTALL)

    # Bold / italic
    text = re.sub(r"<(b|strong)[^>]*>(.*?)</\1>", r"**\2**", text, flags=re.DOTALL)
    text = re.sub(r"<(i|em)[^>]*>(.*?)</\1>", r"*\2*", text, flags=re.DOTALL)

    # Line breaks
    text = re.sub(r"<br\s*/?>", "\n", text)

    # Lists
    text = re.sub(r"<li[^>]*>(.*?)</li>", r"- \1\n", text, flags=re.DOTALL)
    text = re.sub(r"</?[uo]l[^>]*>", "\n", text)

    # Remove remaining HTML tags
    text = re.sub(r"<[^>]+>", "", text)

    # Decode HTML entities
    text = text.replace("&amp;", "&")
    text = text.replace("&lt;", "<")
    text = text.replace("&gt;", ">")
    text = text.replace("&quot;", '"')
    text = text.replace("&#39;", "'")
    text = text.replace("&nbsp;", " ")

    # Clean up whitespace
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def _parse_date(date_str: str) -> Optional[date]:
    """Parse a date string in various formats."""
    if not date_str:
        return None
    for fmt in ("%Y-%m-%d", "%Y-%m-%dT%H:%M:%S", "%m/%d/%Y"):
        try:
            return datetime.strptime(date_str.strip(), fmt).date()
        except ValueError:
            continue
    return None


class CourtListenerFetcher:
    """Fetch US court opinions from CourtListener."""

    def __init__(self, api_token: Optional[str] = None, throttle: float = 1.0):
        """Initialize fetcher.

        Args:
            api_token: Optional CourtListener API token for higher rate limits.
            throttle: Seconds between API requests.
        """
        self.client = ThrottledClient(throttle=throttle)
        self.api_token = api_token

    def _api_headers(self) -> dict:
        """Build API request headers."""
        headers = {"Accept": "application/json"}
        if self.api_token:
            headers["Authorization"] = f"Token {self.api_token}"
        return headers

    def fetch_court(
        self,
        court_id: str,
        limit: int = 0,
    ) -> Iterator[CaseDocument]:
        """Fetch opinions from a specific court via the REST API.

        Args:
            court_id: CourtListener court slug (e.g. "scotus", "ca9").
            limit: Max number of opinions to fetch (0 = no limit).

        Yields:
            CaseDocument for each opinion.
        """
        court_dir, court_name = COURT_LEVELS.get(
            court_id, (court_id, court_id)
        )

        url = f"{CL_API}/opinions/?court={court_id}&order_by=-date_created"
        count = 0

        while url:
            logger.info(f"Fetching opinions from {court_id}: {url}")
            headers = self._api_headers()
            resp_text = self.client.get_text(url)
            data = json.loads(resp_text)

            for result in data.get("results", []):
                try:
                    doc = self._api_result_to_case(result, court_id, court_name)
                    if doc:
                        yield doc
                        count += 1
                        if limit and count >= limit:
                            return
                except Exception as e:
                    logger.error(f"Failed to parse opinion: {e}")

            url = data.get("next")

    def _api_result_to_case(
        self,
        result: dict,
        court_id: str,
        court_name: str,
    ) -> Optional[CaseDocument]:
        """Convert an API result dict to a CaseDocument."""
        # Get the cluster (case) info
        cluster_url = result.get("cluster", "")

        # Opinion text — prefer html, fall back to plain_text
        html = result.get("html_with_citations", "") or result.get("html", "")
        plain = result.get("plain_text", "")
        body = _html_to_markdown(html) if html else plain

        case_name = result.get("case_name", "") or result.get("case_name_short", "")
        if not case_name:
            return None

        decision_date = _parse_date(result.get("date_filed", ""))

        # Build citation
        citation = ""
        citations = result.get("citations", [])
        if citations:
            citation = citations[0].get("cite", "") if isinstance(citations[0], dict) else str(citations[0])

        # Source URL
        source = f"{CL_BASE}{result.get('absolute_url', '')}" if result.get("absolute_url") else ""

        return CaseDocument(
            case_name=case_name,
            citation=citation,
            court_id=court_id,
            court_name=court_name,
            decision_date=decision_date,
            docket_number=result.get("docket_number", ""),
            body_markdown=body,
            source_url=source,
            judges=result.get("judges", ""),
        )

    def fetch_from_bulk(self, bulk_dir: Path) -> Iterator[CaseDocument]:
        """Parse opinions from CourtListener bulk CSV data.

        Download bulk data from: https://www.courtlistener.com/help/api/bulk-data/

        Expected files in bulk_dir:
          - opinions.csv (or opinions-*.csv)
          - clusters.csv (case metadata)
          - courts.csv (court info)

        Args:
            bulk_dir: Path to directory with extracted bulk CSV files.

        Yields:
            CaseDocument for each opinion.
        """
        if not bulk_dir.exists():
            raise FileNotFoundError(f"Bulk data directory not found: {bulk_dir}")

        # Load court mapping
        courts = {}
        courts_file = bulk_dir / "courts.csv"
        if courts_file.exists():
            with open(courts_file, "r", encoding="utf-8") as f:
                reader = csv.DictReader(f)
                for row in reader:
                    courts[row.get("id", "")] = row.get("full_name", row.get("short_name", ""))

        # Load cluster (case) metadata
        clusters = {}
        for cluster_file in sorted(bulk_dir.glob("clusters*.csv")):
            logger.info(f"Loading clusters from {cluster_file}")
            with open(cluster_file, "r", encoding="utf-8") as f:
                reader = csv.DictReader(f)
                for row in reader:
                    clusters[row.get("id", "")] = row

        # Process opinions
        opinion_files = sorted(bulk_dir.glob("opinions*.csv"))
        if not opinion_files:
            # Try JSON format
            opinion_files = sorted(bulk_dir.glob("opinions*.json"))

        for opinion_file in opinion_files:
            logger.info(f"Processing {opinion_file}")

            if opinion_file.suffix == ".csv":
                yield from self._parse_csv_opinions(opinion_file, clusters, courts)
            elif opinion_file.suffix == ".json":
                yield from self._parse_json_opinions(opinion_file, courts)

    def _parse_csv_opinions(
        self,
        csv_file: Path,
        clusters: dict,
        courts: dict,
    ) -> Iterator[CaseDocument]:
        """Parse opinions from a CSV file."""
        with open(csv_file, "r", encoding="utf-8") as f:
            reader = csv.DictReader(f)
            for row in reader:
                try:
                    cluster_id = row.get("cluster_id", "")
                    cluster = clusters.get(cluster_id, {})

                    case_name = cluster.get("case_name", "") or cluster.get("case_name_short", "")
                    if not case_name:
                        continue

                    court_id = cluster.get("court_id", "")
                    court_name = courts.get(court_id, court_id)
                    decision_date = _parse_date(cluster.get("date_filed", ""))

                    # Opinion text
                    html = row.get("html_with_citations", "") or row.get("html", "")
                    plain = row.get("plain_text", "")
                    body = _html_to_markdown(html) if html else plain

                    # Citation
                    citation = cluster.get("citation", "")

                    source_url = f"{CL_BASE}/opinion/{row.get('id', '')}/unknown/"

                    yield CaseDocument(
                        case_name=case_name,
                        citation=citation,
                        court_id=court_id,
                        court_name=court_name,
                        decision_date=decision_date,
                        docket_number=cluster.get("docket_number", ""),
                        body_markdown=body,
                        source_url=source_url,
                        judges=cluster.get("judges", ""),
                    )
                except Exception as e:
                    logger.error(f"Failed to parse opinion row: {e}")

    def _parse_json_opinions(
        self,
        json_file: Path,
        courts: dict,
    ) -> Iterator[CaseDocument]:
        """Parse opinions from a JSON lines file."""
        with open(json_file, "r", encoding="utf-8") as f:
            for line in f:
                try:
                    data = json.loads(line)
                    case_name = data.get("case_name", "")
                    if not case_name:
                        continue

                    court_id = data.get("court_id", "")
                    court_name = courts.get(court_id, court_id)
                    decision_date = _parse_date(data.get("date_filed", ""))

                    html = data.get("html_with_citations", "") or data.get("html", "")
                    plain = data.get("plain_text", "")
                    body = _html_to_markdown(html) if html else plain

                    yield CaseDocument(
                        case_name=case_name,
                        citation=data.get("citation", ""),
                        court_id=court_id,
                        court_name=court_name,
                        decision_date=decision_date,
                        docket_number=data.get("docket_number", ""),
                        body_markdown=body,
                        source_url=data.get("absolute_url", ""),
                        judges=data.get("judges", ""),
                    )
                except Exception as e:
                    logger.error(f"Failed to parse opinion: {e}")
