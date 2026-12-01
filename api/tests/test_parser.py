"""Tests for markdown parser."""

import hashlib

import pytest
from pathlib import Path
from datetime import datetime

from src.ingestion.markdown_parser import MedicalArticleParser, normalize_section_name
from src.storage.models import Article, ArticleSection


@pytest.fixture
def parser():
    """Create a parser instance."""
    return MedicalArticleParser()


@pytest.fixture
def sample_markdown_file(tmp_path):
    """Create a temporary markdown file for testing."""
    content = """---
title: "Test Cancer Article"
url: https://example.com/test-cancer
date_scraped: 2025-11-07T00:00:00
breadcrumbs:
  - Health Info
  - Types Of Cancer
  - Test Cancer
images:
  - src: https://example.com/image.png
---

# Test Cancer

This is a test article about cancer.

## Diagnosis & Staging

### What are the signs and symptoms?

Some symptoms of test cancer include:

  * Symptom one
  * Symptom two
  * Symptom three

If you have any symptoms that you are worried about, please talk to your family doctor.

### How is it diagnosed?

Tests that may help diagnose test cancer include:

  * Physical examination
  * Blood tests
  * Imaging scans

## Treatment

Treatment options depend on the stage and type of cancer.

### Surgery

Surgery may be an option for early-stage cancers.

### Chemotherapy

Chemotherapy uses **drugs** to kill cancer cells. This is a *very important* treatment option.

For more information, see [this link](https://example.com).
"""
    file_path = tmp_path / "test_cancer.md"
    file_path.write_text(content)
    return file_path


def test_parser_initialization(parser):
    """Test parser initializes correctly."""
    assert parser is not None
    assert parser.header_pattern is not None


def test_parse_file_basic(parser, sample_markdown_file):
    """Test basic file parsing."""
    article = parser.parse_file(sample_markdown_file)

    assert isinstance(article, Article)
    assert article.title == "Test Cancer Article"
    assert article.url == "https://example.com/test-cancer"
    assert len(article.breadcrumbs) == 3
    assert article.breadcrumbs[0] == "Health Info"


def test_parse_file_metadata(parser, sample_markdown_file):
    """Test metadata extraction."""
    article = parser.parse_file(sample_markdown_file)

    assert article.title == "Test Cancer Article"
    assert article.url == "https://example.com/test-cancer"
    assert isinstance(article.date_scraped, datetime)
    assert len(article.images) == 1
    assert article.images[0]['src'] == "https://example.com/image.png"


def test_parse_file_sections(parser, sample_markdown_file):
    """Test section extraction."""
    article = parser.parse_file(sample_markdown_file)

    # Should have sections for "Diagnosis & Staging" and "Treatment"
    # (ignoring the # Test Cancer title)
    assert len(article.sections) >= 2

    # Find sections by name
    section_names = [s.name for s in article.sections]
    assert "Diagnosis & Staging" in section_names or "What are the signs and symptoms?" in section_names
    assert "Treatment" in section_names or "Surgery" in section_names


def test_parse_file_paragraphs(parser, sample_markdown_file):
    """Test paragraph extraction."""
    article = parser.parse_file(sample_markdown_file)

    # Get all paragraphs
    all_paragraphs = article.get_all_paragraphs()

    assert len(all_paragraphs) > 0

    # Check that some expected content is present
    all_text = ' '.join(all_paragraphs)
    assert "symptoms" in all_text.lower()
    assert "treatment" in all_text.lower()


def test_parse_file_list_items(parser, sample_markdown_file):
    """Test that list items are properly parsed."""
    article = parser.parse_file(sample_markdown_file)

    all_text = ' '.join(article.get_all_paragraphs())

    # List items should be extracted
    assert "Symptom one" in all_text or "symptom one" in all_text.lower()
    assert "Blood tests" in all_text or "blood tests" in all_text.lower()


def test_parse_file_markdown_cleaning(parser, sample_markdown_file):
    """Test that markdown formatting is cleaned."""
    article = parser.parse_file(sample_markdown_file)

    all_text = ' '.join(article.get_all_paragraphs())

    # Bold and italic markers should be removed
    assert "**" not in all_text
    assert "drugs" in all_text  # Bold text should remain as plain text


def test_article_derived_metadata(parser, sample_markdown_file):
    """Test that derived metadata is generated."""
    article = parser.parse_file(sample_markdown_file)

    # Article ID = source prefix + title slug + short hash of the file path,
    # so the same title from different sources or folders can't collide
    path_hash = hashlib.md5(str(sample_markdown_file).encode()).hexdigest()[:8]
    assert article.article_id == f"bc-cancer_test-cancer-article_{path_hash}"

    # Cancer type should be extracted from breadcrumbs
    assert article.cancer_type == "Test Cancer"

    # Source should be set
    assert article.source == "BC Cancer"


def test_article_stats(parser, sample_markdown_file):
    """Test article statistics generation."""
    article = parser.parse_file(sample_markdown_file)
    stats = parser.get_article_stats(article)

    assert 'title' in stats
    assert 'sections_count' in stats
    assert 'total_paragraphs' in stats
    assert 'word_count' in stats
    assert 'char_count' in stats

    assert stats['sections_count'] > 0
    assert stats['total_paragraphs'] > 0
    assert stats['word_count'] > 0


def test_parse_file_not_found(parser):
    """Test handling of non-existent file."""
    with pytest.raises(FileNotFoundError):
        parser.parse_file("nonexistent_file.md")


def test_parse_directory(parser, tmp_path):
    """Test parsing multiple files in a directory."""
    # Create multiple test files
    for i in range(3):
        content = f"""---
title: "Test Article {i}"
url: https://example.com/test-{i}
date_scraped: 2025-11-07T00:00:00
breadcrumbs: ["Health", "Cancer"]
---

# Test Article {i}

## Section 1

Paragraph {i}.
"""
        file_path = tmp_path / f"article_{i}.md"
        file_path.write_text(content)

    # Parse all files
    articles = parser.parse_directory(tmp_path)

    assert len(articles) == 3
    assert all(isinstance(a, Article) for a in articles)


def test_normalize_section_name():
    """Test section name normalization."""
    assert normalize_section_name("Diagnosis & Staging") == "Diagnosis and Staging"
    assert normalize_section_name("diagnosis") == "Diagnosis and Staging"
    assert normalize_section_name("TREATMENT") == "Treatment"
    assert normalize_section_name("Side Effects") == "Side Effects"
    assert normalize_section_name("Follow-up") == "Follow-up"


def test_empty_sections_handling(parser, tmp_path):
    """Test handling of empty sections."""
    content = """---
title: "Empty Test"
url: https://example.com/empty
date_scraped: 2025-11-07T00:00:00
breadcrumbs: ["Test"]
---

## Empty Section

## Another Section

Some content here.
"""
    file_path = tmp_path / "empty.md"
    file_path.write_text(content)

    article = parser.parse_file(file_path)

    # Should handle empty sections gracefully
    assert len(article.sections) >= 1


def test_nested_headers(parser, tmp_path):
    """Test handling of nested headers (##, ###, ####)."""
    content = """---
title: "Nested Headers"
url: https://example.com/nested
date_scraped: 2025-11-07T00:00:00
breadcrumbs: ["Test"]
---

## Level 2 Header

Some content.

### Level 3 Header

More content.

#### Level 4 Header

Even more content.
"""
    file_path = tmp_path / "nested.md"
    file_path.write_text(content)

    article = parser.parse_file(file_path)

    # Should create separate sections for each header level
    assert len(article.sections) >= 2

    # Check that levels are captured
    levels = [s.level for s in article.sections]
    assert 2 in levels
    assert 3 in levels or 4 in levels


def test_special_characters_handling(parser, tmp_path):
    """Test handling of special characters."""
    content = """---
title: "Special Characters & Symbols"
url: https://example.com/special
date_scraped: 2025-11-07T00:00:00
breadcrumbs: ["Test"]
---

## Diagnosis & Staging

Content with special characters: <, >, &, ", '.

Some text with "quotes" and 'apostrophes'.
"""
    file_path = tmp_path / "special.md"
    file_path.write_text(content)

    article = parser.parse_file(file_path)

    # Should handle special characters without errors
    assert article.title == "Special Characters & Symbols"
    all_text = ' '.join(article.get_all_paragraphs())
    assert len(all_text) > 0


def test_source_defaults_to_bc_cancer(parser, sample_markdown_file):
    """Test that source defaults to BC Cancer when not specified."""
    article = parser.parse_file(sample_markdown_file)

    assert article.source == "BC Cancer"


def test_source_from_bc_cancer_path(parser, tmp_path):
    """Test source detection from bc-cancer directory path."""
    # Create a file in bc-cancer directory structure
    bc_dir = tmp_path / "bc-cancer" / "articles"
    bc_dir.mkdir(parents=True)

    content = """---
title: "BC Cancer Test Article"
url: https://www.bccancer.bc.ca/test
date_scraped: 2025-11-07T00:00:00
breadcrumbs: ["Test"]
---

## Content

Test content from BC Cancer.
"""
    file_path = bc_dir / "test.md"
    file_path.write_text(content)

    article = parser.parse_file(file_path)

    # Should detect BC Cancer from path
    assert article.source == "BC Cancer"


def test_source_from_canadian_cancer_society_path(parser, tmp_path):
    """Test source detection from canadian-cancer-society directory path."""
    # Create a file in canadian-cancer-society directory structure
    ccs_dir = tmp_path / "canadian-cancer-society" / "articles"
    ccs_dir.mkdir(parents=True)

    content = """---
title: "Canadian Cancer Society Test Article"
url: https://cancer.ca/en/test
date_scraped: 2025-11-07T00:00:00
breadcrumbs: ["Test"]
---

## Content

Test content from Canadian Cancer Society.
"""
    file_path = ccs_dir / "test.md"
    file_path.write_text(content)

    article = parser.parse_file(file_path)

    # Should detect Canadian Cancer Society from path
    assert article.source == "Canadian Cancer Society"


def test_source_detection_case_insensitive(parser, tmp_path):
    """Test that source detection is case-insensitive."""
    # Test with uppercase
    dir1 = tmp_path / "BC-CANCER" / "articles"
    dir1.mkdir(parents=True)

    content = """---
title: "Test Article"
url: https://example.com/test
date_scraped: 2025-11-07T00:00:00
breadcrumbs: ["Test"]
---
## Content
Test content.
"""
    file1 = dir1 / "test.md"
    file1.write_text(content)

    article1 = parser.parse_file(file1)
    assert article1.source == "BC Cancer"

    # Test with mixed case
    dir2 = tmp_path / "Canadian-Cancer-Society" / "articles"
    dir2.mkdir(parents=True)
    file2 = dir2 / "test2.md"
    file2.write_text(content)

    article2 = parser.parse_file(file2)
    assert article2.source == "Canadian Cancer Society"


def test_source_detection_from_url_pattern(parser, tmp_path):
    """Test source detection from cancer.ca URL pattern."""
    # Create file with cancer.ca in path
    dir = tmp_path / "data" / "cancer.ca" / "articles"
    dir.mkdir(parents=True)

    content = """---
title: "Test Article"
url: https://cancer.ca/en/test
date_scraped: 2025-11-07T00:00:00
breadcrumbs: ["Test"]
---
## Content
Test content.
"""
    file_path = dir / "test.md"
    file_path.write_text(content)

    article = parser.parse_file(file_path)

    # Should detect Canadian Cancer Society from cancer.ca pattern
    assert article.source == "Canadian Cancer Society"


def test_source_detection_bccancer_variant(parser, tmp_path):
    """Test source detection with bccancer (no hyphen) variant."""
    dir = tmp_path / "data" / "bccancer" / "articles"
    dir.mkdir(parents=True)

    content = """---
title: "Test Article"
url: https://example.com/test
date_scraped: 2025-11-07T00:00:00
breadcrumbs: ["Test"]
---
## Content
Test content.
"""
    file_path = dir / "test.md"
    file_path.write_text(content)

    article = parser.parse_file(file_path)

    # Should detect BC Cancer from bccancer pattern
    assert article.source == "BC Cancer"


def test_source_defaults_to_bc_cancer_with_no_match(parser, tmp_path):
    """Test that source defaults to BC Cancer when no pattern matches."""
    # Create file with no recognizable source pattern
    dir = tmp_path / "unknown" / "source" / "articles"
    dir.mkdir(parents=True)

    content = """---
title: "Test Article"
url: https://example.com/test
date_scraped: 2025-11-07T00:00:00
breadcrumbs: ["Test"]
---
## Content
Test content.
"""
    file_path = dir / "test.md"
    file_path.write_text(content)

    article = parser.parse_file(file_path)

    # Should default to BC Cancer
    assert article.source == "BC Cancer"


def test_multiple_sources_in_dataset(parser, tmp_path):
    """Test parsing articles from different sources."""
    # Create BC Cancer file
    bc_dir = tmp_path / "bc-cancer"
    bc_dir.mkdir(parents=True)
    bc_content = """---
title: "BC Cancer Article"
url: https://www.bccancer.bc.ca/test
date_scraped: 2025-11-07T00:00:00
breadcrumbs: ["Test"]
---
## Content
BC Cancer content.
"""
    bc_file = bc_dir / "bc_article.md"
    bc_file.write_text(bc_content)

    # Create Canadian Cancer Society file
    ccs_dir = tmp_path / "canadian-cancer-society"
    ccs_dir.mkdir(parents=True)
    ccs_content = """---
title: "CCS Article"
url: https://cancer.ca/en/test
date_scraped: 2025-11-07T00:00:00
breadcrumbs: ["Test"]
---
## Content
Canadian Cancer Society content.
"""
    ccs_file = ccs_dir / "ccs_article.md"
    ccs_file.write_text(ccs_content)

    # Parse both articles
    bc_article = parser.parse_file(bc_file)
    ccs_article = parser.parse_file(ccs_file)

    # Verify both have source information
    assert bc_article.source is not None
    assert ccs_article.source is not None
    assert bc_article.source == "BC Cancer"
    assert ccs_article.source == "Canadian Cancer Society"


def test_date_parsing_with_timezone_plus_sign(parser, tmp_path):
    """Test date parsing with '+' timezone (line 91)."""
    # Use datetime objects that will work with fromisoformat
    from datetime import datetime

    content = """---
title: "Test Article"
url: https://example.com/test
date_scraped: "2024-01-15 10:30:00+05:00"
breadcrumbs: ["Test"]
---
## Content
Test content.
"""
    file_path = tmp_path / "test.md"
    file_path.write_text(content)

    article = parser.parse_file(file_path)

    # Should parse successfully and extract date (lines 91, 94)
    assert article.date_scraped is not None
    # Just verify that we got a datetime object - the parsing logic
    # splits on '+' and uses datetime parsing


def test_date_parsing_iso_format_with_time(parser, tmp_path):
    """Test date parsing with ISO format containing time (line 94)."""
    # Use ISO format with 'T' but no timezone - this will hit line 94 directly
    content = """---
title: "Test Article"
url: https://example.com/test
date_scraped: "2024-03-15T14:30:45"
breadcrumbs: ["Test"]
---
## Content
Test content.
"""
    file_path = tmp_path / "test.md"
    file_path.write_text(content)

    article = parser.parse_file(file_path)

    # Should parse ISO format with time using fromisoformat (line 94)
    assert article.date_scraped is not None
    assert article.date_scraped.year == 2024
    assert article.date_scraped.month == 3
    assert article.date_scraped.day == 15
    assert article.date_scraped.hour == 14
    assert article.date_scraped.minute == 30
    assert article.date_scraped.second == 45


def test_date_parsing_missing_date_scraped(parser, tmp_path):
    """Test date parsing when date_scraped is missing (line 102)."""
    content = """---
title: "Test Article"
url: https://example.com/test
breadcrumbs: ["Test"]
---
## Content
Test content without date_scraped field.
"""
    file_path = tmp_path / "test.md"
    file_path.write_text(content)

    article = parser.parse_file(file_path)

    # Should use current time as fallback
    assert article.date_scraped is not None
    # Date should be recent (within last minute)
    from datetime import datetime, timedelta
    assert datetime.now() - article.date_scraped < timedelta(minutes=1)


def test_parse_sections_with_paragraph_before_new_header(parser, tmp_path):
    """Test parsing when there's a paragraph before a new header (lines 146-149)."""
    content = """---
title: "Test Article"
url: https://example.com/test
date_scraped: 2025-11-07T00:00:00
breadcrumbs: ["Test"]
---
## First Section
This is content in the first section.
More content without blank lines.
## Second Section
This is the second paragraph.
"""
    file_path = tmp_path / "test.md"
    file_path.write_text(content)

    article = parser.parse_file(file_path)

    # Should have two sections
    assert len(article.sections) >= 2

    # First section should have saved the paragraph before the new header (lines 146-149)
    first_section = article.sections[0]
    assert len(first_section.paragraphs) > 0
    assert "first section" in first_section.paragraphs[0].lower()


def test_parse_blockquote_content(parser, tmp_path):
    """Test parsing content with blockquotes (line 210)."""
    content = """---
title: "Test Article"
url: https://example.com/test
date_scraped: 2025-11-07T00:00:00
breadcrumbs: ["Test"]
---
## Section With Blockquote

> This is a blockquote
> It spans multiple lines

Regular paragraph after blockquote.
"""
    file_path = tmp_path / "test.md"
    file_path.write_text(content)

    article = parser.parse_file(file_path)

    # Should parse blockquote content
    assert len(article.sections) > 0
    assert len(article.sections[0].paragraphs) > 0

    # Blockquote content should be extracted (without '>')
    all_text = ' '.join(article.sections[0].paragraphs)
    assert "blockquote" in all_text.lower()
    assert ">" not in all_text  # '>' should be stripped


def test_parse_directory_not_found(parser, tmp_path):
    """Test parse_directory with non-existent directory (line 244)."""
    nonexistent_dir = tmp_path / "nonexistent"

    with pytest.raises(FileNotFoundError) as exc_info:
        parser.parse_directory(nonexistent_dir)

    assert "Directory not found" in str(exc_info.value)


def test_parse_directory_with_invalid_file(parser, tmp_path):
    """Test parse_directory with a file that fails to parse (lines 251-253)."""
    # Create one valid file
    valid_content = """---
title: "Valid Article"
url: https://example.com/valid
date_scraped: 2025-11-07T00:00:00
breadcrumbs: ["Test"]
---
## Content
Valid content.
"""
    valid_file = tmp_path / "valid.md"
    valid_file.write_text(valid_content)

    # Create one invalid file (corrupted YAML frontmatter)
    invalid_content = """---
title: "Invalid Article
url: https://example.com/invalid
date_scraped: 2025-11-07T00:00:00
breadcrumbs: ["Test"
---
## Content
Invalid content with broken YAML.
"""
    invalid_file = tmp_path / "invalid.md"
    invalid_file.write_text(invalid_content)

    # Parse directory - should skip invalid file and continue (lines 251-253)
    articles = parser.parse_directory(tmp_path)

    # Should still parse the valid file successfully
    # The invalid file should be skipped with exception handling
    assert len(articles) >= 1
    assert any(a.title == "Valid Article" for a in articles)

    # Should not include the invalid article
    assert not any("Invalid Article" in a.title for a in articles)


# --- Lists and their lead-ins -------------------------------------------------

LIST_ARTICLE = """---
title: "Chemotherapy for test cancer"
url: https://example.com/chemo
---

# Chemotherapy for test cancer

## Side effects

Side effects depend on the drug, the dose and how it's given.

Some common side effects of chemotherapy drugs used for test cancer are:

Advertisement

  * [low blood cell counts](https://example.com/side-effects/low_blood_counts#ci_89)
  * [fatigue](https://example.com/side-effects/fatigue)
  * nausea and
    vomiting

Tell your healthcare team about any side effects.

## Steps

Follow these steps:

1. Talk to your **doctor**.

2. Book a ![diagram](https://example.com/img.png)test.
"""


@pytest.fixture
def list_article(parser, tmp_path):
    path = tmp_path / "chemo.md"
    path.write_text(LIST_ARTICLE)
    return parser.parse_file(path)


def _section(article, name):
    return next(s for s in article.sections if s.name == name)


def test_list_joins_its_lead_in(list_article):
    """A lead-in and the list after it (split by a blank line) become one paragraph."""
    paragraphs = _section(list_article, "Side effects").paragraphs

    assert paragraphs == [
        "Side effects depend on the drug, the dose and how it's given.",
        "Some common side effects of chemotherapy drugs used for test cancer are:\n"
        "- low blood cell counts\n"
        "- fatigue\n"
        "- nausea and vomiting",
        "Tell your healthcare team about any side effects.",
    ]


def test_no_paragraph_is_a_bare_lead_in(list_article):
    """Including when an "Advertisement" slot sits between lead-in and list."""
    for paragraph in list_article.get_all_paragraphs():
        assert not paragraph.rstrip().endswith(":"), paragraph
        assert "Advertisement" not in paragraph


def test_links_keep_only_their_text(list_article):
    all_text = "\n".join(list_article.get_all_paragraphs())

    assert "http" not in all_text
    assert "](" not in all_text
    # Underscores inside a URL must not be read as italics
    assert "low blood cell counts" in all_text


def test_numbered_loose_list_and_images(list_article):
    """Numbered items keep their numbers, loose items rejoin, images are dropped."""
    assert _section(list_article, "Steps").paragraphs == [
        "Follow these steps:\n1. Talk to your doctor.\n2. Book a test."
    ]


def test_prose_link_keeps_text_without_url(parser, sample_markdown_file):
    all_text = " ".join(parser.parse_file(sample_markdown_file).get_all_paragraphs())

    assert "see this link." in all_text
    assert "example.com" not in all_text


# --- Site navigation lines (2026-12-01) -------------------------------------
# About a quarter of the corpus was text repeated on 20+ pages, mostly site
# chrome. These tests pin which lines the parser drops and which it keeps.

CLEVELAND_PAGE = """---
title: "Heel Spurs"
url: https://my.clevelandclinic.org/health/diseases/21965-heel-spurs
date_scraped: 2025-11-15T00:00:00
breadcrumbs: ["Health", "Diseases"]
---

# Heel Spurs

Advertisement

Cleveland Clinic is a non-profit academic medical center. Advertising on our site helps support our mission. We do not endorse non-Cleveland Clinic products or services. [Policy](https://health.clevelandclinic.org/advertising-policy)

Care at Cleveland Clinic

[Find a Doctor and Specialists](https://my.clevelandclinic.org/staff)

[Make an Appointment](https://my.clevelandclinic.org/appointments)

ContentsArrow Down[Overview](https://x#overview)[Symptoms and Causes](https://x#symptoms)

### What is a heel spur?

A heel spur is a bony growth on your [heel bone](https://my.clevelandclinic.org/health/body/heel).

### How are heel spurs treated?

Treatments include:

- [Rest](https://my.clevelandclinic.org/health/rest)
- Ice

### A note from Cleveland Clinic

Surgery is the only way to remove a heel spur.

Learn more about the [Health Library](https://my.clevelandclinic.org/health/about) and our [editorial process](https://my.clevelandclinic.org/editorial).

### Care at Cleveland Clinic

Cleveland Clinic's orthopaedic providers can guide you through testing, treatment and beyond.

![Doctor examining a foot.](https://my.clevelandclinic.org/foot.jpg)

[Get Orthopaedic Care](https://my.clevelandclinic.org/orthopaedics)

[](mailto:?subject=Heel%20Spurs)

Medically Reviewed

Last reviewed on 04/06/2023.

Learn more about the [Health Library](https://my.clevelandclinic.org/health/about) and our [editorial process](https://my.clevelandclinic.org/editorial).

#### References

Copyright ©2025 Elsevier Inc. All Rights Reserved.

Note: Introduction and Additional Common Questions written and medically approved by Cleveland Clinic professionals.

[Terms of use](https://my.clevelandclinic.org/elsevier-terms-of-use).

Smith J. Heel spurs. Foot Journal. 2020.
"""

CCS_PAGE = """---
title: "Acute lymphoblastic leukemia statistics"
url: https://cancer.ca/en/cancer-information/cancer-types/all/statistics
date_scraped: 2025-11-15T00:00:00
breadcrumbs: ["Cancer types"]
---

## Survival

Learn about survival statistics for acute lymphoblastic leukemia (ALL).

[ Learn more on Survival statistics for acute lymphoblastic leukemia](https://cancer.ca/en/survival)

For more information about cancer statistics, go to [Canadian Cancer Statistics](https://cancer.ca/en/research/cancer-statistics).

## Risk factors

[Lynch syndrome](https://cancer.ca/en/lynch)

[Cookie Preferences](https://cancer.ca/cookies)

[Back to top](#top)
"""


def _texts(article):
    return [p for s in article.sections for p in s.paragraphs]


def _write(tmp_path, source_dir, content):
    d = tmp_path / source_dir / "articles"
    d.mkdir(parents=True)
    path = d / "page.md"
    path.write_text(content)
    return path


def test_cleveland_clinic_navigation_lines_are_dropped(parser, tmp_path):
    article = parser.parse_file(_write(tmp_path, "cleveland-clinic", CLEVELAND_PAGE))
    joined = "\n".join(_texts(article))
    for chrome in (
        "Advertising on our site",
        "Care at Cleveland Clinic",
        "Find a Doctor and Specialists",
        "Make an Appointment",
        "ContentsArrow Down",
        "Overview",
        "orthopaedic providers can guide you",
        "Get Orthopaedic Care",
        "Medically Reviewed",
        "Last reviewed on",
        "Health Library",
        "Elsevier",
        "Terms of use",
        "Additional Common Questions",
    ):
        assert chrome not in joined, chrome


def test_cleveland_clinic_content_is_kept(parser, tmp_path):
    texts = _texts(parser.parse_file(_write(tmp_path, "cleveland-clinic", CLEVELAND_PAGE)))
    assert "A heel spur is a bony growth on your heel bone." in texts
    # A list item that is only a link is content, not navigation
    assert "Treatments include:\n- Rest\n- Ice" in texts
    assert "Surgery is the only way to remove a heel spur." in texts
    # A heading after the "Care at Cleveland Clinic" section ends the skip
    assert "Smith J. Heel spurs. Foot Journal. 2020." in texts
    names = [s.name for s in parser.parse_file(_write(tmp_path / "b", "cleveland-clinic", CLEVELAND_PAGE)).sections]
    assert "Care at Cleveland Clinic" not in names


def test_ccs_navigation_links_are_dropped_and_content_kept(parser, tmp_path):
    texts = _texts(parser.parse_file(_write(tmp_path, "canadian-cancer-society", CCS_PAGE)))
    joined = "\n".join(texts)
    assert "Learn more on" not in joined
    assert "Cookie Preferences" not in joined
    assert "Back to top" not in joined
    # The teaser and the referral sentence answer "where can I find more?"
    assert "Learn about survival statistics for acute lymphoblastic leukemia (ALL)." in texts
    assert "For more information about cancer statistics, go to Canadian Cancer Statistics." in texts
    # Outside Cleveland Clinic, a standalone link is content unless it is navigation wording
    assert "Lynch syndrome" in texts
