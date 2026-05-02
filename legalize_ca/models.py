"""Data models shared across the pipeline."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from enum import Enum
from typing import Optional


class Jurisdiction(str, Enum):
    """Canadian jurisdictions."""
    FEDERAL = "federal"
    BC = "bc"
    AB = "ab"
    ON = "on"
    QC = "qc"
    US_FEDERAL = "us-federal"
    US_TX = "us-tx"


class LawType(str, Enum):
    """Types of legislation."""
    ACT = "act"
    REGULATION = "regulation"
    CONSTITUTION = "constitution"
    ORDER = "order"


class LawStatus(str, Enum):
    """Current status of a law."""
    IN_FORCE = "in_force"
    REPEALED = "repealed"
    NOT_IN_FORCE = "not_in_force"


@dataclass
class LawMetadata:
    """Metadata for a single law, maps to YAML frontmatter."""
    title: str
    identifier: str  # e.g. "RSC-1985-c-C-46" or "SBC-2002-c-57"
    jurisdiction: Jurisdiction
    law_type: LawType
    status: LawStatus = LawStatus.IN_FORCE

    # Dates
    last_amended: Optional[date] = None
    enacted_date: Optional[date] = None
    in_force_date: Optional[date] = None

    # Bilingual (federal)
    title_fr: Optional[str] = None
    identifier_fr: Optional[str] = None

    # Source info
    source_url: str = ""
    department: str = ""
    lang: Optional[str] = None  # "eng", "fra", etc.

    # Extra fields for flexibility
    extra: dict = field(default_factory=dict)

    def to_frontmatter(self) -> dict:
        """Convert to YAML frontmatter dict."""
        fm = {
            "title": self.title,
            "identifier": self.identifier,
            "jurisdiction": self.jurisdiction.value,
            "law_type": self.law_type.value,
            "status": self.status.value,
            "country": "us" if self.jurisdiction.value.startswith("us") else "ca",
        }
        if self.title_fr:
            fm["title_fr"] = self.title_fr
        if self.last_amended:
            fm["last_amended"] = self.last_amended.isoformat()
        if self.enacted_date:
            fm["enacted_date"] = self.enacted_date.isoformat()
        if self.in_force_date:
            fm["in_force_date"] = self.in_force_date.isoformat()
        if self.source_url:
            fm["source"] = self.source_url
        if self.department:
            fm["department"] = self.department
        if self.lang:
            fm["lang"] = self.lang
        fm.update(self.extra)
        return fm


@dataclass
class LawDocument:
    """A parsed law ready for Markdown rendering."""
    metadata: LawMetadata
    body_markdown: str  # The law content as Markdown
    raw_xml: Optional[str] = None  # Keep original XML for debugging

    @property
    def slug(self) -> str:
        """Filesystem-safe slug for the law (max 200 chars for macOS compatibility)."""
        from slugify import slugify
        s = slugify(self.metadata.identifier, lowercase=True)
        return s[:200]

    @property
    def output_path(self) -> str:
        """Relative path for the output Markdown file."""
        j = self.metadata.jurisdiction.value
        if self.metadata.lang:
            return f"{j}/{self.metadata.lang}/{self.slug}.md"
        return f"{j}/{self.slug}.md"
