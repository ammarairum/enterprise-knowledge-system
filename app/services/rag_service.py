import os

from dotenv import load_dotenv
from groq import Groq

from app.services.escalation_service import create_escalation_ticket
from app.services.vector_service import filter_relevant_chunks, search_chunks

load_dotenv()

api_key = os.getenv("GROQ_API_KEY")
client = Groq(api_key=api_key)

DEFAULT_MODEL = "openai/gpt-oss-20b"
MAX_DISTANCE_THRESHOLD = 1.30


def generate_answer(prompt: str) -> str:
    response = client.chat.completions.create(
        model=DEFAULT_MODEL,
        messages=[{"role": "user", "content": prompt}],
    )
    return response.choices[0].message.content


def compute_confidence(relevant_chunks: list[dict]) -> float:
    if not relevant_chunks:
        return 0.0

    best_distance = min(chunk.get("distance", MAX_DISTANCE_THRESHOLD) for chunk in relevant_chunks)
    score = max(0.0, min(1.0, 1.0 - (best_distance / MAX_DISTANCE_THRESHOLD)))
    return round(score, 3)


def build_context(question: str):
    results = search_chunks(question)
    relevant_chunks = filter_relevant_chunks(results, max_distance=MAX_DISTANCE_THRESHOLD)

    if not relevant_chunks:
        return None, []

    context_parts = []
    for index, chunk in enumerate(relevant_chunks, start=1):
        context_parts.append(
            f"""[SOURCE {index}]
Document: {chunk["metadata"]["source"]}
Page: {chunk["metadata"]["page"]}
Text:
{chunk["text"]}"""
        )

    context = "\n\n".join(context_parts)
    return context, relevant_chunks


def parse_llm_response(response: str, relevant_chunks: list[dict]):
    answer = response.strip()
    used_source_numbers = []
    no_info_from_llm = False

    if "ANSWER:" in response:
        answer_part = response.split("ANSWER:", 1)[1]
        if "SOURCES:" in answer_part:
            answer = answer_part.split("SOURCES:", 1)[0].strip()

    if "SOURCES:" in response:
        sources_part = response.split("SOURCES:", 1)[1].strip()

        if sources_part.upper() == "NONE":
            no_info_from_llm = True
        else:
            seen_numbers = set()
            for item in sources_part.split(","):
                item = item.strip()
                if item.isdigit():
                    num = int(item)
                    if num not in seen_numbers:
                        seen_numbers.add(num)
                        used_source_numbers.append(num)

    sources = []
    seen_sources = set()

    for source_number in used_source_numbers:
        index = source_number - 1
        if 0 <= index < len(relevant_chunks):
            chunk = relevant_chunks[index]
            source_key = (chunk["metadata"]["source"], chunk["metadata"]["page"])
            if source_key not in seen_sources:
                sources.append(
                    {
                        "source": chunk["metadata"]["source"],
                        "page": chunk["metadata"]["page"],
                    }
                )
                seen_sources.add(source_key)

    return answer, sources, no_info_from_llm


def answer_question(question: str) -> dict:
    context, relevant_chunks = build_context(question)
    confidence = compute_confidence(relevant_chunks)

    if context is None:
        ticket = create_escalation_ticket(
            question=question,
            reason="no_relevant_chunks_above_threshold",
            confidence=0.0,
            candidate_sources=[],
        )
        return {
            "answer": "No sufficiently relevant information was found in the available company documents.",
            "sources": [],
            "status": "needs_human_review",
            "confidence": 0.0,
            "needs_human_review": True,
            "escalation_reason": "no_relevant_chunks_above_threshold",
            "escalation_ticket_id": ticket["ticket_id"],
        }

    prompt = f"""
You are an assistant for company policy questions.

Answer the user's question using ONLY the context provided below.

Each context block has a source number such as [SOURCE 1].

Return your response in exactly this format:

ANSWER: <your answer>
SOURCES: <comma-separated source numbers used to support the answer>

Only include a source number if that source directly supports the answer.

If the context does not contain enough information to answer the question, return:

ANSWER: The available company policy does not contain enough information to answer this question.
SOURCES: NONE

Do not invent company policies or facts.

CONTEXT:
{context}

QUESTION:
{question}
"""

    response = generate_answer(prompt)
    answer, sources, no_info_from_llm = parse_llm_response(response, relevant_chunks)

    if no_info_from_llm or not sources:
        candidate_sources = [
            {
                "source": chunk["metadata"]["source"],
                "page": chunk["metadata"]["page"],
                "distance": chunk.get("distance"),
            }
            for chunk in relevant_chunks
        ]
        ticket = create_escalation_ticket(
            question=question,
            reason="insufficient_context_or_missing_sources",
            confidence=confidence,
            candidate_sources=candidate_sources,
        )
        return {
            "answer": "The available company documents do not contain enough grounded information to answer this question.",
            "sources": [],
            "status": "needs_human_review",
            "confidence": confidence,
            "needs_human_review": True,
            "escalation_reason": "insufficient_context_or_missing_sources",
            "escalation_ticket_id": ticket["ticket_id"],
        }

    return {
        "answer": answer,
        "sources": sources,
        "status": "answered",
        "confidence": confidence,
        "needs_human_review": False,
        "escalation_reason": None,
        "escalation_ticket_id": None,
    }