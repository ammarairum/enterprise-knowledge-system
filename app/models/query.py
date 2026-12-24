from pydantic import BaseModel, Field, field_validator


class SearchQuery(BaseModel):
    query: str


class QuestionRequest(BaseModel):
    question: str = Field(..., min_length=1, max_length=500)

    @field_validator("question")
    @classmethod
    def validate_question(cls, value):
        value = value.strip()

        if not value:
            raise ValueError("Question cannot be empty.")

        return value


class SourceInfo(BaseModel):
    source: str
    page: int | None = None
    ticket_id: str | None = None
    from_previous_response: bool | None = None
    resolved_at: str | None = None


class QuestionResponse(BaseModel):
    question: str
    answer: str
    sources: list[SourceInfo]
    status: str = "answered"
    confidence: float = 0.0
    needs_human_review: bool = False
    escalation_reason: str | None = None
    escalation_ticket_id: str | None = None