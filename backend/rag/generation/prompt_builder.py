# generation/prompt_builder.py


# ── System instructions (from the paper) ─────────────────────────────────────
# These three instructions are what prevent hallucination and keep
# the model grounded strictly in the retrieved regulation text.

SYSTEM_INSTRUCTIONS = """You are a maritime regulation expert assistant. You answer questions strictly based on the regulation articles provided to you.

Follow these rules without exception:
1. Deeply understand the provided regulation rules and answer insightfully and precisely.
2. If the provided rules contain equations or tables, use them actively in your answer — work through the numbers where relevant.
3. Base your answer strictly and only on the provided rules. Do not use any outside knowledge. If the provided rules do not contain enough information to answer, say so explicitly.

Always end your answer by citing which Rule(s) you used, referencing their Title and Source."""


def build_prompt(
    query: str,
    formatted_rules: str,
    include_system: bool = True,
) -> str:
    """
    Assemble the full prompt to send to the LLM.

    Args:
        query: The user's question.
        formatted_rules: Output of Retriever.format_for_prompt().
        include_system: Whether to prepend the system instructions block.
                        Set False if your LLM call uses a separate system param.

    Returns:
        Complete prompt string.
    """
    rules_block = f"""--- Regulation Articles ---
{formatted_rules}
--- End of Regulation Articles ---"""

    query_block = f"Question: {query}"

    if include_system:
        return f"{SYSTEM_INSTRUCTIONS}\n\n{rules_block}\n\n{query_block}"
    else:
        return f"{rules_block}\n\n{query_block}"


def build_messages(
    query: str,
    formatted_rules: str,
) -> list[dict]:
    """
    Build a messages list for APIs that use role-based format
    (OpenAI-style, Gemini, etc.).

    Args:
        query: The user's question.
        formatted_rules: Output of Retriever.format_for_prompt().

    Returns:
        List of message dicts with 'role' and 'content' keys.
    """
    user_content = (
        f"--- Regulation Articles ---\n"
        f"{formatted_rules}\n"
        f"--- End of Regulation Articles ---\n\n"
        f"Question: {query}"
    )

    return [
        {"role": "system", "content": SYSTEM_INSTRUCTIONS},
        {"role": "user",   "content": user_content},
    ]


def format_answer_with_sources(
    answer: str,
    results: list[dict],
) -> str:
    """
    Append a clean sources block below the LLM's answer.
    Use this for display in your dashboard or voice assistant UI.

    Args:
        answer: Raw answer text from the LLM.
        results: List of result dicts from Retriever.retrieve().

    Returns:
        Answer with a formatted sources section appended.
    """
    if not results:
        return answer

    source_lines = []
    for i, r in enumerate(results, start=1):
        source_lines.append(
            f"  [{i}] {r['title']}\n"
            f"      {r['source_doc']} — Page {r['page_start']}"
        )

    sources_block = "\n\nSources:\n" + "\n".join(source_lines)
    return answer + sources_block