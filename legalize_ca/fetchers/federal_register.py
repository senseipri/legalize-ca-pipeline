"""Federal Register fetcher: Track proposed rules and regulatory actions.

Stage 2 of the US legislative pipeline tracker.
Detects when agencies publish proposed rules, final rules, and notices.

Data source: Federal Register API (no auth required)
  https://www.federalregister.gov/api/v1/documents.json
"""

from __future__ import annotations

import logging
from datetime import date, datetime
from pathlib import Path
from typing import Optional

from ..utils import ThrottledClient

logger = logging.getLogger(__name__)

FR_API_BASE = "https://www.federalregister.gov/api/v1"

DOC_TYPES = {
    "PRORULE": "Proposed Rule", "RULE": "Final Rule",
    "NOTICE": "Notice", "PRESDOC": "Presidential Document",
}

FIELDS = [
    "document_number", "type", "title", "abstract", "agency_names",
    "publication_date", "effective_on", "comments_close_on",
    "docket_ids", "cfr_references", "html_url", "pdf_url",
    "significant", "action",
]


class RegDocument:
    """Represents a Federal Register document."""

    def __init__(self, document_number: str, doc_type: str, title: str,
                 abstract: str = "", agency_names: list[str] | None = None,
                 publication_date: Optional[date] = None,
                 effective_date: Optional[date] = None,
                 comment_end_date: Optional[date] = None,
                 docket_ids: list[str] | None = None,
                 cfr_references: list[str] | None = None,
                 html_url: str = "", pdf_url: str = "",
                 significant: bool = False, action: str = ""):
        self.document_number = document_number
        self.doc_type = doc_type
        self.title = title
        self.abstract = abstract
        self.agency_names = agency_names or []
        self.publication_date = publication_date
        self.effective_date = effective_date
        self.comment_end_date = comment_end_date
        self.docket_ids = docket_ids or []
        self.cfr_references = cfr_references or []
        self.html_url = html_url
        self.pdf_url = pdf_url
        self.significant = significant
        self.action = action

    @property
    def identifier(self) -> str:
        return self.document_number

    @property
    def type_label(self) -> str:
        return DOC_TYPES.get(self.doc_type, self.doc_type)

    def to_markdown(self) -> str:
        lines = [f"# {self.title}", ""]
        lines += ["| Field | Value |", "|-------|-------|"]
        lines.append(f"| Document Number | {self.document_number} |")
        lines.append(f"| Type | {self.type_label} |")
        if self.agency_names:
            lines.append(f"| Agency | {', '.join(self.agency_names)} |")
        if self.publication_date:
            lines.append(f"| Published | {self.publication_date.isoformat()} |")
        if self.effective_date:
            lines.append(f"| Effective | {self.effective_date.isoformat()} |")
        if self.comment_end_date:
            lines.append(f"| Comments Due | {self.comment_end_date.isoformat()} |")
        if self.significant:
            lines.append("| Significant | Yes |")
        if self.html_url:
            lines.append(f"| Source | [{self.html_url}]({self.html_url}) |")
        lines.append("")
        if self.abstract:
            lines += ["## Abstract", "", self.abstract, ""]
        return "\n".join(lines)


class FederalRegisterFetcher:
    """Fetch and track regulatory actions from the Federal Register."""

    def __init__(self, throttle: float = 0.3):
        self.client = ThrottledClient(throttle=throttle)

    def _search(self, params: dict) -> dict:
        url = f"{FR_API_BASE}/documents.json"
        return self.client.get_json(url, params=params)

    def _build_params(self, doc_type: str, from_date: Optional[date] = None,
                      agency_slugs: list[str] | None = None, per_page: int = 50,
                      extra: dict | None = None) -> dict:
        params = {"conditions[type][]": doc_type, "per_page": min(per_page, 1000),
                  "order": "newest", "fields[]": FIELDS}
        if from_date:
            params["conditions[publication_date][gte]"] = from_date.isoformat()
        if agency_slugs:
            params["conditions[agencies][]"] = agency_slugs
        if extra:
            params.update(extra)
        return params

    def fetch_proposed_rules(self, from_date: Optional[date] = None,
                             agency_slugs: list[str] | None = None, per_page: int = 50) -> list[RegDocument]:
        return self._fetch_documents(self._build_params("PRORULE", from_date, agency_slugs, per_page))

    def fetch_final_rules(self, from_date: Optional[date] = None,
                          agency_slugs: list[str] | None = None, per_page: int = 50) -> list[RegDocument]:
        return self._fetch_documents(self._build_params("RULE", from_date, agency_slugs, per_page))

    def fetch_significant_documents(self, from_date: Optional[date] = None, per_page: int = 50) -> list[RegDocument]:
        return self._fetch_documents(self._build_params("RULE", from_date, per_page=per_page,
                                     extra={"conditions[significant]": "1"}))

    def fetch_executive_orders(self, from_date: Optional[date] = None, per_page: int = 50) -> list[RegDocument]:
        return self._fetch_documents(self._build_params("PRESDOC", from_date, per_page=per_page,
                                     extra={"conditions[presidential_document_type][]": "executive_order"}))

    def fetch_all_regulatory_activity(self, from_date: Optional[date] = None,
                                      per_page: int = 100) -> list[RegDocument]:
        all_docs = []
        for fn in [self.fetch_proposed_rules, self.fetch_final_rules, self.fetch_executive_orders]:
            try: all_docs.extend(fn(from_date=from_date, per_page=per_page))
            except Exception as e: logger.error(f"Failed {fn.__name__}: {e}")
        seen, unique = set(), []
        for d in all_docs:
            if d.document_number not in seen:
                seen.add(d.document_number)
                unique.append(d)
        logger.info(f"Fetched {len(unique)} regulatory documents")
        return unique

    def _fetch_documents(self, params: dict) -> list[RegDocument]:
        data = self._search(params)
        docs = [self._parse(r) for r in data.get("results", [])]
        return [d for d in docs if d]

    def _parse_date(self, s: str) -> Optional[date]:
        if not s: return None
        try: return datetime.strptime(s, "%Y-%m-%d").date()
        except ValueError: return None

    def _parse(self, data: dict) -> Optional[RegDocument]:
        try:
            cfr_refs = []
            for ref in data.get("cfr_references", []) or []:
                t, p = ref.get("title", ""), ref.get("parts", [])
                if t and p: cfr_refs.append(f"{t} CFR {', '.join(str(x) for x in p)}")
            return RegDocument(
                document_number=data.get("document_number", ""),
                doc_type=data.get("type", ""), title=data.get("title", ""),
                abstract=data.get("abstract", "") or "",
                agency_names=data.get("agency_names", []),
                publication_date=self._parse_date(data.get("publication_date", "")),
                effective_date=self._parse_date(data.get("effective_on", "")),
                comment_end_date=self._parse_date(data.get("comments_close_on", "")),
                docket_ids=data.get("docket_ids", []) or [], cfr_references=cfr_refs,
                html_url=data.get("html_url", ""), pdf_url=data.get("pdf_url", ""),
                significant=bool(data.get("significant")),
                action=data.get("action", "") or "")
        except Exception as e:
            logger.error(f"Failed to parse document: {e}")
            return None

    def save_documents(self, docs: list[RegDocument], output_dir: Path) -> int:
        output_dir.mkdir(parents=True, exist_ok=True)
        count = 0
        for doc in docs:
            fn = f"{doc.doc_type.lower()}-{doc.document_number.replace('/', '-')}.md"
            (output_dir / fn).write_text(doc.to_markdown(), encoding="utf-8")
            count += 1
        logger.info(f"Saved {count} documents to {output_dir}")
        return count
