import os

from dotenv import load_dotenv
from groq import Groq

from app.services.vector_service import (
    search_chunks,
    filter_relevant_chunks
)


load_dotenv()

api_key = os.getenv("GROQ_API_KEY")

client = Groq(api_key=api_key)


def generate_answer(prompt):

    response = client.chat.completions.create(
        model="openai/gpt-oss-20b",
        messages=[
            {
                "role": "user",
                "content": prompt
            }
        ]
    )

    return response.choices[0].message.content


def build_context(question):

    results = search_chunks(question)

    relevant_chunks = filter_relevant_chunks(results)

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


def parse_llm_response(response, relevant_chunks):

    answer = response.strip()
    used_source_numbers = []

    if "ANSWER:" in response:
        answer_part = response.split("ANSWER:", 1)[1]

        if "SOURCES:" in answer_part:
            answer = answer_part.split("SOURCES:", 1)[0].strip()

    if "SOURCES:" in response:

        sources_part = response.split("SOURCES:", 1)[1].strip()

        if sources_part.upper() != "NONE":

            for item in sources_part.split(","):

                item = item.strip()

                if item.isdigit():
                    used_source_numbers.append(int(item))

    sources = []
    seen_sources = set()

    for source_number in used_source_numbers:

        index = source_number - 1

        if 0 <= index < len(relevant_chunks):

            chunk = relevant_chunks[index]

            source_key = (
                chunk["metadata"]["source"],
                chunk["metadata"]["page"]
            )

            if source_key not in seen_sources:

                sources.append({
                    "source": chunk["metadata"]["source"],
                    "page": chunk["metadata"]["page"]
                })

                seen_sources.add(source_key)

    return answer, sources


def answer_question(question):

    context, relevant_chunks = build_context(question)

    if context is None:
        return {
            "answer": "No sufficiently relevant information was found in the available company documents.",
            "sources": []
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

    answer, sources = parse_llm_response(
        response,
        relevant_chunks
    )

    return {
        "answer": answer,
        "sources": sources
    }