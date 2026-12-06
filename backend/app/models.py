from __future__ import annotations

import uuid
from datetime import datetime
from typing import Optional

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, JSON, String, Text, UniqueConstraint, func
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


class Base(DeclarativeBase):
    pass


class Timestamped:
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )


class VoiceProfile(Timestamped, Base):
    __tablename__ = "voice_profiles"
    __table_args__ = (UniqueConstraint("owner_id", "provider_voice_id", name="uq_voice_owner_provider_id"),)

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    owner_id: Mapped[str] = mapped_column(String(128), index=True, nullable=False)
    display_name: Mapped[str] = mapped_column(String(120), nullable=False)
    provider: Mapped[str] = mapped_column(String(32), default="assemblyai", nullable=False)
    provider_voice_id: Mapped[str] = mapped_column(String(255), nullable=False)
    mode: Mapped[str] = mapped_column(String(16), nullable=False)  # library | clone
    language: Mapped[str] = mapped_column(String(24), default="english", nullable=False)
    consent_attested: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    agents: Mapped[list["Agent"]] = relationship(back_populates="voice_profile")


class Agent(Timestamped, Base):
    __tablename__ = "agents"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    owner_id: Mapped[str] = mapped_column(String(128), index=True, nullable=False)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    system_prompt: Mapped[str] = mapped_column(Text, nullable=False)
    voice_profile_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("voice_profiles.id", ondelete="RESTRICT"), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    greeting: Mapped[str] = mapped_column(String(500), default="Thanks for calling. How can I help today?", nullable=False)

    voice_profile: Mapped[VoiceProfile] = relationship(back_populates="agents", lazy="selectin")
    knowledge_documents: Mapped[list["KnowledgeDocument"]] = relationship(
        back_populates="agent", cascade="all, delete-orphan"
    )
    calls: Mapped[list["CallSession"]] = relationship(back_populates="agent", cascade="all, delete-orphan")


class KnowledgeDocument(Timestamped, Base):
    __tablename__ = "knowledge_documents"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    owner_id: Mapped[str] = mapped_column(String(128), index=True, nullable=False)
    agent_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("agents.id", ondelete="CASCADE"), index=True, nullable=False)
    filename: Mapped[str] = mapped_column(String(255), nullable=False)
    mime_type: Mapped[Optional[str]] = mapped_column(String(120), nullable=True)
    size_bytes: Mapped[int] = mapped_column(Integer, nullable=False)
    extraction_method: Mapped[str] = mapped_column(String(32), nullable=False)
    status: Mapped[str] = mapped_column(String(24), default="ready", nullable=False)
    extracted_text: Mapped[str] = mapped_column(Text, nullable=False)

    agent: Mapped[Agent] = relationship(back_populates="knowledge_documents")
    chunks: Mapped[list["KnowledgeChunk"]] = relationship(back_populates="document", cascade="all, delete-orphan")


class KnowledgeChunk(Base):
    __tablename__ = "knowledge_chunks"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    document_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("knowledge_documents.id", ondelete="CASCADE"), index=True)
    ordinal: Mapped[int] = mapped_column(Integer, nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)

    document: Mapped[KnowledgeDocument] = relationship(back_populates="chunks")


class CallSession(Timestamped, Base):
    __tablename__ = "call_sessions"
    __table_args__ = (UniqueConstraint("twilio_call_sid", name="uq_twilio_call_sid"),)

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    agent_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("agents.id", ondelete="CASCADE"), index=True, nullable=False)
    twilio_call_sid: Mapped[str] = mapped_column(String(64), nullable=False)
    from_number: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    to_number: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    status: Mapped[str] = mapped_column(String(32), default="initiated", nullable=False)
    transcript: Mapped[list[dict]] = mapped_column(JSON, default=list, nullable=False)

    agent: Mapped[Agent] = relationship(back_populates="calls")
