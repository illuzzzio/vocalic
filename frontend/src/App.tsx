import { Show, SignInButton, UserButton, useAuth } from "@clerk/react";
import { Bot, Check, ChevronRight, CircleHelp, Copy, FileUp, Headphones, LoaderCircle, Mic2, PhoneCall, Plus, Radio, Send, Sparkles, Square, Trash2, Volume2 } from "lucide-react";
import { FormEvent, useEffect, useMemo, useRef, useState } from "react";
import type * as THREE from "three";
import { Button } from "@/components/button";
import { Agent, ApiError, KnowledgeDocument, LibraryVoice, VocalicApi, VoiceProfile } from "@/lib/api";

type View = "agents" | "knowledge" | "phone";
type Message = { role: "user" | "assistant"; content: string; sources?: string[] };
type StreamMetrics = { first_token_ms: number | null; first_audio_ms: number | null; total_response_ms: number };
type VoiceSession = {
  socket: WebSocket;
  stream: MediaStream;
  context: AudioContext;
  source: MediaStreamAudioSourceNode;
  processor: AudioWorkletNode;
  mutedOutput: GainNode;
  audioReleased: boolean;
};
type PendingVoiceAttempt = {
  controller: AbortController;
  stream?: MediaStream;
  context?: AudioContext;
  socket?: WebSocket;
};
type ActiveConversationRequest = {
  controller: AbortController;
  reader?: ReadableStreamDefaultReader<Uint8Array>;
};
type PcmAudioFrame = { audio: ArrayBuffer; rms: number };
type RealtimeEvent = {
  type?: string;
  transcript?: string;
  end_of_turn?: boolean;
  turn_order?: number;
  error?: string;
};

const inputClass = "w-full rounded-xl border border-white/15 bg-black/70 px-3 py-2 text-sm text-white outline-none placeholder:text-zinc-500 transition focus:border-white/50 focus:ring-2 focus:ring-white/10";
const cardClass = "rounded-2xl border border-white/10 bg-black/60 shadow-[0_24px_70px_-38px_rgba(255,255,255,.2)] backdrop-blur-xl";
const BARGE_IN_RMS_THRESHOLD = 0.045;
const BARGE_IN_FRAME_COUNT = 2;

function Loading() { return <LoaderCircle className="size-4 animate-spin" />; }
function ErrorNote({ message }: { message: string | null }) { return message ? <p className="rounded-md border border-red-400/20 bg-red-400/10 px-3 py-2 text-sm text-red-200">{message}</p> : null; }

function releaseVoiceAudio(session: VoiceSession) {
  if (session.audioReleased) return;
  session.audioReleased = true;
  session.processor.port.onmessage = null;
  session.source.disconnect();
  session.processor.disconnect();
  session.mutedOutput.disconnect();
  session.stream.getTracks().forEach((track) => track.stop());
  if (session.context.state !== "closed") void session.context.close();
}

export default function App({ clerkMissing = false }: { clerkMissing?: boolean }) {
  if (clerkMissing) return <SetupScreen />;
  return <Show when="signed-in" fallback={<Landing />}><Dashboard /></Show>;
}

function SetupScreen() {
  return <main className="grid min-h-screen place-items-center p-6"><section className={`${cardClass} max-w-lg p-8`}><Logo /><h1 className="mt-8 text-2xl font-semibold">Connect Clerk to unlock Vocalic</h1><p className="mt-3 leading-6 text-muted-foreground">Set <code className="rounded bg-white/5 px-1.5 py-0.5 text-zinc-200">VITE_CLERK_PUBLISHABLE_KEY</code> in <code>frontend/.env</code>, then restart Vite. The dashboard will send Clerk session tokens to the FastAPI API.</p><p className="mt-5 text-sm text-zinc-200">Your secret Clerk key stays on the backend only.</p></section></main>;
}

function Landing() {
  return <main className="grid min-h-screen place-items-center p-6"><section className="max-w-xl text-center"><Logo centered /><p className="mt-8 text-sm font-medium uppercase tracking-[.2em] text-zinc-300">Always-on conversations</p><h1 className="mt-4 text-4xl font-semibold tracking-tight md:text-6xl">A voice agent that sounds like <span className="bg-gradient-to-r from-white via-zinc-300 to-zinc-500 bg-clip-text text-transparent">your business.</span></h1><p className="mx-auto mt-5 max-w-lg text-lg leading-8 text-muted-foreground">Build an AssemblyAI-powered agent, ground it in your documents, and let it answer the calls your team misses.</p><SignInButton mode="modal"><Button size="lg" className="mt-8">Enter workspace <ChevronRight className="size-4" /></Button></SignInButton></section></main>;
}

function Dashboard() {
  const { getToken } = useAuth();
  const api = useMemo(() => new VocalicApi(getToken), [getToken]);
  const [view, setView] = useState<View>("agents");
  const [voices, setVoices] = useState<VoiceProfile[]>([]);
  const [library, setLibrary] = useState<LibraryVoice[]>([]);
  const [agents, setAgents] = useState<Agent[]>([]);
  const [selectedId, setSelectedId] = useState<string>("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const selected = agents.find((agent) => agent.id === selectedId) ?? agents[0];
  const refresh = async () => {
    setLoading(true); setError(null);
    try {
      const [nextLibrary, nextVoices, nextAgents] = await Promise.all([api.libraryVoices(), api.voices(), api.agents()]);
      setLibrary(nextLibrary); setVoices(nextVoices); setAgents(nextAgents);
      setSelectedId((current) => current || nextAgents[0]?.id || "");
    } catch (err) { setError(readError(err)); } finally { setLoading(false); }
  };
  useEffect(() => { void refresh(); }, []);

  const title = view === "agents" ? "Your voice agents" : view === "knowledge" ? "Knowledge base" : "Phone connection";

  return (
    <div className="min-h-screen lg:grid lg:grid-cols-[248px_1fr]">
      <aside className="flex border-b border-white/10 bg-black/80 p-4 backdrop-blur-xl lg:min-h-screen lg:flex-col lg:border-b-0 lg:border-r">
        <Logo />
        <nav className="ml-auto flex gap-1 lg:ml-0 lg:mt-10 lg:flex-col">
          {([
            { id: "agents", label: "Agents", icon: Bot },
            { id: "knowledge", label: "Knowledge", icon: FileUp },
            { id: "phone", label: "Phone", icon: PhoneCall }
          ] as const).map(({ id, label, icon: Icon }) => (
            <button
              key={id}
              onClick={() => setView(id)}
              className={`flex items-center gap-3 rounded-xl px-3 py-2 text-sm transition ${view === id ? "bg-white/10 text-white shadow-inner shadow-white/5" : "text-muted-foreground hover:bg-white/5 hover:text-white"}`}
            >
              <Icon className="size-4" />{label}
            </button>
          ))}
        </nav>
        <div className="ml-3 lg:mt-auto lg:ml-0">
          <UserButton appearance={{ elements: { avatarBox: "size-8" } }} />
        </div>
      </aside>
      <main className="mx-auto w-full max-w-7xl p-5 md:p-8">
        <header className="mb-8 flex items-end justify-between">
          <div>
            <p className="text-sm font-medium text-zinc-300">Vocalic workspace</p>
            <h1 className="mt-1 text-2xl font-semibold">{title}</h1>
          </div>
          {loading && <Loading />}
        </header>
        <ErrorNote message={error} />
        {view === "agents" && <AgentsView api={api} voices={voices} library={library} agents={agents} selected={selected} onRefresh={refresh} onSelect={setSelectedId} onError={setError} />}
        {view === "knowledge" && <KnowledgeView api={api} selected={selected} onError={setError} onRefresh={refresh} />}
        {view === "phone" && <PhoneView api={api} selected={selected} onError={setError} />}
      </main>
    </div>
  );
}

function AgentsView({ api, voices, library, agents, selected, onRefresh, onSelect, onError }: { api: VocalicApi; voices: VoiceProfile[]; library: LibraryVoice[]; agents: Agent[]; selected?: Agent; onRefresh: () => Promise<void>; onSelect: (id: string) => void; onError: (message: string | null) => void }) {
  const [voiceId, setVoiceId] = useState(""); const [cloneId, setCloneId] = useState(""); const [creatingVoice, setCreatingVoice] = useState(false); const [creatingAgent, setCreatingAgent] = useState(false);
  const [deletingId, setDeletingId] = useState("");
  const createLibraryVoice = async (voice: LibraryVoice) => { setCreatingVoice(true); onError(null); try { await api.createVoice({ display_name: voice.name, provider_voice_id: voice.id, mode: "library", language: voice.language, consent_attested: false }); await onRefresh(); } catch (err) { onError(readError(err)); } finally { setCreatingVoice(false); } };
  const createClone = async () => { if (!cloneId.trim()) return; setCreatingVoice(true); try { await api.createVoice({ display_name: "My cloned voice", provider_voice_id: cloneId.trim(), mode: "clone", language: "english", consent_attested: true }); setCloneId(""); await onRefresh(); } catch (err) { onError(readError(err)); } finally { setCreatingVoice(false); } };
  const submitAgent = async (event: FormEvent<HTMLFormElement>) => { event.preventDefault(); const form = new FormData(event.currentTarget); const profile = voiceId || voices[0]?.id; if (!profile) { onError("Save an AssemblyAI voice profile before creating an agent."); return; } setCreatingAgent(true); try { const agent = await api.createAgent({ name: String(form.get("name")), system_prompt: String(form.get("prompt")), voice_profile_id: profile, greeting: String(form.get("greeting")) }); onSelect(agent.id); await onRefresh(); } catch (err) { onError(readError(err)); } finally { setCreatingAgent(false); } };
  const deleteAgent = async (agent: Agent) => {
    if (!window.confirm(`Permanently delete "${agent.name}" and its associated knowledge and call history?`)) return;
    setDeletingId(agent.id);
    onError(null);
    try {
      await api.deleteAgent(agent.id);
      if (selected?.id === agent.id) onSelect("");
      await onRefresh();
    } catch (err) {
      onError(readError(err));
    } finally {
      setDeletingId("");
    }
  };
  return <div className="grid gap-6 xl:grid-cols-[1fr_1.25fr]"><section className={`${cardClass} p-5`}><div className="flex items-center justify-between"><h2 className="font-medium">Agent roster</h2><span className="rounded-full bg-white/10 px-2 py-1 text-xs text-zinc-200">{agents.length} active</span></div><div className="mt-4 space-y-2">{agents.map((agent) => <div key={agent.id} className={`flex items-center gap-2 rounded-lg border p-2 transition ${selected?.id === agent.id ? "border-white/40 bg-white/10" : "border-white/5 bg-black/10 hover:border-white/20"}`}><button onClick={() => onSelect(agent.id)} className="min-w-0 flex-1 p-2 text-left"><div className="flex justify-between gap-2"><span className="truncate font-medium">{agent.name}</span><span className="shrink-0 text-xs text-zinc-200">{agent.is_active ? "Live" : "Paused"}</span></div><p className="mt-1 truncate text-sm text-muted-foreground">{agent.voice_profile.display_name} · {agent.voice_profile.mode === "clone" ? "Cloned" : "Library"} voice</p></button><Button type="button" variant="ghost" size="sm" className="shrink-0 text-red-200 hover:text-red-100" aria-label={`Delete ${agent.name}`} title={`Delete ${agent.name}`} disabled={deletingId === agent.id} onClick={() => void deleteAgent(agent)}>{deletingId === agent.id ? <Loading /> : <Trash2 className="size-4" />}</Button></div>)}{!agents.length && <p className="rounded-lg border border-dashed border-white/10 p-6 text-center text-sm text-muted-foreground">Create your first agent on the right.</p>}</div></section><section className={`${cardClass} p-5`}><div className="flex items-center gap-2"><Sparkles className="size-4 text-zinc-200" /><h2 className="font-medium">{selected ? "Create another agent" : "Create your first agent"}</h2></div><form className="mt-5 space-y-4" onSubmit={submitAgent}><label className="block text-sm text-muted-foreground">Agent name<input className={`${inputClass} mt-1.5`} name="name" required placeholder="Dental front desk" /></label><label className="block text-sm text-muted-foreground">How should it help?<textarea className={`${inputClass} mt-1.5 min-h-28 resize-y`} name="prompt" required defaultValue="You are a helpful business assistant. Answer customer questions accurately, politely, and in a concise way." /></label><label className="block text-sm text-muted-foreground">Opening greeting<input className={`${inputClass} mt-1.5`} name="greeting" defaultValue="Thanks for calling. How can I help today?" /></label><div><p className="text-sm text-muted-foreground">Voice</p><select className={`${inputClass} mt-1.5`} value={voiceId || voices[0]?.id || ""} onChange={(event) => setVoiceId(event.target.value)} disabled={!voices.length}><option value="">Save a voice below first</option>{voices.map((voice) => <option key={voice.id} value={voice.id}>{voice.display_name} · {voice.mode}</option>)}</select></div><Button className="w-full" disabled={creatingAgent}>{creatingAgent ? <Loading /> : <><Plus className="size-4" />Create agent</>}</Button></form></section><section className={`${cardClass} p-5 xl:col-span-2`}><div className="flex items-start gap-3"><Volume2 className="mt-0.5 size-5 text-zinc-200" /><div><h2 className="font-medium">AssemblyAI voices</h2><p className="mt-1 text-sm text-muted-foreground">Choose a library voice, or create a consented clone in the AssemblyAI dashboard and paste its returned voice ID here. Vocalic keeps only that ID in Neon.</p></div></div><div className="mt-5 grid gap-3 md:grid-cols-3 lg:grid-cols-5">{library.map((voice) => <button key={voice.id} onClick={() => void createLibraryVoice(voice)} disabled={creatingVoice} className="rounded-lg border border-white/10 bg-black/10 p-3 text-left hover:border-white/40"><p className="font-medium">{voice.name}</p><p className="mt-1 text-xs text-muted-foreground">{voice.language} · {voice.accent}</p><p className="mt-3 text-xs text-zinc-200">{voices.some((saved) => saved.provider_voice_id === voice.id) ? "Saved" : "Save voice"}</p></button>)}</div><div className="mt-5 grid gap-2 rounded-lg border border-white/15 bg-white/5 p-4 md:grid-cols-[1fr_auto]"><input className={inputClass} value={cloneId} onChange={(event) => setCloneId(event.target.value)} placeholder="Paste your consented AssemblyAI clone voice ID" /><Button variant="outline" onClick={() => void createClone()} disabled={creatingVoice || !cloneId.trim()}>{creatingVoice ? <Loading /> : "Save clone ID"}</Button></div>  </section>{selected && <TestPanel key={selected.id} api={api} agent={selected} onError={onError} />}</div>;
}

function TestPanel({ api, agent, onError }: { api: VocalicApi; agent: Agent; onError: (message: string | null) => void }) {
  const [message, setMessage] = useState("");
  const [messages, setMessages] = useState<Message[]>([]);
  const [working, setWorking] = useState(false);
  const [voiceConnecting, setVoiceConnecting] = useState(false);
  const [voiceActive, setVoiceActive] = useState(false);
  const [voiceFinishing, setVoiceFinishing] = useState(false);
  const [speaking, setSpeaking] = useState(false);
  const [voiceStatus, setVoiceStatus] = useState<string | null>(null);
  const [partialTranscript, setPartialTranscript] = useState("");
  const [streamMetrics, setStreamMetrics] = useState<StreamMetrics | null>(null);
  const messagesRef = useRef<Message[]>([]);
  const voiceSessionRef = useRef<VoiceSession | null>(null);
  const pendingVoiceRef = useRef<PendingVoiceAttempt | null>(null);
  const voiceAttemptRef = useRef(0);
  const playbackContextRef = useRef<AudioContext | null>(null);
  const playbackSourcesRef = useRef(new Set<AudioBufferSourceNode>());
  const playbackScheduledUntilRef = useRef(0);
  const audioStreamCompleteRef = useRef(false);
  const activeRequestRef = useRef<ActiveConversationRequest | null>(null);
  const requestIdRef = useRef(0);

  const appendMessage = (item: Message) => {
    const next = [...messagesRef.current, item];
    messagesRef.current = next;
    setMessages(next);
  };

  const stopSpeech = () => {
    for (const source of playbackSourcesRef.current) {
      source.onended = null;
      source.stop();
    }
    playbackSourcesRef.current.clear();
    const context = playbackContextRef.current;
    playbackContextRef.current = null;
    if (context && context.state !== "closed") void context.close();
    playbackScheduledUntilRef.current = 0;
    audioStreamCompleteRef.current = false;
    setSpeaking(false);
  };

  const cancelActiveRequest = () => {
    const activeRequest = activeRequestRef.current;
    activeRequestRef.current = null;
    if (!activeRequest) return;
    activeRequest.controller.abort();
    if (activeRequest.reader) {
      void activeRequest.reader.cancel().catch((error: unknown) => {
        if (!(error instanceof DOMException && error.name === "AbortError")) {
          console.error("Could not cancel the conversation stream cleanly.", error);
        }
      });
    }
  };

  const interruptResponse = () => {
    requestIdRef.current += 1;
    cancelActiveRequest();
    stopSpeech();
    setWorking(false);
  };

  const handleQuestion = async (question: string) => {
    interruptResponse();
    const requestId = requestIdRef.current;
    const activeRequest: ActiveConversationRequest = { controller: new AbortController() };
    activeRequestRef.current = activeRequest;
    const history = messagesRef.current.map(({ role, content }) => ({ role, content }));
    appendMessage({ role: "user", content: question });
    setWorking(true);
    setStreamMetrics(null);
    audioStreamCompleteRef.current = false;
    onError(null);
    let responseText = "";
    let assistantMessageStarted = false;
    let sources: string[] = [];
    let sampleRate = 24000;
    let completed = false;

    const playPcmChunk = async (encodedAudio: string) => {
      if (requestId !== requestIdRef.current) return;
      const binary = window.atob(encodedAudio);
      if (binary.length < 2 || binary.length % 2 !== 0) return;
      let context = playbackContextRef.current;
      if (!context || context.state === "closed") {
        context = new AudioContext();
        playbackContextRef.current = context;
      }
      if (context.state === "suspended") await context.resume();
      if (requestId !== requestIdRef.current) return;

      const pcm = new Float32Array(binary.length / 2);
      for (let index = 0; index < pcm.length; index += 1) {
        const unsigned = binary.charCodeAt(index * 2) | (binary.charCodeAt(index * 2 + 1) << 8);
        pcm[index] = (unsigned > 0x7fff ? unsigned - 0x10000 : unsigned) / 0x8000;
      }
      const buffer = context.createBuffer(1, pcm.length, sampleRate);
      buffer.copyToChannel(pcm, 0);
      const source = context.createBufferSource();
      source.buffer = buffer;
      source.connect(context.destination);
      const startAt = Math.max(context.currentTime + 0.02, playbackScheduledUntilRef.current);
      playbackScheduledUntilRef.current = startAt + buffer.duration;
      playbackSourcesRef.current.add(source);
      source.onended = () => {
        playbackSourcesRef.current.delete(source);
        if (audioStreamCompleteRef.current && playbackSourcesRef.current.size === 0) setSpeaking(false);
      };
      source.start(startAt);
      setSpeaking(true);
    };

    const updateAssistantText = (delta: string) => {
      responseText += delta;
      if (!assistantMessageStarted) {
        assistantMessageStarted = true;
        const next = [...messagesRef.current, { role: "assistant" as const, content: responseText, sources }];
        messagesRef.current = next;
        setMessages(next);
        return;
      }
      const next = [...messagesRef.current];
      const index = next.length - 1;
      next[index] = { role: "assistant", content: responseText, sources };
      messagesRef.current = next;
      setMessages(next);
    };

    const handleSseFrame = async (frame: string) => {
      let eventName = "message";
      let eventData = "";
      for (const line of frame.split(/\r?\n/)) {
        if (line.startsWith("event:")) eventName = line.slice(6).trim();
        else if (line.startsWith("data:")) eventData += line.slice(5).trim();
      }
      if (!eventData) return;
      const payload = JSON.parse(eventData) as {
        text?: string;
        data?: string;
        message?: string;
        sources?: string[];
        sample_rate?: number;
        first_token_ms?: number | null;
        first_audio_ms?: number | null;
        total_response_ms?: number;
      };
      if (eventName === "meta") {
        sources = Array.isArray(payload.sources) ? payload.sources : [];
        sampleRate = typeof payload.sample_rate === "number" ? payload.sample_rate : 24000;
      } else if (eventName === "text" && typeof payload.text === "string") {
        updateAssistantText(payload.text);
      } else if (eventName === "audio" && typeof payload.data === "string") {
        await playPcmChunk(payload.data);
      } else if (eventName === "error") {
        onError(payload.message || "The conversation stream failed.");
      } else if (eventName === "complete") {
        completed = true;
        audioStreamCompleteRef.current = true;
        if (typeof payload.total_response_ms === "number") {
          setStreamMetrics({
            first_token_ms: typeof payload.first_token_ms === "number" ? payload.first_token_ms : null,
            first_audio_ms: typeof payload.first_audio_ms === "number" ? payload.first_audio_ms : null,
            total_response_ms: payload.total_response_ms
          });
        }
        if (playbackSourcesRef.current.size === 0) setSpeaking(false);
      }
    };

    try {
      const response = await api.conversationStream(agent.id, question, history, activeRequest.controller.signal);
      const reader = response.body!.getReader();
      activeRequest.reader = reader;
      if (activeRequest.controller.signal.aborted || requestId !== requestIdRef.current) {
        void reader.cancel().catch((error: unknown) => {
          if (!(error instanceof DOMException && error.name === "AbortError")) {
            console.error("Could not cancel the conversation stream cleanly.", error);
          }
        });
        return;
      }
      const decoder = new TextDecoder();
      let buffer = "";
      while (requestId === requestIdRef.current) {
        const result = await reader.read();
        if (result.done) break;
        buffer += decoder.decode(result.value, { stream: true });
        let frameEnd = buffer.indexOf("\n\n");
        while (frameEnd !== -1) {
          await handleSseFrame(buffer.slice(0, frameEnd));
          buffer = buffer.slice(frameEnd + 2);
          frameEnd = buffer.indexOf("\n\n");
        }
      }
      buffer += decoder.decode();
      if (buffer.trim()) await handleSseFrame(buffer);
      if (requestId === requestIdRef.current && !completed) {
        throw new Error("The conversation stream ended before it completed.");
      }
    } catch (err) {
      if (!activeRequest.controller.signal.aborted && requestId === requestIdRef.current) onError(readError(err));
    } finally {
      if (requestId === requestIdRef.current) {
        activeRequestRef.current = null;
        setWorking(false);
        audioStreamCompleteRef.current = true;
        if (playbackSourcesRef.current.size === 0) setSpeaking(false);
      }
    }
  };

  const enqueueVoiceQuestion = (question: string) => {
    void handleQuestion(question);
  };

  const startVoice = async () => {
    const attempt = ++voiceAttemptRef.current;
    const pending: PendingVoiceAttempt = { controller: new AbortController() };
    pendingVoiceRef.current = pending;
    setVoiceConnecting(true);
    setVoiceStatus("Requesting microphone…");
    setPartialTranscript("");
    onError(null);
    try {
      const ensureCurrent = () => {
        if (attempt !== voiceAttemptRef.current) throw new DOMException("Microphone session stopped.", "AbortError");
      };
      const stream = await navigator.mediaDevices.getUserMedia({
        audio: { channelCount: 1, echoCancellation: true, noiseSuppression: true, autoGainControl: true }
      });
      pending.stream = stream;
      ensureCurrent();
      const context = new AudioContext();
      pending.context = context;
      await context.resume();
      ensureCurrent();
      await context.audioWorklet.addModule(`${import.meta.env.BASE_URL}pcm16-worklet.js?v=2`);
      ensureCurrent();
      const { token } = await api.realtimeToken(agent.id, pending.controller.signal);
      ensureCurrent();
      const endpoint = new URL("wss://streaming.assemblyai.com/v3/ws");
      endpoint.searchParams.set("sample_rate", String(context.sampleRate));
      endpoint.searchParams.set("encoding", "pcm_s16le");
      endpoint.searchParams.set("speech_model", "assemblyai-stt-3-7-realtime-agent");
      endpoint.searchParams.set("min_turn_silence", "300");
      endpoint.searchParams.set("max_turn_silence", "800");
      endpoint.searchParams.set("token", token);
      const socket = new WebSocket(endpoint);
      pending.socket = socket;
      const currentSocket = socket;
      const seenTurns = new Set<number>();
      let opened = false;

      socket.onmessage = (event) => {
        if (attempt !== voiceAttemptRef.current) return;
        let payload: RealtimeEvent;
        try {
          payload = JSON.parse(String(event.data)) as RealtimeEvent;
        } catch {
          onError("The live transcription service sent an invalid response.");
          return;
        }
        if (payload.type === "Begin") {
          setVoiceStatus("Listening — speak naturally.");
        } else if (payload.type === "SpeechStarted") {
          if (activeRequestRef.current || playbackSourcesRef.current.size > 0) interruptResponse();
          setVoiceStatus("Listening — speak naturally.");
        } else if (payload.type === "Turn") {
          const transcript = typeof payload.transcript === "string" ? payload.transcript.trim() : "";
          if (!transcript) return;
          if (payload.end_of_turn === true) {
            setPartialTranscript("");
            if (typeof payload.turn_order === "number") {
              if (seenTurns.has(payload.turn_order)) return;
              seenTurns.add(payload.turn_order);
            }
            enqueueVoiceQuestion(transcript);
          } else {
            setPartialTranscript(transcript);
          }
        } else if (payload.type === "Error") {
          onError(typeof payload.error === "string" ? payload.error : "Live transcription failed.");
          stopVoice();
        }
      };

      await new Promise<void>((resolve, reject) => {
        socket.onopen = () => {
          opened = true;
          resolve();
        };
        socket.onerror = () => {
          if (!opened) reject(new Error("Could not connect to live transcription."));
          else if (attempt === voiceAttemptRef.current) {
            onError("The live transcription connection failed.");
            stopVoice();
          }
        };
        socket.onclose = () => {
          const session = voiceSessionRef.current;
          const ownsSession = session?.socket === currentSocket;
          if (ownsSession) {
            releaseVoiceAudio(session);
            voiceSessionRef.current = null;
          }
          if (pendingVoiceRef.current?.socket === currentSocket) pendingVoiceRef.current = null;
          if (attempt === voiceAttemptRef.current || ownsSession) {
            setVoiceActive(false);
            setVoiceFinishing(false);
            setVoiceStatus(null);
            setPartialTranscript("");
          }
          if (!opened) reject(new Error("The live transcription connection closed before starting."));
        };
      });
      ensureCurrent();
      if (socket.readyState !== WebSocket.OPEN) throw new Error("The live transcription connection closed before audio started.");

      const source = context.createMediaStreamSource(stream);
      const processor = new AudioWorkletNode(context, "pcm16-worklet", {
        numberOfInputs: 1,
        numberOfOutputs: 1,
        outputChannelCount: [1]
      });
      const mutedOutput = context.createGain();
      mutedOutput.gain.value = 0;
      source.connect(processor);
      processor.connect(mutedOutput);
      mutedOutput.connect(context.destination);
      const session: VoiceSession = { socket, stream, context, source, processor, mutedOutput, audioReleased: false };
      voiceSessionRef.current = session;
      pendingVoiceRef.current = null;
      let consecutiveVoiceFrames = 0;
      processor.port.onmessage = (audioEvent: MessageEvent<PcmAudioFrame>) => {
        if (voiceSessionRef.current !== session) return;
        const { audio, rms } = audioEvent.data;
        const replyIsActive = activeRequestRef.current !== null || playbackSourcesRef.current.size > 0;
        if (replyIsActive && rms >= BARGE_IN_RMS_THRESHOLD) {
          consecutiveVoiceFrames += 1;
          if (consecutiveVoiceFrames >= BARGE_IN_FRAME_COUNT) {
            consecutiveVoiceFrames = 0;
            interruptResponse();
            setVoiceStatus("Listening — speak naturally.");
          }
        } else {
          consecutiveVoiceFrames = 0;
        }
        if (socket.readyState === WebSocket.OPEN) socket.send(audio);
      };
      setVoiceActive(true);
      setVoiceStatus("Listening — speak naturally.");
    } catch (err) {
      const session = voiceSessionRef.current;
      if (session && session.socket === pending.socket) {
        releaseVoiceAudio(session);
        voiceSessionRef.current = null;
      } else {
        pending.controller.abort();
        pending.stream?.getTracks().forEach((track) => track.stop());
        if (pending.context && pending.context.state !== "closed") void pending.context.close();
      }
      if (pending.socket && pending.socket.readyState !== WebSocket.CLOSED) pending.socket.close();
      if (pendingVoiceRef.current === pending) pendingVoiceRef.current = null;
      if (attempt === voiceAttemptRef.current) {
        setVoiceStatus(null);
        setVoiceActive(false);
        if (!pending.controller.signal.aborted) onError(readError(err));
      }
    } finally {
      if (attempt === voiceAttemptRef.current) setVoiceConnecting(false);
    }
  };

  const stopVoice = (finishCurrentTurn = true) => {
    voiceAttemptRef.current += 1;
    const pending = pendingVoiceRef.current;
    pendingVoiceRef.current = null;
    if (pending) {
      pending.controller.abort();
      pending.stream?.getTracks().forEach((track) => track.stop());
      if (pending.context && pending.context.state !== "closed") void pending.context.close();
      if (pending.socket && pending.socket.readyState !== WebSocket.CLOSED) pending.socket.close();
    }
    const session = voiceSessionRef.current;
    if (!session) {
      setVoiceConnecting(false);
      setVoiceFinishing(false);
      setVoiceStatus(null);
      setPartialTranscript("");
      return;
    }
    releaseVoiceAudio(session);
    setVoiceActive(false);
    setPartialTranscript("");
    setVoiceFinishing(finishCurrentTurn);
    setVoiceStatus(finishCurrentTurn ? "Finishing your turn…" : null);
    if (session.socket.readyState === WebSocket.OPEN) {
      if (!finishCurrentTurn) {
        session.socket.close();
        return;
      }
      session.socket.send(JSON.stringify({ type: "Terminate" }));
      window.setTimeout(() => {
        if (session.socket.readyState !== WebSocket.CLOSED) session.socket.close();
      }, 800);
    } else {
      session.socket.close();
    }
  };

  useEffect(() => () => {
    voiceAttemptRef.current += 1;
    cancelActiveRequest();
    pendingVoiceRef.current?.controller.abort();
    pendingVoiceRef.current?.stream?.getTracks().forEach((track) => track.stop());
    if (pendingVoiceRef.current?.context && pendingVoiceRef.current.context.state !== "closed") {
      void pendingVoiceRef.current.context.close();
    }
    if (pendingVoiceRef.current?.socket && pendingVoiceRef.current.socket.readyState !== WebSocket.CLOSED) {
      pendingVoiceRef.current.socket.close();
    }
    const session = voiceSessionRef.current;
    if (session) {
      releaseVoiceAudio(session);
      session.socket.close();
      voiceSessionRef.current = null;
    }
    stopSpeech();
  }, [agent.id]);

  const send = async (event: FormEvent) => {
    event.preventDefault();
    const question = message.trim();
    if (!question) return;
    setMessage("");
    stopVoice(false);
    interruptResponse();
    await handleQuestion(question);
  };

  const microphoneUnavailable = !navigator.mediaDevices?.getUserMedia || !window.AudioWorkletNode;
  const stopConversation = () => {
    interruptResponse();
    stopVoice(false);
  };

  return (
    <section className={`${cardClass} p-5 xl:col-span-2`}>
      <div className="flex items-center gap-2">
        <Radio className="size-4 text-zinc-200" />
        <h2 className="font-medium">Try {agent.name}</h2>
        <span className="ml-auto text-xs text-muted-foreground">Speak or type; replies use the selected voice</span>
      </div>
      <div className="mt-4 flex items-center gap-4 rounded-lg border border-white/5 bg-black/15 px-4 py-2">
        <VoiceVisualizer speaking={speaking} />
        <div>
          <p className="text-sm font-medium">{speaking ? "Agent speaking" : voiceActive ? "Listening for you" : working ? "Preparing a reply" : "Ready to talk"}</p>
          <p className="mt-1 text-xs text-muted-foreground">Interrupt by speaking; the agent stops and listens for your next turn.</p>
        </div>
      </div>
      {streamMetrics && (
        <p className="mt-2 text-xs text-muted-foreground" aria-live="polite">
          Stream latency: first token {streamMetrics.first_token_ms ?? "—"} ms · first audio {streamMetrics.first_audio_ms ?? "—"} ms · total {streamMetrics.total_response_ms} ms
        </p>
      )}
      <div className="mt-4 max-h-72 space-y-3 overflow-auto pr-1">
        {!messages.length && <p className="rounded-lg bg-black/15 p-4 text-sm text-muted-foreground">Ask a question or start the microphone. Upload business information in Knowledge to ground answers.</p>}
        {messages.map((item, index) => (
          <div key={`${item.role}-${index}`} className={`max-w-[85%] rounded-lg px-4 py-3 text-sm leading-6 ${item.role === "user" ? "ml-auto bg-white text-zinc-950" : "bg-black/25 text-zinc-200"}`}>
            <p>{item.content}</p>
            {item.sources?.length ? <p className="mt-2 border-t border-white/10 pt-2 text-xs text-zinc-200">Sources: {item.sources.join(", ")}</p> : null}
          </div>
        ))}
        {partialTranscript && <p className="text-sm italic text-muted-foreground">Hearing: {partialTranscript}</p>}
      </div>
      <form onSubmit={send} className="mt-4 flex gap-2">
        <input className={inputClass} value={message} onChange={(event) => setMessage(event.target.value)} placeholder="Type a question and press Enter…" />
        <Button aria-label="Send question" disabled={!message.trim()}><Send className="size-4" /></Button>
      </form>
      <div className="mt-3 flex flex-wrap items-center gap-3">
        <Button
          type="button"
          variant={voiceActive ? "danger" : "outline"}
          onClick={() => voiceActive ? stopVoice() : void startVoice()}
          disabled={voiceConnecting || voiceFinishing || microphoneUnavailable}
        >
          <Mic2 className="size-4" />
          {voiceConnecting ? "Connecting…" : voiceFinishing ? "Finishing…" : voiceActive ? "Stop microphone" : "Talk to agent"}
        </Button>
        <Button type="button" variant="outline" onClick={stopConversation} disabled={!working && !speaking && !voiceActive && !voiceConnecting && !voiceFinishing}>
          <Square className="size-3" />Stop conversation
        </Button>
        {working && <span className="text-sm text-muted-foreground">Generating reply…</span>}
        {voiceStatus && <span className="text-sm text-muted-foreground">{voiceStatus}</span>}
        {microphoneUnavailable && <span className="text-sm text-muted-foreground">Microphone streaming needs a browser with AudioWorklet support.</span>}
      </div>
    </section>
  );
}

function VoiceVisualizer({ speaking }: { speaking: boolean }) {
  const stageRef = useRef<HTMLDivElement>(null);
  const speakingRef = useRef(speaking);
  const [webglUnavailable, setWebglUnavailable] = useState(false);

  useEffect(() => {
    speakingRef.current = speaking;
  }, [speaking]);

  useEffect(() => {
    const stage = stageRef.current;
    if (!stage) return;
    let disposed = false;
    let cleanupScene: (() => void) | undefined;

    const initialize = async () => {
      const {
        ACESFilmicToneMapping,
        BoxGeometry,
        CircleGeometry,
        Clock,
        Color,
        DirectionalLight,
        Group,
        HemisphereLight,
        Mesh,
        MeshBasicMaterial,
        MeshStandardMaterial,
        PerspectiveCamera,
        PointLight,
        Scene,
        SRGBColorSpace,
        WebGLRenderer
      } = await import("three");
      if (disposed) return;

      let renderer: THREE.WebGLRenderer;
      try {
        renderer = new WebGLRenderer({ alpha: true, antialias: true });
      } catch (error) {
        console.error("Could not initialize the 3D voice visualizer.", error);
        if (!disposed) setWebglUnavailable(true);
        return;
      }

      const scene = new Scene();
      const camera = new PerspectiveCamera(36, 1, 0.1, 40);
      camera.position.set(4.8, 6.2, 7.3);
      camera.lookAt(0, 0.18, 0);

      renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
      renderer.outputColorSpace = SRGBColorSpace;
      renderer.toneMapping = ACESFilmicToneMapping;
      renderer.toneMappingExposure = 1.15;
      renderer.setClearColor(0x000000, 0);
      stage.appendChild(renderer.domElement);

      scene.add(new HemisphereLight(0xffffff, 0x161616, 2.2));
      const keyLight = new DirectionalLight(0xffffff, 3.2);
      keyLight.position.set(4, 8, 5);
      scene.add(keyLight);
      const accentLight = new PointLight(0xbdbdbd, 15, 10);
      accentLight.position.set(-3, 2, -2);
      scene.add(accentLight);

      const grid = new Group();
      scene.add(grid);
      const geometry = new BoxGeometry(0.34, 0.34, 0.34);
      const cubes: THREE.Mesh<THREE.BoxGeometry, THREE.MeshStandardMaterial>[] = [];
      for (let row = 0; row < 7; row += 1) {
        for (let column = 0; column < 7; column += 1) {
          const brightness = 0.36 + ((row + column) / 12) * 0.5;
          const color = new Color().setHSL(0, 0, brightness);
          const material = new MeshStandardMaterial({
            color,
            emissive: color,
            emissiveIntensity: 0.2,
            metalness: 0.35,
            roughness: 0.28
          });
          const cube = new Mesh(geometry, material);
          cube.position.set((column - 3) * 0.49, 0.18, (row - 3) * 0.49);
          cube.userData.row = row;
          cube.userData.column = column;
          cube.userData.phase = (row * 2 + column) * 0.17;
          grid.add(cube);
          cubes.push(cube);
        }
      }

      const halo = new Mesh(
        new CircleGeometry(2.35, 64),
        new MeshBasicMaterial({ color: 0xffffff, transparent: true, opacity: 0.07, depthWrite: false })
      );
      halo.rotation.x = -Math.PI / 2;
      halo.position.y = -0.035;
      scene.add(halo);

      const resize = () => {
        const width = Math.max(stage.clientWidth, 1);
        const height = Math.max(stage.clientHeight, 1);
        camera.aspect = width / height;
        camera.updateProjectionMatrix();
        renderer.setSize(width, height, false);
      };
      const resizeObserver = new ResizeObserver(resize);
      resizeObserver.observe(stage);
      resize();

      const clock = new Clock();
      let animationFrame = 0;
      const animate = () => {
        animationFrame = window.requestAnimationFrame(animate);
        const elapsed = clock.getElapsedTime();
        const active = speakingRef.current;
        const pace = active ? 3.1 : 0.8;
        grid.rotation.y = Math.sin(elapsed * 0.2) * 0.12;
        for (const cube of cubes) {
          const row = cube.userData.row as number;
          const column = cube.userData.column as number;
          const phase = cube.userData.phase as number;
          const wave = Math.sin(elapsed * pace - (row + column) * 0.62 + phase);
          cube.position.y = 0.18 + (active ? (wave + 1) * 0.31 : (wave + 1) * 0.025);
          cube.scale.y = active ? 0.72 + ((wave + 1) / 2) * 0.62 : 0.8;
          cube.rotation.x = active ? Math.sin(elapsed + phase) * 0.08 : 0;
          cube.material.emissiveIntensity = active ? 0.58 : 0.2;
        }
        halo.material.opacity = active ? 0.12 + (Math.sin(elapsed * 2.4) + 1) * 0.035 : 0.07;
        renderer.render(scene, camera);
      };
      animate();

      cleanupScene = () => {
        window.cancelAnimationFrame(animationFrame);
        resizeObserver.disconnect();
        geometry.dispose();
        halo.geometry.dispose();
        halo.material.dispose();
        for (const cube of cubes) cube.material.dispose();
        renderer.dispose();
        renderer.domElement.remove();
      };
    };

    void initialize().catch((error: unknown) => {
      console.error("Could not load the 3D voice visualizer.", error);
      if (!disposed) setWebglUnavailable(true);
    });

    return () => {
      disposed = true;
      cleanupScene?.();
    };
  }, []);

  if (webglUnavailable) {
    return (
      <div className="voice-cube-stage" aria-hidden="true">
        <div className="voice-fallback-grid" data-speaking={speaking}>
          {Array.from({ length: 25 }, (_, index) => (
            <span key={index} className="voice-fallback-cube" style={{ animationDelay: `${index * 35}ms` }} />
          ))}
        </div>
      </div>
    );
  }

  return (
    <div ref={stageRef} className="voice-cube-stage" aria-hidden="true" />
  );
}

function KnowledgeView({ api, selected, onError, onRefresh }: { api: VocalicApi; selected?: Agent; onError: (message: string | null) => void; onRefresh: () => Promise<void> }) {
  const [documents, setDocuments] = useState<KnowledgeDocument[]>([]);
  const [uploading, setUploading] = useState(false);
  const [deletingDocumentId, setDeletingDocumentId] = useState("");
  const [loadedFor, setLoadedFor] = useState("");
  const [prompt, setPrompt] = useState(selected?.system_prompt ?? "");
  const [savingPrompt, setSavingPrompt] = useState(false);
  const load = async () => {
    if (!selected) return;
    try {
      const result = await api.knowledge(selected.id);
      setDocuments(result);
      setLoadedFor(selected.id);
    } catch (err) {
      onError(readError(err));
    }
  };
  useEffect(() => { void load(); }, [selected?.id]);
  useEffect(() => { setPrompt(selected?.system_prompt ?? ""); }, [selected?.id, selected?.system_prompt]);
  const upload = async (file?: File) => {
    if (!selected || !file) return;
    setUploading(true);
    onError(null);
    try {
      await api.uploadKnowledge(selected.id, file);
      await load();
    } catch (err) {
      onError(readError(err));
    } finally {
      setUploading(false);
    }
  };
  const deleteDocument = async (document: KnowledgeDocument) => {
    if (!selected || !window.confirm(`Delete "${document.filename}" and remove it from this agent's knowledge?`)) return;
    setDeletingDocumentId(document.id);
    onError(null);
    try {
      await api.deleteKnowledge(selected.id, document.id);
      setDocuments((current) => current.filter((item) => item.id !== document.id));
    } catch (err) {
      onError(readError(err));
    } finally {
      setDeletingDocumentId("");
    }
  };
  const savePrompt = async () => {
    if (!selected) return;
    setSavingPrompt(true);
    onError(null);
    try {
      await api.updateAgent(selected.id, { system_prompt: prompt.trim() });
      await onRefresh();
    } catch (err) {
      onError(readError(err));
    } finally {
      setSavingPrompt(false);
    }
  };
  if (!selected) return <EmptyState icon={Bot} title="Create an agent first" text="Knowledge is attached to a specific agent, so its answers stay on-brand and scoped to the right business." />;
  return (
    <div className="grid gap-6 lg:grid-cols-2">
      <section className={`${cardClass} p-6`}>
        <h2 className="text-xl font-semibold">Instructions for {selected.name}</h2>
        <p className="mt-2 text-sm leading-6 text-muted-foreground">Saved instructions are included with every answer alongside the agent’s knowledge.</p>
        <textarea
          className={`${inputClass} mt-4 min-h-40 resize-y`}
          value={prompt}
          maxLength={12000}
          onChange={(event) => setPrompt(event.target.value)}
          aria-label="Saved agent instructions"
        />
        <div className="mt-3 flex items-center justify-between gap-3">
          <span className="text-xs text-muted-foreground">{prompt.length}/12000 characters</span>
          <Button
            type="button"
            onClick={() => void savePrompt()}
            disabled={savingPrompt || prompt.trim().length < 10 || prompt.trim() === selected.system_prompt.trim()}
          >
            {savingPrompt ? <Loading /> : "Save instructions"}
          </Button>
        </div>
      </section>
      <section className={`${cardClass} p-6`}>
        <FileUp className="size-6 text-zinc-200" />
        <h2 className="mt-4 text-xl font-semibold">Add knowledge for {selected.name}</h2>
        <p className="mt-2 leading-6 text-muted-foreground">Upload supported documents, spreadsheets, images, or video. Video uploads are transcribed from their audio track.</p>
        <label className="mt-6 flex cursor-pointer items-center justify-center gap-2 rounded-lg border border-dashed border-white/30 bg-white/5 p-5 text-sm text-white hover:bg-white/10">
          <input
            className="sr-only"
            type="file"
            accept=".pdf,.docx,.xlsx,.xlsm,.csv,.tsv,.txt,.md,.png,.jpg,.jpeg,.webp,.tif,.tiff,.mp4,.mov,.webm,.m4v"
            onChange={(event) => {
              const input = event.currentTarget;
              void upload(input.files?.[0]).finally(() => { input.value = ""; });
            }}
          />
          <FileUp className="size-4" />{uploading ? "Extracting knowledge…" : "Choose a file"}
        </label>
        <p className="mt-3 text-xs leading-5 text-muted-foreground">PDF, DOCX, CSV/TSV, XLSX, TXT/MD, images, MP4/MOV/WebM/M4V · 10 MB per file. Images use local Tesseract OCR.</p>
      </section>
      <section className={`${cardClass} p-5 lg:col-span-2`}>
        <div className="flex items-center justify-between">
          <div>
            <h2 className="font-medium">{selected.name}’s sources</h2>
            <p className="mt-1 text-sm text-muted-foreground">{loadedFor === selected.id ? `${documents.length} indexed file${documents.length === 1 ? "" : "s"}` : "Loading…"}</p>
          </div>
          <Button type="button" variant="ghost" size="sm" onClick={() => void load()}>Refresh</Button>
        </div>
        <div className="mt-5 space-y-2">
          {documents.map((document) => (
            <div key={document.id} className="flex items-center gap-3 rounded-lg border border-white/5 bg-black/10 p-3">
              <div className="rounded-md bg-white/10 p-2"><Check className="size-4 text-zinc-200" /></div>
              <div className="min-w-0">
                <p className="truncate text-sm font-medium">{document.filename}</p>
                <p className="mt-0.5 text-xs text-muted-foreground">{document.extraction_method} · {formatBytes(document.size_bytes)}</p>
              </div>
              <Button
                type="button"
                variant="ghost"
                size="sm"
                className="ml-auto shrink-0 text-red-200 hover:text-red-100"
                aria-label={`Delete ${document.filename}`}
                title={`Delete ${document.filename}`}
                disabled={Boolean(deletingDocumentId)}
                onClick={() => void deleteDocument(document)}
              >
                {deletingDocumentId === document.id ? <Loading /> : <Trash2 className="size-4" />}
              </Button>
            </div>
          ))}
          {!documents.length && <p className="rounded-lg border border-dashed border-white/10 p-8 text-center text-sm text-muted-foreground">No knowledge files yet.</p>}
        </div>
      </section>
    </div>
  );
}

function PhoneView({ api, selected, onError }: { api: VocalicApi; selected?: Agent; onError: (message: string | null) => void }) {
  const [connection, setConnection] = useState<{ voice_webhook_url: string; instructions: string } | null>(null);
  const [phoneSid, setPhoneSid] = useState("");
  const [working, setWorking] = useState(false);
  const load = async () => { if (!selected) return; setWorking(true); try { setConnection(await api.phoneConnection(selected.id)); } catch (err) { onError(readError(err)); } finally { setWorking(false); } };
  useEffect(() => { setConnection(null); void load(); }, [selected?.id]);
  const configure = async () => { if (!selected || !phoneSid.trim()) return; setWorking(true); try { const result = await api.configurePhone(selected.id, phoneSid.trim()); setConnection({ voice_webhook_url: result.voice_webhook_url, instructions: "Twilio is now pointed to this agent." }); } catch (err) { onError(readError(err)); } finally { setWorking(false); } };
  if (!selected) return <EmptyState icon={PhoneCall} title="Create an agent first" text="Then give it a phone route that activates when your team misses a call." />;
  return (
    <div className="grid gap-6 lg:grid-cols-[1.1fr_.9fr]">
      <section className={`${cardClass} p-6`}>
        <div className="flex items-center gap-3">
          <div className="rounded-xl border border-white/10 bg-white/[.06] p-3">
            <PhoneCall className="size-5 text-zinc-200" />
          </div>
          <div>
            <h2 className="font-semibold">Test your voice agent</h2>
            <p className="text-sm text-muted-foreground">{selected.name} is ready for calls</p>
          </div>
        </div>
        <ol className="mt-7 space-y-5 text-sm leading-6">
          <li className="flex gap-3">
            <span className="grid size-6 shrink-0 place-items-center rounded-full bg-white text-xs font-bold text-zinc-950">1</span>
            <span>Connect a voice-enabled Twilio number below, then call that Twilio number from your mobile.</span>
          </li>
          <li className="flex gap-3">
            <span className="grid size-6 shrink-0 place-items-center rounded-full bg-white text-xs font-bold text-zinc-950">2</span>
            <span>Use the public HTTPS address of your API for <code className="text-zinc-200">PUBLIC_BASE_URL</code>. For local testing, expose the API with an HTTPS tunnel.</span>
          </li>
          <li className="flex gap-3">
            <span className="grid size-6 shrink-0 place-items-center rounded-full bg-white text-xs font-bold text-zinc-950">3</span>
            <span>For a business line, set conditional forwarding for unanswered calls to your Twilio number.</span>
          </li>
        </ol>
      </section>
      <section className={`${cardClass} p-5`}>
        <h2 className="font-medium">Twilio number setup</h2>
        <p className="mt-1 text-sm text-muted-foreground">The webhook below connects incoming calls to this agent. Keep your Twilio auth token server-side.</p>
        <div className="mt-5 rounded-xl border border-white/10 bg-white/[.035] p-3">
          <p className="text-xs font-medium uppercase tracking-wide text-zinc-400">Voice webhook · HTTP POST</p>
          <p className="mt-2 break-all font-mono text-xs leading-5 text-white">
            {working && !connection ? "Preparing endpoint…" : connection?.voice_webhook_url ?? "Set PUBLIC_BASE_URL on the API"}
          </p>
          <Button
            variant="ghost"
            size="sm"
            className="mt-2"
            onClick={() => connection && void navigator.clipboard.writeText(connection.voice_webhook_url)}
          >
            <Copy className="size-3" />Copy webhook URL
          </Button>
        </div>
        <p className="mt-3 text-xs leading-5 text-muted-foreground">{connection?.instructions}</p>
        <div className="mt-6 border-t border-white/10 pt-5">
          <label className="text-sm text-muted-foreground">
            Twilio Phone Number SID
            <input
              className={`${inputClass} mt-1.5`}
              value={phoneSid}
              onChange={(event) => setPhoneSid(event.target.value)}
              placeholder="PN…"
              autoComplete="off"
            />
          </label>
          <p className="mt-2 text-xs leading-5 text-muted-foreground">
            Find the <code className="text-zinc-200">PN…</code> SID under Twilio Console → Phone Numbers → Active Numbers → select your number. Enter the SID here, not the webhook URL.
          </p>
          <Button variant="outline" className="mt-3 w-full" onClick={() => void configure()} disabled={working || !phoneSid.trim()}>
            {working ? <Loading /> : "Configure Twilio number"}
          </Button>
        </div>
      </section>
    </div>
  );
}

function EmptyState({ icon: Icon, title, text }: { icon: typeof Bot; title: string; text: string }) { return <section className={`${cardClass} grid min-h-80 place-items-center p-8 text-center`}><div><Icon className="mx-auto size-7 text-zinc-200" /><h2 className="mt-4 text-xl font-semibold">{title}</h2><p className="mx-auto mt-2 max-w-md text-muted-foreground">{text}</p></div></section>; }
function Logo({ centered = false }: { centered?: boolean }) { return <div className={`flex items-center gap-2 ${centered ? "justify-center" : ""}`}><span className="grid size-8 place-items-center rounded-lg bg-white text-zinc-950"><Mic2 className="size-4" /></span><span className="text-lg font-semibold tracking-tight">vocalic</span></div>; }
function readError(error: unknown) { return error instanceof ApiError ? error.message : "Something went wrong. Please try again."; }
function formatBytes(bytes: number) { return bytes < 1024 * 1024 ? `${Math.ceil(bytes / 1024)} KB` : `${(bytes / (1024 * 1024)).toFixed(1)} MB`; }
