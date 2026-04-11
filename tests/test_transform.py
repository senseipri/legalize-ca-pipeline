"""Tests for the transform module."""

import tempfile
from datetime import date
from pathlib import Path

import pytest

from legalize_ca.models import Jurisdiction, LawDocument, LawMetadata, LawStatus, LawType
from legalize_ca.transform import render_frontmatter, render_markdown, write_law


@pytest.fixture
def sample_doc():
    """Create a sample LawDocument for testing."""
    meta = LawMetadata(
        title="Test Act",
        identifier="TST-2024-c-1",
        jurisdiction=Jurisdiction.FEDERAL,
        law_type=LawType.ACT,
        status=LawStatus.IN_FORCE,
        last_amended=date(2024, 6, 15),
        source_url="https://example.com/test-act",
    )
    return LawDocument(
        metadata=meta,
        body_markdown="##### 1 Purpose\n\nThis is a test act.\n\n##### 2 Application\n\nThis act applies everywhere.\n",
    )


class TestTransform:
    """Test Markdown rendering."""

    def test_frontmatter_contains_yaml(self, sample_doc):
        fm = render_frontmatter(sample_doc.metadata.to_frontmatter())
        assert fm.startswith("---")
        assert fm.endswith("---")
        assert "title: Test Act" in fm
        assert "country: ca" in fm

    def test_render_full_markdown(self, sample_doc):
        md = render_markdown(sample_doc)
        # Should have frontmatter + body
        assert md.startswith("---")
        assert "##### 1 Purpose" in md
        assert "This is a test act." in md

    def test_write_law_creates_file(self, sample_doc):
        with tempfile.TemporaryDirectory() as tmpdir:
            path = write_law(sample_doc, Path(tmpdir))
            assert path.exists()
            content = path.read_text()
            assert "---" in content
            assert "Test Act" in content

    def test_write_law_creates_jurisdiction_subdir(self, sample_doc):
        with tempfile.TemporaryDirectory() as tmpdir:
            path = write_law(sample_doc, Path(tmpdir))
            # Should be under federal/ subdirectory
            assert "federal" in str(path)

    def test_frontmatter_date_format(self, sample_doc):
        fm = render_frontmatter(sample_doc.metadata.to_frontmatter())
        assert "'2024-06-15'" in fm or "2024-06-15" in fm
