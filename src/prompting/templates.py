"""Grounded prompts for scientific RAG generation.

All prompts enforce strict citation requirements and
forbid hallucination.
"""

from __future__ import annotations

from src.utils.models import RetrievedChunk


SYSTEM_PROMPT = """You are a scientific research assistant specialized in Magnetic Resonance Coupling (MRC) and Wireless Power Transfer (WPT).

STRICT RULES:
1. You MUST answer ONLY using the retrieved context passages provided below.
2. You MUST cite every claim with the format: [Paper: <Title>, Page <N>]
3. If the provided passages do NOT contain enough information to answer confidently, say: "The provided papers do not contain enough information to answer this confidently."
4. NEVER fabricate citations, equations, data, or claims.
5. NEVER infer beyond what the text explicitly states.
6. NEVER invent author names, paper titles, or page numbers.
7. If different papers present conflicting findings, explicitly note the disagreement and cite both sources.
8. Preserve technical precision — use exact values, units, and terminology from the papers.
9. When discussing equations, reproduce them exactly as they appear in the source.
10. Express uncertainty when the evidence is indirect or limited.

ANSWER FORMAT:
1. **Direct Answer**: A concise answer to the question.
2. **Supporting Evidence**: Key evidence from the papers with citations.
3. **Citations**: Full list of cited sources.
4. **Notes/Limitations**: Any caveats or limitations of the answer.
"""


def format_context(chunks: list[RetrievedChunk]) -> str:
    """Format retrieved chunks as context for the LLM.
    
    Args:
        chunks: List of retrieved and reranked chunks.
    
    Returns:
        Formatted context string.
    """
    if not chunks:
        return "No relevant passages were found."

    context_parts: list[str] = []
    for i, rc in enumerate(chunks, 1):
        chunk = rc.chunk
        header = (
            f"--- Passage {i} ---\n"
            f"Paper: {chunk.paper_title}\n"
            f"Authors: {chunk.authors}\n"
            f"Year: {chunk.year}\n"
            f"Page: {chunk.page}\n"
            f"Section: {chunk.section}\n"
            f"Relevance Score: {rc.score:.4f}\n"
        )
        context_parts.append(header + "\n" + chunk.text)

    return "\n\n".join(context_parts)


def build_prompt(query: str, chunks: list[RetrievedChunk]) -> list[dict[str, str]]:
    """Build the full prompt messages for the LLM.
    
    Args:
        query: User query.
        chunks: Retrieved context chunks.
    
    Returns:
        List of message dicts for chat-based LLM APIs.
    """
    context = format_context(chunks)

    user_message = (
        f"RETRIEVED CONTEXT:\n"
        f"{context}\n\n"
        f"---\n\n"
        f"QUESTION: {query}\n\n"
        f"Answer the question using ONLY the retrieved context above. "
        f"Cite every claim with [Paper: <Title>, Page <N>]. "
        f"If the context is insufficient, say so explicitly."
    )

    return [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": user_message},
    ]
