from typing import Any, Dict, Literal, Optional

from pydantic import BaseModel, Field, field_validator


class AttemptSaveRequest(BaseModel):
    answers: Dict[str, Any] = Field(default_factory=dict)

    @field_validator("answers")
    @classmethod
    def validate_answers(cls, answers):
        if len(answers) > 120:
            raise ValueError("Too many answer fields.")
        for key, value in answers.items():
            if not key or len(key) > 180 or not isinstance(value, (str, int, float, bool)):
                raise ValueError("Answers must have a valid field ID and simple value.")
            if len(str(value)) > 5000:
                raise ValueError("An answer is too long.")
        return answers


class GenerateMockTestRequest(BaseModel):
    level: Literal["A1", "A2", "B1"]
    theme: Optional[str] = Field(default=None, max_length=120)


class CreateMockTestRequest(BaseModel):
    level: Literal["A1", "A2", "B1"]
    title: str = Field(min_length=4, max_length=120)
    modules: Dict[str, Any]


class UpdateMockTestRequest(BaseModel):
    title: Optional[str] = Field(default=None, min_length=4, max_length=120)
    theme: Optional[str] = Field(default=None, max_length=120)
    modules: Optional[Dict[str, Any]] = None
