# from ingestion.pdf_parser import parse_directory

# articles = parse_directory("testdata/")

# # Check chapter/section distribution
# from collections import Counter
# chapters = Counter(a.chapter for a in articles)
# for ch, count in sorted(chapters.items()):
#     print(f"{ch}: {count} articles")

# from ingestion.table_converter import extract_tables_from_pdf, build_article_table_map

# tables = extract_tables_from_pdf("data/Guidance for OSV(Offshore Support Vessels)_2024.pdf")
# print(f"Tables found: {len(tables)}")

# for t in tables[:3]:
#     print(f"\nArticle {t.article_id} — Table {t.table_index} (page {t.page_num})")
#     print(t.html[:300])

# from ingestion.chunker import build_chunks_from_directory

# chunks = build_chunks_from_directory("testdata/")

# print(f"Total chunks: {len(chunks)}")
# print(f"\n--- First chunk ---")
# print(f"ID: {chunks[0].chunk_id}")
# print(f"Title: {chunks[0].title}")
# print(f"Has table: {chunks[0].has_table}")
# print(f"Has equation: {chunks[0].has_equation}")
# print(f"\nEmbed text preview:\n{chunks[0].embed_text[:300]}")
# print(f"\nFull content preview:\n{chunks[0].full_content[:300]}")

# from embedding.embedder import Embedder

# embedder = Embedder()

# # Test single embed
# vec = embedder.embed("What are the requirements for anchor handling vessels?")
# print(f"Vector length: {len(vec)}")
# print(f"First 5 values: {vec[:5]}")

# # Test batch
# texts = ["Hull structure requirements", "Fire fighting vessel classification"]
# vecs = embedder.embed_batch(texts, show_progress=False)
# print(f"Batch size: {len(vecs)}, each vector: {len(vecs[0])}")

# from ingestion.chunker import build_chunks_from_directory
# from vectorstore.chroma_store import ChromaStore

# # Build chunks
# chunks = build_chunks_from_directory("testdata/")

# # Add to store
# store = ChromaStore()
# store.add_chunks(chunks)  # Add again to test reset functionality

# # Test a query
# results = store.query("What are the requirements for anchor handling vessels?", k=3)

# for r in results:
#     print(f"\n--- {r['title']} ---")
#     print(f"Source: {r['source_doc']} | Page: {r['page_start']}")
#     print(f"Distance: {r['distance']:.4f}")
#     print(f"Preview: {r['full_content'][:200]}")

# from retrieval.retriever import Retriever

# retriever = Retriever()

# # Test normal retrieval
# results = retriever.retrieve(
#     "What stability requirements apply to fire fighting vessels?",
#     k=3
# )

# print(f"Results found: {len(results)}\n")
# formatted = retriever.format_for_prompt(results)
# print(formatted[:800])

# from retrieval.retriever import Retriever
# from generation.prompt_builder import build_prompt, build_messages

# retriever = Retriever()

# query = "What stability requirements apply to fire fighting vessels?"
# results = retriever.retrieve(query, k=3)
# formatted = retriever.format_for_prompt(results)

# # Test flat prompt (for simple LLMs)
# prompt = build_prompt(query, formatted)
# print("=== FLAT PROMPT (first 1000 chars) ===")
# print(prompt[:1000])

# print("\n=== MESSAGES FORMAT ===")
# messages = build_messages(query, formatted)
# for m in messages:
#     print(f"\n[{m['role'].upper()}]")
#     print(m['content'][:400])

# from dotenv import load_dotenv
# from pipeline import RAGPipeline

# load_dotenv()

# pipeline = RAGPipeline()

# response = pipeline.query(
#     "What stability requirements apply to fire fighting vessels?"
# )

# print(response.answer_with_sources)
# print(f"\n--- Meta ---")
# print(f"Chunks retrieved: {response.retrieved_count}")
# print(f"Used fallback: {response.used_fallback}")

# from ingestion.pdf_parser_dotted import parse_pdf_dotted

# articles = parse_pdf_dotted("data/PART 12_2014.pdf")
# print(f"Total articles: {len(articles)}")

# for a in articles[:5]:
#     print(f"\n{a.title}")
#     print(f"Content preview: {a.content[:100]}")

# from pathlib import Path
# pdfs = sorted(Path("data").glob("*.pdf"))
# for p in pdfs:
#     print(p.name)

# import re
# filenames = [
#     "PART 1_2025.pdf",
#     "PART 12_2014.pdf", 
#     "PART 7(CH 5, CH 6)_2025.pdf",
#     "Guidance for OSV(Offshore Support Vessels)_2024.pdf",
#     "Casebook on Interpretations_Eng_2022.pdf"
# ]
# for f in filenames:
#     m = re.search(r'[Pp][Aa][Rr][Tt]\s*(\d+)', f)
#     print(f"{f[:50]} → {'Part ' + m.group(1) if m else 'NO MATCH'}")

# from ingestion.pdf_parser_dotted import parse_pdf_dotted

# articles = parse_pdf_dotted("data/PART 1_2025.pdf")
# print(f"Total: {len(articles)}")
# for a in articles[:5]:
#     print(f"\nTitle: {a.title}")
#     print(f"Preview: {a.content[:100]}")

# from pathlib import Path
# from ingestion.pdf_parser import detect_format

# for pdf in sorted(Path("data").glob("*.pdf")):
#     fmt = detect_format(pdf)
#     print(f"{fmt:8}  {pdf.name}")

# import pdfplumber

# with pdfplumber.open("data/PART 1_2025.pdf") as pdf:
#     for i in [0, 1, 2]:
#         print(f"\n{'='*60}")
#         print(f"RAW PAGE {i+1}")
#         print('='*60)
#         text = pdf.pages[i].extract_text(x_tolerance=2, y_tolerance=2)
#         print(repr(text[:1000]))  # repr shows actual \n characters


# import pdfplumber
# from pathlib import Path

# for pdf_path in sorted(Path("data").glob("*.pdf")):
#     with pdfplumber.open(pdf_path) as pdf:
#         text = ""
#         for page in pdf.pages[:3]:
#             t = page.extract_text() or ""
#             text += t
    
#     import re
#     dotted = len(re.findall(r'\b\d+\.\d+\.\d+\.\d+\b', text))
#     flat   = len(re.findall(r'^\d{3,4}\.\s+\S', text, re.MULTILINE))
    
#     if dotted > 0:
#         print(f"DOTTED({dotted:3d}) flat({flat:3d})  {pdf_path.name}")


# import pdfplumber

# files_to_check = [
#     "data/Casebook on Interpretations_Eng_2022.pdf",
#     "data/Circular (E) Total_2025.pdf",
#     "data/KR Notation Guide_2025.pdf",
#     "data/Introduction to the Classification Technical Rules_2025.pdf",
# ]

# for fpath in files_to_check:
#     print(f"\n{'='*60}")
#     print(f"FILE: {fpath.split('/')[-1]}")
#     print('='*60)
#     with pdfplumber.open(fpath) as pdf:
#         # sample pages 3-6, skip cover pages
#         for i in range(2, 6):
#             if i >= len(pdf.pages):
#                 break
#             text = pdf.pages[i].extract_text(x_tolerance=2, y_tolerance=2) or ""
#             print(f"\n--- Page {i+1} ---")
#             print(text[:400])

# from ingestion.chunker import build_chunks_from_directory

# chunks = build_chunks_from_directory("data/")
# print(f"\nTotal chunks: {len(chunks)}")

# # Check KR Notation Guide got parsed
# notation_chunks = [c for c in chunks if "Notation" in c.source_doc]
# print(f"KR Notation Guide chunks: {len(notation_chunks)}")
# if notation_chunks:
#     print(f"Sample: {notation_chunks[0].title}")
#     print(f"Preview: {notation_chunks[0].content[:150]}")

# # Confirm skipped files produced no chunks
# skipped = [c for c in chunks if "Introduction to the Classification" in c.source_doc]
# print(f"\nSkipped file chunks (should be 0): {len(skipped)}")

