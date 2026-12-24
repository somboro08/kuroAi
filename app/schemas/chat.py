from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, Field, field_validator, model_validator


class ChatMessage(BaseModel):
    role: Literal["system", "user", "assistant", "tool"]
    content: str | None = None
    name: str | None = Field(default=None, max_length=128)
    tool_call_id: str | None = Field(default=None, max_length=128)
    tool_calls: list[dict[str, Any]] | None = None

    @model_validator(mode="after")
    def validate_role_payload(self):
        if self.role in {"system", "user"} and not self.content:
            raise ValueError("system and user messages require content")
        if self.role == "tool" and not self.tool_call_id:
            raise ValueError("tool messages require tool_call_id")
        return self


class ChatCompletionRequest(BaseModel):
    model: str = Field(min_length=1, max_length=100)
    messages: list[ChatMessage] = Field(min_length=1)
    project_id: UUID | None = None
    temperature: float | None = Field(default=None, ge=0, le=2)
    max_tokens: int | None = Field(default=None, gt=0)
    stream: bool = False
    tools: list[dict[str, Any]] | None = Field(default=None, max_length=32)
    tool_choice: str | dict[str, Any] | None = None
    agent_task_id: UUID | None = None
    cache: bool = False

    @field_validator("tools")
    @classmethod
    def validate_tools(cls, tools: list[dict[str, Any]] | None):
        if tools is None:
            return tools
        names: set[str] = set()
        for tool in tools:
            function = tool.get("function") if tool.get("type") == "function" else None
            name = function.get("name") if isinstance(function, dict) else None
            if not isinstance(name, str) or not name or len(name) > 64:
                raise ValueError("Each tool must define a function name of 1 to 64 characters")
            if name in names:
                raise ValueError("Tool function names must be unique")
            names.add(name)
            if not isinstance(function.get("parameters"), dict):
                raise ValueError("Each tool function must define a JSON Schema parameters object")
        return tools

    @model_validator(mode="after")
    def validate_tool_choice(self):
        if self.tool_choice is not None and not self.tools:
            raise ValueError("tool_choice requires tools")
        return self


class ChatChoice(BaseModel):
    index: int
    message: ChatMessage
    finish_reason: str | None


class ChatUsage(BaseModel):
    prompt_tokens: int = 0
    completion_tokens: int = 0
    total_tokens: int = 0


class ChatCompletionResponse(BaseModel):
    id: str
    object: Literal["chat.completion"] = "chat.completion"
    created: int
    model: str
    choices: list[ChatChoice]
    usage: ChatUsage
