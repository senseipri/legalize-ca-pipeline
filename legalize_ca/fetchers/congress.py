"""Congress.gov fetcher: Track US bill introductions and committee actions.

Stage 1 of the US legislative pipeline tracker.
Detects when bills are introduced, referred to committee, or pass committee.

Data source: Congress.gov API v3
  https://api.congress.gov/v3/bill
Rate limit: 1000 req/hr with API key, 100/hr with DEMO_KEY.
"""

from __future__ import annotations

import logging
import os
from datetime import date, datetime
from pathlib import Path
from typing import Optional

from ..utils import ThrottledClient

logger = logging.getLogger(__name__)

CONGRESS_API_BASE = "https://api.congress.gov/v3"
DEFAULT_API_KEY = "DEMO_KEY"

BILL_TYPES = {
    "hr": "House Bill", "s": "Senate Bill",
    "hjres": "House Joint Resolution", "sjres": "Senate Joint Resolution",
    "hconres": "House Concurrent Resolution", "sconres": "Senate Concurrent Resolution",
    "hres": "House Simple Resolution", "sres": "Senate Simple Resolution",
}


class BillInfo:
    """Represents a tracked bill and its status."""

    def __init__(self, congress: int, bill_type: str, number: int, title: str,
                 introduced_date: Optional[date] = None, latest_action: str = "",
                 latest_action_date: Optional[date] = None, sponsor: str = "",
                 committees: list[str] | None = None, policy_area: str = "", url: str = ""):
        self.congress = congress
        self.bill_type = bill_type
        self.number = number
        self.title = title
        self.introduced_date = introduced_date
        self.latest_action = latest_action
        self.latest_action_date = latest_action_date
        self.sponsor = sponsor
        self.committees = committees or []
        self.policy_area = policy_area
        self.url = url

    @property
    def identifier(self) -> str:
        return f"{self.bill_type.upper()}-{self.number}"

    @property
    def full_identifier(self) -> str:
        return f"{self.congress}-{self.bill_type}-{self.number}"

    def to_markdown(self) -> str:
        lines = [f"# {self.identifier} — {self.title}", ""]
        lines += ["| Field | Value |", "|-------|-------|"]
        lines.append(f"| Congress | {self.congress}th |")
        lines.append(f"| Type | {BILL_TYPES.get(self.bill_type, self.bill_type)} |")
        if self.introduced_date:
            lines.append(f"| Introduced | {self.introduced_date.isoformat()} |")
        if self.sponsor:
            lines.append(f"| Sponsor | {self.sponsor} |")
        if self.policy_area:
            lines.append(f"| Policy Area | {self.policy_area} |")
        if self.committees:
            lines.append(f"| Committees | {', '.join(self.committees)} |")
        if self.latest_action:
            lines.append(f"| Latest Action | {self.latest_action} |")
        if self.latest_action_date:
            lines.append(f"| Action Date | {self.latest_action_date.isoformat()} |")
        if self.url:
            lines.append(f"| Source | [{self.url}]({self.url}) |")
        lines.append("")
        return "\n".join(lines)


class CongressFetcher:
    """Fetch and track US bills from Congress.gov API."""

    def __init__(self, api_key: Optional[str] = None, throttle: float = 0.5):
        self.api_key = api_key or os.environ.get("CONGRESS_API_KEY", DEFAULT_API_KEY)
        self.client = ThrottledClient(throttle=throttle)

    def _get(self, endpoint: str, params: dict | None = None) -> dict:
        url = f"{CONGRESS_API_BASE}/{endpoint}"
        params = params or {}
        params["api_key"] = self.api_key
        params["format"] = "json"
        return self.client.get_json(url, params=params)

    def fetch_recent_bills(self, congress: int = 119, bill_type: str = "hr",
                           limit: int = 50, from_date: Optional[date] = None) -> list[BillInfo]:
        params = {"limit": min(limit, 250)}
        if from_date:
            params["fromDateTime"] = f"{from_date.isoformat()}T00:00:00Z"
        data = self._get(f"bill/{congress}/{bill_type}", params)
        bills = []
        for bd in data.get("bills", []):
            bill = self._parse_bill(bd, congress, bill_type)
            if bill:
                bills.append(bill)
        logger.info(f"Fetched {len(bills)} {bill_type.upper()} bills from {congress}th Congress")
        return bills

    def fetch_all_types(self, congress: int = 119, limit_per_type: int = 50,
                        from_date: Optional[date] = None) -> list[BillInfo]:
        all_bills = []
        for bt in BILL_TYPES:
            try:
                all_bills.extend(self.fetch_recent_bills(congress, bt, limit_per_type, from_date))
            except Exception as e:
                logger.error(f"Failed to fetch {bt}: {e}")
        return all_bills

    def fetch_bill_actions(self, congress: int, bill_type: str, number: int) -> list[dict]:
        data = self._get(f"bill/{congress}/{bill_type}/{number}/actions")
        actions = []
        for a in data.get("actions", []):
            ad = None
            if a.get("actionDate"):
                try: ad = datetime.strptime(a["actionDate"], "%Y-%m-%d").date()
                except ValueError: pass
            actions.append({"date": ad, "type": a.get("type", ""),
                           "text": a.get("text", ""), "action_code": a.get("actionCode", "")})
        return actions

    def detect_committee_passage(self, congress: int, bill_type: str, number: int) -> Optional[dict]:
        for action in self.fetch_bill_actions(congress, bill_type, number):
            text = action.get("text", "").lower()
            code = action.get("action_code", "")
            if code in ("5000", "H11100", "H11200"):
                return action
            if "ordered to be reported" in text or ("reported" in text and action.get("type") == "Committee"):
                return action
        return None

    def _parse_bill(self, data: dict, congress: int, bill_type: str) -> Optional[BillInfo]:
        try:
            number = data.get("number")
            if not number: return None
            intro = None
            if data.get("introducedDate"):
                try: intro = datetime.strptime(data["introducedDate"], "%Y-%m-%d").date()
                except ValueError: pass
            la = data.get("latestAction", {})
            la_text = la.get("text", "") if la else ""
            la_date = None
            if la and la.get("actionDate"):
                try: la_date = datetime.strptime(la["actionDate"], "%Y-%m-%d").date()
                except ValueError: pass
            pa = data.get("policyArea", {})
            return BillInfo(congress=congress, bill_type=bill_type, number=int(number),
                          title=data.get("title", f"{bill_type.upper()} {number}"),
                          introduced_date=intro, latest_action=la_text, latest_action_date=la_date,
                          policy_area=pa.get("name", "") if pa else "", url=data.get("url", ""))
        except Exception as e:
            logger.error(f"Failed to parse bill: {e}")
            return None

    def save_bills(self, bills: list[BillInfo], output_dir: Path) -> int:
        output_dir.mkdir(parents=True, exist_ok=True)
        count = 0
        for bill in bills:
            fp = output_dir / f"{bill.full_identifier}.md"
            fp.write_text(bill.to_markdown(), encoding="utf-8")
            count += 1
        logger.info(f"Saved {count} bill files to {output_dir}")
        return count
