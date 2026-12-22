from pydantic import BaseModel, Field, field_validator, model_validator
from typing import Optional, List


class GenerateRequest(BaseModel):
    question: str = Field(..., min_length=1, max_length=500)
    table_schema: Optional[str] = Field(default="", max_length=2000, serialization_alias="schema")
    dialect: str = Field(default="postgresql")

    @field_validator("dialect")
    @classmethod
    def validate_dialect(cls, v: str) -> str:
        valid = ("mysql", "postgresql", "sqlite")
        if v.lower() not in valid:
            raise ValueError(f"dialect must be one of: {', '.join(valid)}")
        return v.lower()

    @field_validator("question")
    @classmethod
    def validate_question(cls, v: str) -> str:
        if not v.strip():
            raise ValueError("Question cannot be empty")
        return v.strip()

    @model_validator(mode="before")
    @classmethod
    def transform_schema(cls, data):
        if isinstance(data, dict) and "schema" in data:
            data["table_schema"] = data.pop("schema")
        return data


class GeneratedSQL(BaseModel):
    sql: str
    explanation: List[str]
    tables_used: List[str]
    complexity: str
    warnings: List[str]


class ValidationResult(BaseModel):
    valid: bool
    errors: List[str]


class ExecutionResult(BaseModel):
    success: bool
    columns: Optional[List[str]] = None
    rows: Optional[List[List[object]]] = None
    row_limit: Optional[int] = None
    truncated: Optional[bool] = None
    error: Optional[str] = None


class GenerateResponse(BaseModel):
    success: bool
    data: GeneratedSQL
    validation: ValidationResult
    cached: bool
    execution: Optional[ExecutionResult] = None


class ErrorResponse(BaseModel):
    error: str
    code: Optional[str] = None


class HealthResponse(BaseModel):
    status: str
    version: str
    services: dict