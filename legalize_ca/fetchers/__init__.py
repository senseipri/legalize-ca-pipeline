"""Fetchers for Canadian legislation sources."""

from .federal import FederalFetcher
from .bc import BCFetcher
from .us_federal import USFederalFetcher

__all__ = ["FederalFetcher", "BCFetcher"]
