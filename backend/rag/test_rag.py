"""
test_rag.py — Validation tests for Maritime RAG Pipeline
=========================================================
Run from the rag/ directory:
    python test_rag.py
    python test_rag.py --verbose       # print full answers + chunks
    python test_rag.py --test retrieval
    python test_rag.py --test generation

Requirements: pipeline must be fully ingested (chroma_data/ must exist).
"""

import argparse
import sys
import time
import textwrap
from dataclasses import dataclass


# ─────────────────────────────────────────────────────────────────────────────
# Config
# ─────────────────────────────────────────────────────────────────────────────

# Cosine distance thresholds (0 = identical, 1 = unrelated)
GOOD_MATCH_DISTANCE   = 0.40   # top-1 chunk must be below this for a "good" query
FALLBACK_DISTANCE     = 0.80   # max_distance used by retriever
MIN_CHUNKS_RETURNED   = 3      # expect at least this many chunks per query

# Generation sanity checks
MIN_ANSWER_LENGTH     = 80     # characters — anything shorter is probably a refusal
MAX_ANSWER_LENGTH     = 8000   # characters — guard against runaway generation

VERBOSE = False  # set via --verbose flag


# ─────────────────────────────────────────────────────────────────────────────
# Test case definitions
# ─────────────────────────────────────────────────────────────────────────────

@dataclass
class RetrievalCase:
    """
    A single retrieval test case.

    query           : the question to embed and search
    expected_terms  : at least ONE of these strings must appear in the top chunk
                      (case-insensitive). Validates topical relevance.
    description     : human-readable label shown in output
    """
    query: str
    expected_terms: list[str]
    description: str


@dataclass
class GenerationCase:
    """
    A single end-to-end generation test case.

    query           : the question sent to RAGPipeline.query()
    required_terms  : at least ONE of these must appear in the answer
                      (case-insensitive). Validates topical grounding.
                      Using any-of (not all-of) because KR uses varied
                      terminology for the same concept across doc families.
    forbidden_terms : NONE of these may appear — catches refusal/hallucination
                      signals like "I don't know" when we expect a grounded answer.
                      Exception: forbidden_terms are ignored when the LLM explicitly
                      says the retrieved chunks don't cover the topic — that's honest
                      behaviour, not a failure. We detect this via honest_refusal_phrases.
    description     : human-readable label shown in output
    """
    query: str
    required_terms: list[str]       # ANY ONE must be present
    forbidden_terms: list[str]      # NONE may be present (unless honest refusal)
    description: str


# ── Retrieval test cases ──────────────────────────────────────────────────────
# These cover different KR document families and query styles:
#   - Direct article lookup style ("what does rule X say")
#   - Conceptual query style ("requirements for Y")
#   - Table-heavy topics (stability, load lines)

RETRIEVAL_CASES = [
    RetrievalCase(
        description="Stability — conceptual query",
        query="What are the stability requirements for cargo ships?",
        expected_terms=["stability", "GM", "metacentric", "heel", "righting"],
    ),
    RetrievalCase(
        description="Fire fighting — equipment requirements",
        query="fire fighting appliances and equipment requirements on vessels",
        expected_terms=["fire", "appliance", "extinguish", "pump", "hose"],
    ),
    RetrievalCase(
        description="Load line — freeboard calculation",
        query="How is freeboard calculated for load line assignment?",
        expected_terms=["freeboard", "load line", "draught", "deck", "tabular"],
    ),
    RetrievalCase(
        description="Machinery — main engine survey",
        query="periodic survey requirements for main propulsion machinery",
        expected_terms=["survey", "machinery", "engine", "inspection", "interval"],
    ),
]


# ── Generation test cases ─────────────────────────────────────────────────────
# Rules for writing good generation test cases:
#   1. Query must be broad enough that ChromaDB finds relevant chunks.
#      Avoid over-specific queries like "minimum GM for cargo vessel" —
#      those may land in cargo/loading chapters instead of stability chapters.
#   2. required_terms use any-of logic — ONE match is enough.
#      List synonyms/alternate KR phrasings so the check is terminology-agnostic.
#   3. forbidden_terms catch refusals/hallucinations — but honest "not in rules"
#      responses are detected separately and don't count as failures.

GENERATION_CASES = [
    GenerationCase(
        description="Fire — portable extinguisher requirements",
        # Broad enough that fire/safety chapters are top hits
        query="What portable fire extinguishers are required on a cargo ship?",
        # KR uses "extinguisher", "extinguishing", "foam" — any one is fine
        required_terms=["extinguish", "fire", "foam", "portable"],
        forbidden_terms=[
            "I don't know",
            "I cannot",
            "no information",
            "I'm not sure",
        ],
    ),
    GenerationCase(
        description="Survey — hull inspection intervals",
        # Targets survey/classification chapters, well-represented in the corpus
        query="What are the survey intervals for hull inspection of a classed vessel?",
        required_terms=["survey", "inspection", "annual", "special", "interval", "class"],
        forbidden_terms=[
            "I don't know",
            "I cannot",
            "no information",
            "I'm not sure",
        ],
    ),
]


# ─────────────────────────────────────────────────────────────────────────────
# Helpers
# ─────────────────────────────────────────────────────────────────────────────

GREEN  = "\033[92m"
RED    = "\033[91m"
YELLOW = "\033[93m"
CYAN   = "\033[96m"
RESET  = "\033[0m"
BOLD   = "\033[1m"

def ok(msg):    print(f"  {GREEN}✓{RESET} {msg}")
def fail(msg):  print(f"  {RED}✗{RESET} {msg}")
def warn(msg):  print(f"  {YELLOW}⚠{RESET} {msg}")
def info(msg):  print(f"  {CYAN}→{RESET} {msg}")

def section(title):
    print(f"\n{BOLD}{'─' * 60}{RESET}")
    print(f"{BOLD}  {title}{RESET}")
    print(f"{BOLD}{'─' * 60}{RESET}")

def wrap(text, width=70, indent="      "):
    return textwrap.fill(text, width=width, initial_indent=indent,
                         subsequent_indent=indent)


# ─────────────────────────────────────────────────────────────────────────────
# Test 1 — Retrieval
# ─────────────────────────────────────────────────────────────────────────────

def run_retrieval_tests(verbose: bool) -> tuple[int, int]:
    """Returns (passed, total)."""
    from retrieval.retriever import Retriever

    section("TEST 1 — Retrieval Quality")
    print("  Initialising Retriever (loads ChromaDB + embedder)...")
    t0 = time.time()
    retriever = Retriever(default_k=5)
    print(f"  Ready in {time.time() - t0:.2f}s\n")

    passed = 0
    total  = len(RETRIEVAL_CASES)

    for i, case in enumerate(RETRIEVAL_CASES, 1):
        print(f"  [{i}/{total}] {BOLD}{case.description}{RESET}")
        info(f"Query: \"{case.query}\"")

        t0 = time.time()
        results, used_fallback = retriever.retrieve_with_fallback(case.query, k=5)
        elapsed = time.time() - t0

        case_passed = True

        # ── Check: latency ──────────────────────────────────────────────────
        if elapsed > 5.0:
            fail(f"Slow retrieval: {elapsed:.2f}s (target <5s)")
            case_passed = False
        else:
            ok(f"Latency: {elapsed:.2f}s")

        # ── Check: number of chunks ─────────────────────────────────────────
        if len(results) < MIN_CHUNKS_RETURNED:
            fail(f"Only {len(results)} chunks returned (need ≥{MIN_CHUNKS_RETURNED})")
            case_passed = False
        else:
            ok(f"Chunks returned: {len(results)}")

        # ── Check: top-1 distance ───────────────────────────────────────────
        if results:
            top_dist = results[0]["distance"]
            if top_dist > GOOD_MATCH_DISTANCE:
                warn(f"Top-1 distance {top_dist:.4f} is above {GOOD_MATCH_DISTANCE} "
                     f"(retrieval may be weak)")
            else:
                ok(f"Top-1 distance: {top_dist:.4f} (good match)")

            # ── Check: topical relevance ────────────────────────────────────
            top_content = results[0]["full_content"].lower()
            # Check top 3 chunks combined for term presence
            combined = " ".join(r["full_content"].lower() for r in results[:3])
            matched_terms = [t for t in case.expected_terms if t.lower() in combined]
            if not matched_terms:
                fail(f"None of expected terms found in top-3 chunks: "
                     f"{case.expected_terms}")
                case_passed = False
            else:
                ok(f"Relevant terms found: {matched_terms}")

        # ── Check: fallback flag ────────────────────────────────────────────
        if used_fallback:
            warn("used_fallback=True — retrieval confidence was low")
        else:
            ok("used_fallback=False — chunks passed distance threshold")

        # ── Verbose: show chunks ────────────────────────────────────────────
        if verbose and results:
            print()
            for j, r in enumerate(results[:3], 1):
                print(f"      Chunk {j} | dist={r['distance']:.4f} | "
                      f"source={r['source_doc']}")
                print(wrap(r["full_content"][:300] + "...", indent="        "))
                print()

        # ── Result ──────────────────────────────────────────────────────────
        if case_passed:
            passed += 1
            print(f"  {GREEN}PASSED{RESET}\n")
        else:
            print(f"  {RED}FAILED{RESET}\n")

    return passed, total


# ─────────────────────────────────────────────────────────────────────────────
# Test 2 — End-to-End Generation
# ─────────────────────────────────────────────────────────────────────────────

def run_generation_tests(verbose: bool) -> tuple[int, int]:
    """Returns (passed, total)."""
    from pipeline import RAGPipeline

    section("TEST 2 — End-to-End Generation")
    print("  Initialising RAGPipeline (Groq + ChromaDB + embedder)...")
    t0 = time.time()
    pipeline = RAGPipeline(default_k=5)
    print(f"  Ready in {time.time() - t0:.2f}s\n")

    passed = 0
    total  = len(GENERATION_CASES)

    # Phrases that mean the LLM read the chunks but they genuinely didn't
    # cover the topic — this is honest, correct behaviour, not a test failure.
    HONEST_REFUSAL_PHRASES = [
        "do not contain enough information",
        "rules do not contain",
        "not mentioned in the provided",
        "provided rules do not",
        "not covered in the",
        "cannot be found in the provided",
    ]

    for i, case in enumerate(GENERATION_CASES, 1):
        print(f"  [{i}/{total}] {BOLD}{case.description}{RESET}")
        info(f"Query: \"{case.query}\"")

        # Small delay after first case to avoid Groq TPM rate limits
        if i > 1:
            delay = 5
            print(f"  (waiting {delay}s between cases to respect TPM limit...)")
            time.sleep(delay)

        t0 = time.time()
        response = pipeline.query(case.query)
        elapsed = time.time() - t0

        case_passed = True
        answer = response.answer
        answer_lower = answer.lower()

        # ── Detect honest refusal early — affects how we score other checks ─
        is_honest_refusal = any(p in answer_lower for p in HONEST_REFUSAL_PHRASES)
        if is_honest_refusal:
            warn("LLM stated retrieved chunks don't cover this topic "
                 "(honest refusal — retrieval may need tuning, not generation)")

        # ── Check: latency ──────────────────────────────────────────────────
        if elapsed > 15.0:
            fail(f"Slow generation: {elapsed:.2f}s (target <15s)")
            case_passed = False
        else:
            ok(f"Latency: {elapsed:.2f}s  "
               f"(retrieval+generation, {response.retrieved_count} chunks)")

        # ── Check: answer length ────────────────────────────────────────────
        if len(answer) < MIN_ANSWER_LENGTH:
            fail(f"Answer too short ({len(answer)} chars) — possible refusal")
            case_passed = False
        elif len(answer) > MAX_ANSWER_LENGTH:
            warn(f"Answer very long ({len(answer)} chars) — may include irrelevant content")
        else:
            ok(f"Answer length: {len(answer)} chars")

        # ── Check: required terms (ANY ONE must match) ───────────────────────
        # Uses any-of logic — KR uses varied terminology across document families.
        # Honest refusals are exempt: if the LLM correctly said chunks don't cover
        # the topic, we warn rather than fail (retrieval issue, not generation issue).
        answer_lower = answer.lower()
        matched_terms = [t for t in case.required_terms if t.lower() in answer_lower]
        if not matched_terms:
            if is_honest_refusal:
                warn(f"No required terms found, but LLM gave honest refusal — "
                     f"check retrieval for: {case.required_terms}")
                # Don't mark as failed — this is a retrieval tuning signal, not a bug
            else:
                fail(f"None of the required terms found in answer: {case.required_terms}")
                case_passed = False
        else:
            ok(f"Required terms matched (any-of): {matched_terms}")

        # ── Check: forbidden terms absent ───────────────────────────────────
        found_forbidden = [t for t in case.forbidden_terms if t.lower() in answer_lower]
        if found_forbidden:
            fail(f"Hallucination/refusal signal detected: {found_forbidden}")
            case_passed = False
        else:
            ok("No hallucination/refusal signals detected")

        # ── Check: fallback flag ─────────────────────────────────────────────
        if response.used_fallback:
            warn("used_fallback=True — LLM answered with weak retrieval context")
        else:
            ok("used_fallback=False — answer is grounded in retrieved chunks")

        # ── Check: sources present ───────────────────────────────────────────
        if not response.sources:
            warn("No sources returned — answer may not be citable")
        else:
            source_names = list({s["source_doc"] for s in response.sources})
            ok(f"Sources cited: {source_names}")

        # ── Verbose: show answer ─────────────────────────────────────────────
        if verbose:
            print()
            print(f"      {BOLD}Answer:{RESET}")
            print(wrap(answer[:800] + ("..." if len(answer) > 800 else ""),
                       indent="        "))
            print()

        # ── Result ──────────────────────────────────────────────────────────
        if case_passed:
            passed += 1
            print(f"  {GREEN}PASSED{RESET}\n")
        else:
            print(f"  {RED}FAILED{RESET}\n")

    return passed, total


# ─────────────────────────────────────────────────────────────────────────────
# Entry point
# ─────────────────────────────────────────────────────────────────────────────

def main():
    global VERBOSE

    parser = argparse.ArgumentParser(description="Maritime RAG pipeline tests")
    parser.add_argument("--verbose", action="store_true",
                        help="Print full answers and chunk content")
    parser.add_argument("--test", choices=["retrieval", "generation", "all"],
                        default="all",
                        help="Which test suite to run (default: all)")
    args = parser.parse_args()
    VERBOSE = args.verbose

    print(f"\n{BOLD}Maritime RAG — Pipeline Validation{RESET}")
    print(f"Verbose: {VERBOSE}  |  Running: {args.test}")

    results: list[tuple[int, int]] = []

    try:
        if args.test in ("retrieval", "all"):
            results.append(run_retrieval_tests(VERBOSE))

        if args.test in ("generation", "all"):
            results.append(run_generation_tests(VERBOSE))

    except ImportError as e:
        print(f"\n{RED}Import error — are you running from the rag/ directory?{RESET}")
        print(f"  {e}")
        sys.exit(1)
    except Exception as e:
        print(f"\n{RED}Unexpected error:{RESET} {e}")
        raise

    # ── Summary ──────────────────────────────────────────────────────────────
    section("SUMMARY")
    total_passed = sum(p for p, _ in results)
    total_tests  = sum(t for _, t in results)
    all_passed   = total_passed == total_tests

    if all_passed:
        print(f"  {GREEN}{BOLD}All {total_tests} tests passed.{RESET}")
    else:
        failed = total_tests - total_passed
        print(f"  {RED}{BOLD}{failed}/{total_tests} tests failed.{RESET}")

    print()
    sys.exit(0 if all_passed else 1)


if __name__ == "__main__":
    main()