"""Tests for the federal XML parser."""

import pytest
from legalize_ca.fetchers.federal import parse_federal_xml
from legalize_ca.models import Jurisdiction, LawType, LawStatus


# Sample minimal Act XML (simplified from Justice Canada format)
SAMPLE_ACT_XML = b"""<?xml version="1.0" encoding="UTF-8"?>
<Act lims:lastAmendedDate="2024-06-20" xmlns:lims="http://justice.gc.ca/lims">
  <Identification>
    <ShortTitle>Canada Labour Code</ShortTitle>
    <InstrumentNumber>R.S.C., 1985, c. L-2</InstrumentNumber>
  </Identification>
  <Body>
    <Heading>
      <TitleText>PART I - Industrial Relations</TitleText>
    </Heading>
    <Section>
      <MarginalNote>Purpose</MarginalNote>
      <Label>1</Label>
      <Text>The purpose of this Part is to promote industrial peace.</Text>
      <Subsection>
        <Label>(1)</Label>
        <Text>This Part applies to employees in the federal jurisdiction.</Text>
      </Subsection>
      <Subsection>
        <Label>(2)</Label>
        <Text>The Minister may make regulations for this Part.</Text>
        <Paragraph>
          <Label>(a)</Label>
          <Text>prescribing forms;</Text>
        </Paragraph>
        <Paragraph>
          <Label>(b)</Label>
          <Text>prescribing fees.</Text>
        </Paragraph>
      </Subsection>
    </Section>
  </Body>
</Act>
"""

SAMPLE_REG_XML = b"""<?xml version="1.0" encoding="UTF-8"?>
<Regulation lims:lastAmendedDate="2023-01-15" xmlns:lims="http://justice.gc.ca/lims">
  <Identification>
    <ShortTitle>Canada Occupational Health and Safety Regulations</ShortTitle>
    <InstrumentNumber>SOR/86-304</InstrumentNumber>
  </Identification>
  <Body>
    <Section>
      <MarginalNote>Definitions</MarginalNote>
      <Label>1.1</Label>
      <Text>In these Regulations,</Text>
    </Section>
  </Body>
</Regulation>
"""


class TestFederalParser:
    """Test federal XML parsing."""

    def test_parse_act_metadata(self):
        doc = parse_federal_xml(SAMPLE_ACT_XML)
        assert doc.metadata.title == "Canada Labour Code"
        assert doc.metadata.jurisdiction == Jurisdiction.FEDERAL
        assert doc.metadata.law_type == LawType.ACT
        assert doc.metadata.identifier == "R.S.C., 1985, c. L-2"

    def test_parse_act_date(self):
        doc = parse_federal_xml(SAMPLE_ACT_XML)
        assert doc.metadata.last_amended is not None
        assert doc.metadata.last_amended.year == 2024
        assert doc.metadata.last_amended.month == 6

    def test_parse_act_body_contains_sections(self):
        doc = parse_federal_xml(SAMPLE_ACT_XML)
        assert "Purpose" in doc.body_markdown
        assert "industrial peace" in doc.body_markdown

    def test_parse_act_subsections(self):
        doc = parse_federal_xml(SAMPLE_ACT_XML)
        assert "**(1)**" in doc.body_markdown or "**1**" in doc.body_markdown or "(1)" in doc.body_markdown

    def test_parse_act_headings(self):
        doc = parse_federal_xml(SAMPLE_ACT_XML)
        assert "Industrial Relations" in doc.body_markdown

    def test_parse_regulation(self):
        doc = parse_federal_xml(SAMPLE_REG_XML)
        assert doc.metadata.law_type == LawType.REGULATION
        assert "Occupational Health" in doc.metadata.title
        assert doc.metadata.identifier == "SOR/86-304"

    def test_frontmatter_has_required_fields(self):
        doc = parse_federal_xml(SAMPLE_ACT_XML)
        fm = doc.metadata.to_frontmatter()
        assert "title" in fm
        assert "identifier" in fm
        assert "jurisdiction" in fm
        assert fm["country"] == "ca"
        assert fm["jurisdiction"] == "federal"

    def test_output_path(self):
        doc = parse_federal_xml(SAMPLE_ACT_XML)
        path = doc.output_path
        assert path.startswith("federal/")
        assert path.endswith(".md")

    def test_slug_is_filesystem_safe(self):
        doc = parse_federal_xml(SAMPLE_ACT_XML)
        slug = doc.slug
        # Should not contain spaces or special chars
        assert " " not in slug
        assert "/" not in slug
