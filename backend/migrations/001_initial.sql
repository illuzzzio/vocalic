-- Apply with the direct (non-pooler) Neon URL:
-- psql "$DATABASE_URL_UNPOOLED" -f backend/migrations/001_initial.sql

CREATE TABLE IF NOT EXISTS voice_profiles (
  id UUID PRIMARY KEY,
  owner_id VARCHAR(128) NOT NULL,
  display_name VARCHAR(120) NOT NULL,
  provider VARCHAR(32) NOT NULL DEFAULT 'assemblyai',
  provider_voice_id VARCHAR(255) NOT NULL,
  mode VARCHAR(16) NOT NULL,
  language VARCHAR(24) NOT NULL DEFAULT 'english',
  consent_attested BOOLEAN NOT NULL DEFAULT FALSE,
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  CONSTRAINT uq_voice_owner_provider_id UNIQUE (owner_id, provider_voice_id)
);
CREATE INDEX IF NOT EXISTS ix_voice_profiles_owner_id ON voice_profiles(owner_id);

CREATE TABLE IF NOT EXISTS agents (
  id UUID PRIMARY KEY,
  owner_id VARCHAR(128) NOT NULL,
  name VARCHAR(120) NOT NULL,
  system_prompt TEXT NOT NULL,
  voice_profile_id UUID NOT NULL REFERENCES voice_profiles(id) ON DELETE RESTRICT,
  is_active BOOLEAN NOT NULL DEFAULT TRUE,
  greeting VARCHAR(500) NOT NULL,
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS ix_agents_owner_id ON agents(owner_id);

CREATE TABLE IF NOT EXISTS knowledge_documents (
  id UUID PRIMARY KEY,
  owner_id VARCHAR(128) NOT NULL,
  agent_id UUID NOT NULL REFERENCES agents(id) ON DELETE CASCADE,
  filename VARCHAR(255) NOT NULL,
  mime_type VARCHAR(120),
  size_bytes INTEGER NOT NULL,
  extraction_method VARCHAR(32) NOT NULL,
  status VARCHAR(24) NOT NULL DEFAULT 'ready',
  extracted_text TEXT NOT NULL,
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS ix_knowledge_documents_owner_id ON knowledge_documents(owner_id);
CREATE INDEX IF NOT EXISTS ix_knowledge_documents_agent_id ON knowledge_documents(agent_id);

CREATE TABLE IF NOT EXISTS knowledge_chunks (
  id UUID PRIMARY KEY,
  document_id UUID NOT NULL REFERENCES knowledge_documents(id) ON DELETE CASCADE,
  ordinal INTEGER NOT NULL,
  content TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_knowledge_chunks_document_id ON knowledge_chunks(document_id);

CREATE TABLE IF NOT EXISTS call_sessions (
  id UUID PRIMARY KEY,
  agent_id UUID NOT NULL REFERENCES agents(id) ON DELETE CASCADE,
  twilio_call_sid VARCHAR(64) NOT NULL,
  from_number VARCHAR(64),
  to_number VARCHAR(64),
  status VARCHAR(32) NOT NULL DEFAULT 'initiated',
  transcript JSONB NOT NULL DEFAULT '[]'::jsonb,
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  CONSTRAINT uq_twilio_call_sid UNIQUE (twilio_call_sid)
);
CREATE INDEX IF NOT EXISTS ix_call_sessions_agent_id ON call_sessions(agent_id);
