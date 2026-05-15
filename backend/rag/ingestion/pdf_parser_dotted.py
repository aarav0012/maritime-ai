# ingestion/pdf_parser_dotted.py
# Parser for PDFs using dotted decimal numbering (x.x.x.x format)
# e.g. Common Structural Rules, IACS publications

import re
import pdfplumber
from pathlib import Path
from ingestion.pdf_parser import ParsedArticle


# ── Regex patterns ────────────────────────────────────────────────────────────

# Matches any dotted number token at the start of a segment:
# "1", "1.1", "1.1.1", "1.1.1.1", "1.1.1.1.1" etc.
DOTTED_NUMBER = re.compile(
    r'(?<!\w)(\d+(?:\.\d+)*)(?=\s+\S)'
)

# Depth classifiers
SECTION_RE      = re.compile(r'^\d+$')                     # "1"
SUBSECTION_RE   = re.compile(r'^\d+\.\d+$')                # "1.1"
SUBSUBSEC_RE    = re.compile(r'^\d+\.\d+\.\d+$')           # "1.1.1"
ARTICLE_RE      = re.compile(r'^\d+\.\d+\.\d+\.\d+$')      # "1.1.1.1"

# Note marker
NOTE_RE = re.compile(r'^Note\b', re.IGNORECASE)

# Equation heuristic
EQUATION_RE = re.compile(r'[=\+\-\*/÷×√∑∫]{1,}|[\(\)]{2,}')


def _detect_equation(text: str) -> bool:
    return len(EQUATION_RE.findall(text)) >= 3


def _depth(num: str) -> int:
    return num.count('.') + 1

def _extract_heading_title(content: str) -> str:
    """
    Extract just the heading title from a content segment,
    stopping before the next number token begins.
    e.g. "General 1.1.1 Applicability" → "General"
    e.g. "Introduction to Common Structural Rules" → "Introduction to Common Structural Rules"
    """
    # Stop at the next dotted number or 3-digit article number
    stop = re.search(r'\b\d+(?:\.\d+)+\b|\b\d{3,4}\.', content)
    if stop:
        title = content[:stop.start()].strip()
    else:
        title = content.strip()

    # Also stop at sentence boundary (first full stop followed by capital)
    sentence_stop = re.search(r'\.\s+[A-Z]', title)
    if sentence_stop:
        title = title[:sentence_stop.start()].strip()

    return title[:120]


def _split_page_into_segments(text: str) -> list[tuple[str, str]]:
    """
    Split a flat page string into (number, content) segments.
    
    Strategy: find all dotted number tokens, use their positions
    to slice the string between consecutive tokens.
    
    Returns list of (number_token, text_content) tuples.
    Also captures "Note" blocks and appends them to the previous segment.
    """
    # Find all number token positions
    matches = list(DOTTED_NUMBER.finditer(text))
    
    if not matches:
        return []

    segments = []
    for i, match in enumerate(matches):
        num = match.group(1)
        start = match.end()  # content starts after the number
        end = matches[i + 1].start() if i + 1 < len(matches) else len(text)
        content = text[start:end].strip()
        segments.append((num, content))

    # Handle Note blocks — find "Note" text between segments and
    # append to the previous segment
    # Notes appear as plain text not preceded by a number token
    # They're already captured in the content of the preceding segment
    # because we slice up to the next number token — so no extra handling needed

    return segments


def _build_title(
    part: str,
    section_num: str,
    section_title: str,
    subsection_num: str,
    subsection_title: str,
    subsubsec_num: str,
    subsubsec_title: str,
    article_num: str,
) -> str:
    """Build full hierarchical title string."""
    parts = []
    if part:
        parts.append(part)
    if section_num and section_title:
        parts.append(f"Section {section_num} {section_title}")
    if subsection_num and subsection_title:
        parts.append(f"{subsection_num} {subsection_title}")
    if subsubsec_num and subsubsec_title:
        parts.append(f"{subsubsec_num} {subsubsec_title}")
    parts.append(f"{article_num}")
    return " > ".join(parts)


def parse_pdf_dotted(pdf_path: str | Path) -> list[ParsedArticle]:
    """
    Parse a PDF using dotted decimal numbering (x.x.x.x) into ParsedArticle objects.
    Each leaf node (x.x.x.x) becomes one article-level chunk.

    Args:
        pdf_path: Path to the PDF file.

    Returns:
        List of ParsedArticle objects.
    """
    pdf_path = Path(pdf_path)
    source_doc = pdf_path.name

    # Try to extract Part info from filename
    # e.g. "CSR_Part12_DoublHullTankers.pdf" → "Part 12"
    part_match = re.search(r'[Pp]art\s*(\d+)', pdf_path.stem)
    part_label = f"Part {part_match.group(1)}" if part_match else ""

    # State tracking
    current_section_num   = ""
    current_section_title = ""
    current_subsec_num    = ""
    current_subsec_title  = ""
    current_subsubsec_num   = ""
    current_subsubsec_title = ""

    # Article buffer
    current_article_num   = None
    current_article_lines = []
    current_page_start    = 1

    articles: list[ParsedArticle] = []

    def flush_article():
        if current_article_num is None:
            return
        content = " ".join(current_article_lines).strip()
        # Clean up excessive spaces
        content = re.sub(r' {2,}', ' ', content)
        if not content:
            return

        title = _build_title(
            part_label,
            current_section_num,
            current_section_title,
            current_subsec_num,
            current_subsec_title,
            current_subsubsec_num,
            current_subsubsec_title,
            current_article_num,
        )

        # chapter and section fields map to our ParsedArticle dataclass
        chapter_str = (
            f"Part {part_label} > Section {current_section_num} "
            f"{current_section_title}".strip()
        )
        section_str = (
            f"{current_subsec_num} {current_subsec_title} > "
            f"{current_subsubsec_num} {current_subsubsec_title}".strip(" >")
        )

        articles.append(ParsedArticle(
            article_id=current_article_num,
            article_title=content[:80],   # first 80 chars as title preview
            chapter=chapter_str,
            section=section_str,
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

            segments = _split_page_into_segments(text)

            for num, content in segments:
                d = _depth(num)

                if d == 1 and SECTION_RE.match(num):
                    flush_article()
                    current_article_num = None
                    current_section_num   = num
                    current_section_title = content.split('.')[0].strip()[:120]
                    current_subsec_num    = ""
                    current_subsec_title  = ""
                    current_subsubsec_num   = ""
                    current_subsubsec_title = ""

                elif d == 2 and SUBSECTION_RE.match(num):
                    flush_article()
                    current_article_num = None
                    current_subsec_num    = num
                    current_subsec_title  = content.split('.')[0].strip()[:120]
                    current_subsubsec_num   = ""
                    current_subsubsec_title = ""

                elif d == 3 and SUBSUBSEC_RE.match(num):
                    flush_article()
                    current_article_num = None
                    current_subsubsec_num   = num
                    current_subsubsec_title = content.split('.')[0].strip()[:120]

                elif d == 4 and ARTICLE_RE.match(num):
                    flush_article()
                    current_article_num   = num
                    current_article_lines = [content]
                    current_page_start    = page_num

                elif d >= 5:
                    # Deeper nesting — append to current article
                    if current_article_num:
                        current_article_lines.append(f"{num} {content}")

    flush_article()

    return articles