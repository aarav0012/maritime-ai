# ingestion/chunker.py
import hashlib
from dataclasses import dataclass, field
from pathlib import Path

from numpy.strings import index
from ingestion.pdf_parser import ParsedArticle, parse_pdf_auto
from ingestion.table_converter import extract_tables_from_pdf, build_article_table_map

SKIP_FILES = {
    "Introduction to the Classification Technical Rules_2025.pdf",
    "New Notation(Eng).pdf",
}

@dataclass
class Chunk:
    """
    Final chunk object ready to be embedded and stored in the vector DB.
    One chunk = one article (with tables appended if present).
    """
    chunk_id: str           # unique ID: "{source_doc}_{article_id}"
    article_id: str         # e.g. "101"
    article_title: str      # e.g. "Application"
    title: str              # full hierarchical title for citations
    content: str            # article text content
    tables_html: list[str]  # list of HTML table strings (can be empty)
    source_doc: str         # source PDF filename
    page_start: int         # page number where article starts
    has_table: bool         # True if tables_html is non-empty
    has_equation: bool      # True if equations detected in content

    @property
    def full_content(self) -> str:
        """
        Combined content passed to the LLM during generation.
        Appends HTML tables after the article text.
        """
        if not self.tables_html:
            return self.content
        tables_block = "\n\n".join(self.tables_html)
        return f"{self.content}\n\n--- Tables ---\n{tables_block}"

    @property
    def embed_text(self) -> str:
        """
        Text used for embedding / similarity search.
        We embed title + content (without HTML tables — they hurt embeddings).
        """
        return f"{self.title}\n\n{self.content}"


def build_chunks(pdf_path: str | Path) -> list[Chunk]:
    """
    Parse a single PDF and build a list of Chunk objects.
    Tables are extracted and attached to their parent articles.

    Args:
        pdf_path: Path to a single regulation PDF.

    Returns:
        List of Chunk objects ready for embedding.
    """
    pdf_path = Path(pdf_path)

    # Step 1: Parse articles
    articles: list[ParsedArticle] = parse_pdf_auto(pdf_path)
    if not articles:
        print(f"  [WARNING] No articles found in {pdf_path.name}")
        return []

    # Step 2: Extract tables and build article_id -> [html] map
    tables = extract_tables_from_pdf(pdf_path)
    table_map = build_article_table_map(tables)

    # Step 3: Build chunks by combining articles with their tables
    chunks: list[Chunk] = []
    safe_doc_name = pdf_path.stem.replace(" ", "_").replace("(", "").replace(")", "")

    for index, article in enumerate(articles):
        article_tables = table_map.get(article.article_id, [])
        has_table = len(article_tables) > 0

        # Unique ID: strip spaces and special chars from filename
        # updated — dots removed from article_id, hash guarantees uniqueness
        safe_article_id = article.article_id.replace(".", "_")

        full_title = (
                    f"{safe_doc_name}_{article.chapter}_{article.section}_"
                    f"{article.article_id}_{article.page_start}_{index}"
                )        
        title_hash = hashlib.md5(full_title.encode()).hexdigest()[:8]
        chunk_id = f"{safe_doc_name}_{safe_article_id}_{title_hash}"

        chunk = Chunk(
            chunk_id=chunk_id,
            article_id=article.article_id,
            article_title=article.article_title,
            title=article.title,
            content=article.content,
            tables_html=article_tables,
            source_doc=article.source_doc,
            page_start=article.page_start,
            has_table=has_table,
            has_equation=article.has_equation,
        )
        chunks.append(chunk)

    return chunks


def build_chunks_from_directory(pdf_dir: str | Path) -> list[Chunk]:
    """
    Build chunks from all PDFs in a directory.

    Args:
        pdf_dir: Path to folder containing regulation PDFs.

    Returns:
        Combined list of Chunk objects from all PDFs.
    """
    pdf_dir = Path(pdf_dir)
    all_chunks: list[Chunk] = []
    pdf_files = sorted(pdf_dir.glob("*.pdf"))

    if not pdf_files:
        print(f"[WARNING] No PDF files found in {pdf_dir}")
        return all_chunks

    for pdf_file in pdf_files:
        if pdf_file.name in SKIP_FILES:
            print(f"[Skipping] {pdf_file.name}")
            continue
        print(f"[Chunking] {pdf_file.name} ...")
        try:
            chunks = build_chunks(pdf_file)
            all_chunks.extend(chunks)
            tables_count = sum(1 for c in chunks if c.has_table)
            equations_count = sum(1 for c in chunks if c.has_equation)
            print(f"  → {len(chunks)} chunks | {tables_count} with tables | {equations_count} with equations")
        except Exception as e:
            print(f"  [ERROR] Failed to chunk {pdf_file.name}: {e}")

    print(f"\n[Done] Total chunks built: {len(all_chunks)}")
    return all_chunks