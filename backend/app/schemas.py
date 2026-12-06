from __future__ import annotations

from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class VoiceProfileCreate(BaseModel):
    display_name: str = Field(min_length=2, max_length=120)
    provider_voice_id: str = Field(min_length=2, max_length=255)
    mode: Literal["library", "clone"]
    language: str = Field(default="english", max_length=24)
    consent_attested: bool = False


class VoiceProfileRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    display_name: str
    provider: str
    provider_voice_id: str
    mode: str
    language: str
    consent_attested: bool
    created_at: datetime


class AgentCreate(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    system_prompt: str = Field(min_length=10, max_length=12000)
    voice_profile_id: UUID
    greeting: str = Field(default="Thanks for calling. How can I help today?", max_length=500)


class AgentUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=120)
    system_prompt: str | None = Field(default=None, min_length=10, max_length=12000)
    voice_profile_id: UUID | None = None
    greeting: str | None = Field(default=None, max_length=500)
    is_active: bool | None = None


class AgentRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    name: str
    system_prompt: str
    voice_profile_id: UUID
    is_active: bool
    greeting: str
    created_at: datetime
    voice_profile: VoiceProfileRead


class KnowledgeDocumentRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    agent_id: UUID
    filename: str
    mime_type: str | None
    size_bytes: int
    extraction_method: str
    status: str
    created_at: datetime


class ChatTurn(BaseModel):
    message: str = Field(min_length=1, max_length=12000)
    history: list[dict[str, str]] = Field(default_factory=list, max_length=12)


class AgentReply(BaseModel):
    reply: str
    sources: list[str]


class PhoneNumberConfig(BaseModel):
    phone_number_sid: str = Field(min_length=10, max_length=64)
