import json
import logging
import os
import re
from pathlib import Path

from dotenv import load_dotenv
from groq import Groq

from app.services.vector_service import filter_relevant_chunks, search_chunks

load_dotenv()

logger = logging.getLogger(__name__)

api_key = os.getenv("GROQ_API_KEY")
client = Groq(api_key=api_key)

DEFAULT_MODEL = "openai/gpt-oss-20b"
MAX_DISTANCE_THRESHOLD = 1.30
RESOLVED_KNOWLEDGE_PATH = Path("data/resolved_knowledge.json")
ESCALATIONS_PATH = Path("data/escalations.json")
INTENT_MATCH_THRESHOLD = 0.65


def generate_answer(prompt: str, temperature: float = 0.2) -> str:
    try:
        response = client.chat.completions.create(
            model=DEFAULT_MODEL,
            temperature=temperature,
            messages=[{"role": "user", "content": prompt}],
        )
        return response.choices[0].message.content or ""
    except Exception:
        logger.exception("Groq generation failed for model %s", DEFAULT_MODEL)
        raise


def compute_confidence(relevant_chunks: list[dict]) -> float:
    if not relevant_chunks:
        return 0.0

    best_distance = min(chunk.get("distance", MAX_DISTANCE_THRESHOLD) for chunk in relevant_chunks)
    score = max(0.0, min(1.0, 1.0 - (best_distance / MAX_DISTANCE_THRESHOLD)))
    return round(score, 3)


def _text_features(text: str) -> set[str]:
    words = [w for w in re.findall(r"[a-z0-9]+", (text or "").lower()) if len(w) > 1]
    features = set(words)
    features.update(f"{words[i]}_{words[i+1]}" for i in range(len(words) - 1))
    return features


def _load_resolved_knowledge() -> list[dict]:
    entries: list[dict] = []
    seen_ids: set[str] = set()

    if RESOLVED_KNOWLEDGE_PATH.exists():
        try:
            data = json.loads(RESOLVED_KNOWLEDGE_PATH.read_text(encoding="utf-8"))
            if isinstance(data, list):
                for item in data:
                    if item.get("stale"):
                        continue
                    tid = item.get("ticket_id")
                    answer = (item.get("answer") or "").strip()
                    if tid and answer and tid not in seen_ids:
                        seen_ids.add(tid)
                        entries.append(item)
        except Exception:
            logger.exception("Failed to read %s", RESOLVED_KNOWLEDGE_PATH)

    if ESCALATIONS_PATH.exists():
        try:
            tickets = json.loads(ESCALATIONS_PATH.read_text(encoding="utf-8"))
            if isinstance(tickets, list):
                for ticket in tickets:
                    tid = ticket.get("ticket_id")
                    note = (ticket.get("resolution_note") or "").strip()
                    if ticket.get("status") == "resolved" and note and tid and tid not in seen_ids:
                        seen_ids.add(tid)
                        entries.append(
                            {
                                "ticket_id": tid,
                                "question": ticket.get("question", ""),
                                "answer": note,
                                "resolved_at": ticket.get("resolved_at"),
                                "source_label": f"Previous Response ({tid})",
                            }
                        )
        except Exception:
            logger.exception("Failed to read %s", ESCALATIONS_PATH)

    return entries


def _candidate_resolved_entries(question: str, limit: int = 6) -> list[dict]:
    entries = _load_resolved_knowledge()
    if not entries:
        return []

    q_feats = _text_features(question)
    if not q_feats:
        return entries[-limit:]

    scored: list[tuple[float, dict]] = []
    for entry in entries:
        p_feats = _text_features(entry.get("question", ""))
        if not p_feats:
            continue
        union = q_feats | p_feats
        overlap = len(q_feats & p_feats) / len(union) if union else 0.0
        scored.append((overlap, entry))

    scored.sort(key=lambda item: item[0], reverse=True)
    top = [entry for _, entry in scored[:limit]]
    return top or entries[-limit:]


def match_and_generate_from_previous(question: str) -> dict | None:
    candidates = _candidate_resolved_entries(question, limit=6)
    if not candidates:
        return None

    by_id = {c["ticket_id"]: c for c in candidates if c.get("ticket_id")}
    blocks = []
    for c in candidates:
        blocks.append(
            f"[TICKET {c['ticket_id']}]\n"
            f"Previous Question: {c.get('question', '')}\n"
            f"Resolved Answer: {c.get('answer', '')}"
        )

    prompt = f"""
You are an intent-matching and response-generation assistant.

Analyze the user's current question and determine whether its core intent matches any previously resolved escalation ticket below (even if worded differently, paraphrased, or in a different tense).

Rules:
- Only match if the intent is genuinely the same policy/topic and the previous answer can directly address it.
- Do NOT invent new facts beyond the matched ticket's Resolved Answer.
- Rewrite the answer in a neutral, clear, professional policy tone (strip any slang, raw email formatting, or informal phrasing).
- If no ticket matches, return:
  MATCH: NONE
  CONFIDENCE: 0.0

Return format:
MATCH: <TICKET_ID or NONE>
CONFIDENCE: <0.0 to 1.0>
ANSWER: <concise, professional response grounded in the matched Resolved Answer>

PREVIOUS RESOLVED TICKETS:
{chr(10).join(blocks)}

CURRENT QUESTION:
{question}
"""

    try:
        raw = generate_answer(prompt, temperature=0.1)
    except Exception:
        logger.warning("Intent reuse skipped due to LLM error for question: %s", question)
        return None

    match_id = "NONE"
    match_conf = 0.0
    generated_answer = ""

    m_match = re.search(r"MATCH:\s*(ESC-[A-Z0-9]+|NONE)", raw, re.IGNORECASE)
    if m_match:
        match_id = m_match.group(1).upper()

    m_conf = re.search(r"CONFIDENCE:\s*([0-9]*\.?[0-9]+)", raw, re.IGNORECASE)
    if m_conf:
        try:
            match_conf = max(0.0, min(1.0, float(m_conf.group(1))))
        except ValueError:
            logger.warning("Invalid confidence value in intent match output: %s", m_conf.group(1))
            match_conf = 0.0

    if "ANSWER:" in raw:
        generated_answer = raw.split("ANSWER:", 1)[1].strip()

    if match_id == "NONE" or match_id not in by_id or match_conf < INTENT_MATCH_THRESHOLD:
        return None

    source_entry = by_id[match_id]
    final_answer = generated_answer or source_entry["answer"]

    return {
        "answer": f"{final_answer}\n\n(From previous response: {match_id})",
        "sources": [
            {
                "source": f"Previous Response ({match_id})",
                "page": None,
                "ticket_id": match_id,
                "from_previous_response": True,
                "resolved_at": source_entry.get("resolved_at"),
            }
        ],
        "status": "answered_from_previous_response",
        "confidence": round(match_conf, 3),
        "needs_human_review": False,
        "escalation_reason": None,
        "escalation_ticket_id": match_id,
    }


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
        else:
            answer = answer_part.strip()

    if "SOURCES:" in response:
        sources_part = response.split("SOURCES:", 1)[1].strip()
        if sources_part.upper().startswith("NONE"):
            no_info_from_llm = True
        else:
            seen_numbers = set()
            for num_str in re.findall(r"\d+", sources_part):
                num = int(num_str)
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
        prev_result = match_and_generate_from_previous(question)
        if prev_result:
            return prev_result

        return {
            "answer": "No sufficiently relevant information was found in the available company documents.",
            "sources": [],
            "status": "needs_human_review",
            "confidence": 0.0,
            "needs_human_review": True,
            "escalation_reason": "no_relevant_chunks_above_threshold",
            "escalation_ticket_id": None,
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
        prev_result = match_and_generate_from_previous(question)
        if prev_result:
            return prev_result

        return {
            "answer": "The available company documents do not contain enough grounded information to answer this question.",
            "sources": [],
            "status": "needs_human_review",
            "confidence": confidence,
            "needs_human_review": True,
            "escalation_reason": "insufficient_context_or_missing_sources",
            "escalation_ticket_id": None,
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