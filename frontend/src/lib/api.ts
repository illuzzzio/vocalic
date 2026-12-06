export type VoiceProfile = {
  id: string;
  display_name: string;
  provider_voice_id: string;
  mode: "library" | "clone";
  language: string;
  consent_attested: boolean;
};

export type Agent = {
  id: string;
  name: string;
  system_prompt: string;
  voice_profile_id: string;
  greeting: string;
  is_active: boolean;
  voice_profile: VoiceProfile;
};

export type KnowledgeDocument = {
  id: string;
  filename: string;
  extraction_method: string;
  size_bytes: number;
  created_at: string;
};

export type LibraryVoice = { id: string; name: string; language: string; accent: string };

export class ApiError extends Error {
  constructor(message: string, public readonly status: number) {
    super(message);
  }
}

export class VocalicApi {
  constructor(private readonly getToken: () => Promise<string | null>) {}

  private async request<T>(path: string, init: RequestInit = {}): Promise<T> {
    const token = await this.getToken();
    const isForm = init.body instanceof FormData;
    const response = await fetch(`${import.meta.env.VITE_API_BASE_URL ?? "http://localhost:8000"}${path}`, {
      ...init,
      headers: {
        ...(isForm ? {} : { "Content-Type": "application/json" }),
        ...(token ? { Authorization: `Bearer ${token}` } : {}),
        ...init.headers
      }
    });
    if (!response.ok) {
      const body = await response.json().catch(() => ({}));
      throw new ApiError(body.detail ?? "The request failed.", response.status);
    }
    if (response.status === 204) return undefined as T;
    return response.json() as Promise<T>;
  }

  libraryVoices() { return this.request<LibraryVoice[]>("/api/voices/library"); }
  voices() { return this.request<VoiceProfile[]>("/api/voices"); }
  agents() { return this.request<Agent[]>("/api/agents"); }
  createVoice(payload: Omit<VoiceProfile, "id">) { return this.request<VoiceProfile>("/api/voices", { method: "POST", body: JSON.stringify(payload) }); }
  createAgent(payload: { name: string; system_prompt: string; voice_profile_id: string; greeting: string }) {
    return this.request<Agent>("/api/agents", { method: "POST", body: JSON.stringify(payload) });
  }
  updateAgent(id: string, payload: Partial<Pick<Agent, "name" | "system_prompt" | "voice_profile_id" | "greeting" | "is_active">>) {
    return this.request<Agent>(`/api/agents/${id}`, { method: "PATCH", body: JSON.stringify(payload) });
  }
  deleteAgent(id: string) { return this.request<void>(`/api/agents/${id}`, { method: "DELETE" }); }
  knowledge(agentId: string) { return this.request<KnowledgeDocument[]>(`/api/agents/${agentId}/knowledge`); }
  deleteKnowledge(agentId: string, documentId: string) {
    return this.request<void>(`/api/agents/${agentId}/knowledge/${documentId}`, { method: "DELETE" });
  }
  realtimeToken(agentId: string, signal?: AbortSignal) { return this.request<{ token: string }>(`/api/agents/${agentId}/realtime-token`, { method: "POST", signal }); }
  uploadKnowledge(agentId: string, file: File) {
    const body = new FormData(); body.append("agent_id", agentId); body.append("file", file);
    return this.request<KnowledgeDocument>("/api/knowledge/upload", { method: "POST", body });
  }
  reply(agentId: string, message: string, history: { role: string; content: string }[], signal?: AbortSignal) {
    return this.request<{ reply: string; sources: string[] }>(`/api/agents/${agentId}/reply`, { method: "POST", body: JSON.stringify({ message, history }), signal });
  }
  async conversationStream(agentId: string, message: string, history: { role: string; content: string }[], signal?: AbortSignal) {
    const token = await this.getToken();
    const response = await fetch(`${import.meta.env.VITE_API_BASE_URL ?? "http://localhost:8000"}/api/agents/${agentId}/conversation-stream`, {
      method: "POST",
      headers: { "Content-Type": "application/json", ...(token ? { Authorization: `Bearer ${token}` } : {}) },
      body: JSON.stringify({ message, history }),
      signal
    });
    if (!response.ok) {
      const body = await response.json().catch(() => ({}));
      throw new ApiError(body.detail ?? "Could not start the conversation.", response.status);
    }
    if (!response.body) throw new ApiError("The conversation stream is unavailable.", response.status);
    return response;
  }
  async speak(agentId: string, message: string, signal?: AbortSignal) {
    const token = await this.getToken();
    const response = await fetch(`${import.meta.env.VITE_API_BASE_URL ?? "http://localhost:8000"}/api/agents/${agentId}/speak`, {
      method: "POST", headers: { "Content-Type": "application/json", ...(token ? { Authorization: `Bearer ${token}` } : {}) }, body: JSON.stringify({ message }), signal
    });
    if (!response.ok) throw new ApiError("Could not generate speech.", response.status);
    return URL.createObjectURL(await response.blob());
  }
  phoneConnection(agentId: string) { return this.request<{ voice_webhook_url: string; instructions: string }>(`/api/agents/${agentId}/phone-connection`); }
  configurePhone(agentId: string, phone_number_sid: string) {
    return this.request<{ message: string; voice_webhook_url: string }>(`/api/agents/${agentId}/phone-connection`, { method: "PUT", body: JSON.stringify({ phone_number_sid }) });
  }
}
