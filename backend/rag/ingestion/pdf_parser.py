# ingestion/pdf_parser.py

import pdfplumber
import re
from pathlib import Path
from dataclasses import dataclass, field
from typing import Optional
from pathlib import Path as _Path

@dataclass
class ParsedArticle:
    """Represents one article-level chunk from a regulation PDF."""
    article_id: str          # e.g. "101"
    article_title: str       # e.g. "Application"
    chapter: str             # e.g. "Chapter 1 General"
    section: str             # e.g. "Section 1 General"
    content: str             # full text content of the article
    source_doc: str          # filename of the source PDF
    page_start: int          # page number where article starts
    has_table: bool = False  # flag — set by table_converter later
    has_equation: bool = False  # flag — set later

    @property
    def title(self) -> str:
        """Full hierarchical title for citations."""
        return f"{self.chapter} > {self.section} > {self.article_id}. {self.article_title}"


# ── Regex patterns matching your PDF format ──────────────────────────────────

# "CHAPTER 1   GENERAL" or "CHAPTER 12   HULL STRUCTURES"
CHAPTER_PATTERN = re.compile(
    r'^CHAPTER\s+(\d+)\s+(.+)$',
    re.IGNORECASE
)

# "Section 1   General" or "Section 12   Application"
SECTION_PATTERN = re.compile(
    r'^Section\s+(\d+)\s+(.+)$',
    re.IGNORECASE
)

# "101. Application" or "205. Hull Structure"
# new — primary pattern unchanged, secondary added below
ARTICLE_PATTERN = re.compile(
    r'^(\d{3,4})\.\s+(.+)$'
)

# For documents like KR Notation Guide that use 1., 2., 3. numbering
# Requires line to start with capital letter after number to avoid
# matching paragraph sub-items like "1. the requirements..."
ARTICLE_PATTERN_SHORT = re.compile(
    r'^(\d{1,2})\.\s+([A-Z].+)$'
)


# Simple equation heuristic — lines containing =, LaTeX-like symbols
EQUATION_PATTERN = re.compile(
    r'[=\+\-\*/÷×√∑∫]{1,}|[\(\)]{2,}'
)


def _clean_text(text: str) -> str:
    """Remove excessive whitespace while preserving paragraph breaks."""
    # Normalize multiple spaces to single space per line
    lines = [' '.join(line.split()) for line in text.splitlines()]
    # Collapse more than 2 consecutive blank lines into 1
    cleaned = re.sub(r'\n{3,}', '\n\n', '\n'.join(lines))
    return cleaned.strip()


def _detect_equation(text: str) -> bool:
    """Heuristic check if text contains equations."""
    matches = EQUATION_PATTERN.findall(text)
    return len(matches) >= 3  # threshold to avoid false positives


def parse_pdf(pdf_path: str | Path) -> list[ParsedArticle]:
    """
    Parse a single regulation PDF into a list of ParsedArticle objects.
    Each object represents one article-level chunk.

    Args:
        pdf_path: Path to the PDF file.

    Returns:
        List of ParsedArticle objects in document order.
    """
    pdf_path = Path(pdf_path)
    source_doc = pdf_path.name
    articles: list[ParsedArticle] = []

    # State tracking as we scan line by line
    current_chapter = "Unknown Chapter"
    current_section = "Unknown Section"
    current_article_id: Optional[str] = None
    current_article_title: Optional[str] = None
    current_content_lines: list[str] = []
    current_page_start: int = 1

    def flush_article():
        """Save the current article buffer as a ParsedArticle."""
        if current_article_id is None:
            return
        content = _clean_text('\n'.join(current_content_lines))
        if not content:
            return
        articles.append(ParsedArticle(
            article_id=current_article_id,
            article_title=current_article_title or "",
            chapter=current_chapter,
            section=current_section,
            content=content,
            source_doc=source_doc,
            page_start=current_page_start,
            has_table=False,  # table_converter will update this
            has_equation=_detect_equation(content),
        ))

    with pdfplumber.open(pdf_path) as pdf:
        for page_num, page in enumerate(pdf.pages, start=1):
            text = page.extract_text(x_tolerance=2, y_tolerance=2)
            if not text:
                continue

            for line in text.splitlines():
                stripped = line.strip()
                if not stripped:
                    current_content_lines.append('')
                    continue

                # ── Check for CHAPTER heading ─────────────────────────────
                chapter_match = CHAPTER_PATTERN.match(stripped)
                if chapter_match:
                    current_chapter = f"Chapter {chapter_match.group(1)} {chapter_match.group(2).title()}"
                    current_section = "Unknown Section"
                    continue

                # ── Check for Section heading ─────────────────────────────
                section_match = SECTION_PATTERN.match(stripped)
                if section_match:
                    current_section = f"Section {section_match.group(1)} {section_match.group(2).title()}"
                    continue

                # ── Check for Article heading ─────────────────────────────
                article_match = ARTICLE_PATTERN.match(stripped)
                if article_match:
                    # Save the previous article before starting a new one
                    flush_article()
                    # Start new article
                    current_article_id = article_match.group(1)
                    current_article_title = article_match.group(2).strip()
                    current_content_lines = []
                    current_page_start = page_num
                    continue

                # ── Regular content line ──────────────────────────────────
                if current_article_id is not None:
                    current_content_lines.append(stripped)

    # Flush the last article in the document
    flush_article()

    # ── Fallback for short article numbering (1., 2., 3.) ────────────────
    # If nothing was extracted, retry with short article pattern
    # This handles KR Notation Guide and similar reference documents
    if not articles:
        print(f"  [Retrying with short article pattern]")
        articles = _parse_pdf_short_articles(pdf_path, source_doc)

    return articles

def _parse_pdf_short_articles(
    pdf_path: Path,
    source_doc: str,
) -> list[ParsedArticle]:
    """
    Fallback parser for documents using 1-2 digit article numbers.
    Handles KR Notation Guide and similar reference documents where
    articles are numbered 1., 2., 15. instead of 101., 201.
    """
    articles = []
    current_chapter = "Unknown Chapter"
    current_section = "Unknown Section"
    current_article_id = None
    current_article_title = None
    current_content_lines = []
    current_page_start = 1

    def flush_article():
        if current_article_id is None:
            return
        content = _clean_text('\n'.join(current_content_lines))
        if not content:
            return
        articles.append(ParsedArticle(
            article_id=current_article_id,
            article_title=current_article_title or "",
            chapter=current_chapter,
            section=current_section,
            content=content,
            source_doc=source_doc,
            page_start=current_page_start,
            has_table=False,
            has_equation=_detect_equation(content),
        ))

    with pdfplumber.open(pdf_path) as pdf:
        for page_num, page in enumerate(pdf.pages, start=1):
            text = page.extract_text(x_tolerance=2, y_tolerance=2)
            if not text:
                continue

            for line in text.splitlines():
                stripped = line.strip()
                if not stripped:
                    current_content_lines.append('')
                    continue

                # Reuse existing chapter and section patterns
                chapter_match = CHAPTER_PATTERN.match(stripped)
                if chapter_match:
                    flush_article()
                    current_article_id = None
                    current_chapter = (
                        f"Chapter {chapter_match.group(1)} "
                        f"{chapter_match.group(2).title()}"
                    )
                    current_section = "Unknown Section"
                    continue

                section_match = SECTION_PATTERN.match(stripped)
                if section_match:
                    current_section = (
                        f"Section {section_match.group(1)} "
                        f"{section_match.group(2).title()}"
                    )
                    continue

                # Short article pattern — only matches capital-led content
                # to avoid catching paragraph sub-items
                article_match = ARTICLE_PATTERN_SHORT.match(stripped)
                if article_match:
                    flush_article()
                    current_article_id    = article_match.group(1)
                    current_article_title = article_match.group(2).strip()
                    current_content_lines = []
                    current_page_start    = page_num
                    continue

                if current_article_id is not None:
                    current_content_lines.append(stripped)

    flush_article()
    return articles


def parse_directory(pdf_dir: str | Path) -> list[ParsedArticle]:
    """
    Parse all PDFs in a directory.

    Args:
        pdf_dir: Path to folder containing regulation PDFs.

    Returns:
        Combined list of ParsedArticle objects from all PDFs.
    """
    pdf_dir = Path(pdf_dir)
    all_articles: list[ParsedArticle] = []
    pdf_files = sorted(pdf_dir.glob("*.pdf"))

    if not pdf_files:
        print(f"[WARNING] No PDF files found in {pdf_dir}")
        return all_articles

    for pdf_file in pdf_files:
        print(f"[Parsing] {pdf_file.name} ...")
        try:
            articles = parse_pdf(pdf_file)
            all_articles.extend(articles)
            print(f"  → {len(articles)} articles extracted")
        except Exception as e:
            print(f"  [ERROR] Failed to parse {pdf_file.name}: {e}")

    print(f"\n[Done] Total articles extracted: {len(all_articles)}")
    return all_articles

def detect_format(pdf_path: str | _Path) -> str:
    """
    Detect whether a PDF uses flat integer article numbering
    or dotted decimal numbering by sampling the first 3 pages.
    
    Returns: "flat" or "dotted"
    """
    import pdfplumber
    dotted_hits = 0
    flat_hits   = 0

    with pdfplumber.open(pdf_path) as pdf:
        sample_pages = pdf.pages[:3]
        for page in sample_pages:
            text = page.extract_text() or ""
            # Look for dotted decimal patterns like 1.1.1.1
            dotted_hits += len(re.findall(r'\b\d+\.\d+\.\d+\.\d+', text))
            # Look for flat article patterns like "101." "205."
            flat_hits   += len(re.findall(r'^\d{3,4}\.\s+\S', text, re.MULTILINE))

    return "dotted" if dotted_hits > flat_hits else "flat"


def parse_pdf_auto(pdf_path: str | _Path) -> list[ParsedArticle]:
    """
    Auto-detect format and parse accordingly.
    Use this instead of parse_pdf() when processing mixed PDF sets.
    """
    from ingestion.pdf_parser_dotted import parse_pdf_dotted

    fmt = detect_format(pdf_path)
    if fmt == "dotted":
        print(f"  [format: dotted decimal]")
        return parse_pdf_dotted(pdf_path)
    else:
        print(f"  [format: flat integer]")
        return parse_pdf(pdf_path)