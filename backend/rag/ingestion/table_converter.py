# ingestion/table_converter.py

import pdfplumber
import re
from pathlib import Path
from dataclasses import dataclass


@dataclass
class ExtractedTable:
    """Represents one table extracted from a regulation PDF."""
    article_id: str       # which article this table belongs to
    table_index: int      # table number within that article (1, 2, 3...)
    page_num: int         # page it was found on
    html: str             # HTML representation of the table
    source_doc: str       # source PDF filename


def _rows_to_html(rows: list[list[str | None]], caption: str = "") -> str:
    """
    Convert a list of rows (from pdfplumber) into an HTML table string.

    Args:
        rows: List of rows, each row is a list of cell values.
        caption: Optional table caption/title.

    Returns:
        HTML string representing the table.
    """
    if not rows:
        return ""

    html_lines = ['<table border="1">']

    if caption:
        html_lines.append(f"  <caption>{caption}</caption>")

    # Treat the first row as the header
    header_row = rows[0]
    html_lines.append("  <thead>")
    html_lines.append("    <tr>")
    for cell in header_row:
        cell_text = str(cell).strip() if cell is not None else ""
        html_lines.append(f"      <th>{cell_text}</th>")
    html_lines.append("    </tr>")
    html_lines.append("  </thead>")

    # Remaining rows as body
    if len(rows) > 1:
        html_lines.append("  <tbody>")
        for row in rows[1:]:
            html_lines.append("    <tr>")
            for cell in row:
                cell_text = str(cell).strip() if cell is not None else ""
                html_lines.append(f"      <td>{cell_text}</td>")
            html_lines.append("    </tr>")
        html_lines.append("  </tbody>")

    html_lines.append("</table>")
    return "\n".join(html_lines)


def _find_article_id_for_page(page_text: str) -> str | None:
    """
    Find the most recent article ID mentioned on a page.
    Used to associate a table with its parent article.
    """
    # Match article headings like "101." "205." "1201."
    matches = re.findall(r'^(\d{3,4})\.', page_text, re.MULTILINE)
    if matches:
        return matches[-1]  # last article mentioned on this page
    return None


def extract_tables_from_pdf(
    pdf_path: str | Path,
    article_id_map: dict[int, str] | None = None
) -> list[ExtractedTable]:
    """
    Extract all tables from a PDF and convert them to HTML.

    Args:
        pdf_path: Path to the PDF file.
        article_id_map: Optional dict mapping page_num -> article_id.
                        If not provided, we infer it from page text.

    Returns:
        List of ExtractedTable objects.
    """
    pdf_path = Path(pdf_path)
    source_doc = pdf_path.name
    extracted: list[ExtractedTable] = []

    # Track table index per article
    article_table_count: dict[str, int] = {}

    with pdfplumber.open(pdf_path) as pdf:
        for page_num, page in enumerate(pdf.pages, start=1):
            tables = page.extract_tables()
            if not tables:
                continue

            # Get page text to infer article ID
            page_text = page.extract_text(x_tolerance=2, y_tolerance=2) or ""

            # Use provided map or infer from text
            if article_id_map and page_num in article_id_map:
                article_id = article_id_map[page_num]
            else:
                article_id = _find_article_id_for_page(page_text) or "unknown"

            for table_rows in tables:
                if not table_rows or len(table_rows) < 2:
                    # Skip single-row or empty tables
                    continue

                # Increment table count for this article
                article_table_count[article_id] = (
                    article_table_count.get(article_id, 0) + 1
                )
                table_index = article_table_count[article_id]

                caption = f"Table {article_id}.{table_index}"
                html = _rows_to_html(table_rows, caption=caption)

                extracted.append(ExtractedTable(
                    article_id=article_id,
                    table_index=table_index,
                    page_num=page_num,
                    html=html,
                    source_doc=source_doc,
                ))

    return extracted


def build_article_table_map(
    tables: list[ExtractedTable],
) -> dict[str, list[str]]:
    """
    Build a lookup dict: article_id -> list of HTML table strings.
    Used by the chunker to attach tables to their parent article.

    Args:
        tables: List of ExtractedTable objects.

    Returns:
        Dict mapping article_id to list of HTML strings.
    """
    table_map: dict[str, list[str]] = {}
    for t in tables:
        if t.article_id not in table_map:
            table_map[t.article_id] = []
        table_map[t.article_id].append(t.html)
    return table_map