from pydantic import BaseModel, Field, field_validator


class SearchQuery(BaseModel):
    query: str


class QuestionRequest(BaseModel):
    question: str = Field(
        ...,
        min_length=1,
        max_length=500
    )

    @field_validator("question")
    @classmethod
    def validate_question(cls, value):
        value = value.strip()

        if not value:
            raise ValueError("Question cannot be empty.")

        return value


class SourceInfo(BaseModel):
    source: str
    page: int


class QuestionResponse(BaseModel):
    question: str
    answer: str
    sources: list[SourceInfo]