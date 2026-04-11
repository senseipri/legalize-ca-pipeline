"""Fetchers for Canadian legislation sources."""

from .federal import FederalFetcher
from .bc import BCFetcher

__all__ = ["FederalFetcher", "BCFetcher"]
