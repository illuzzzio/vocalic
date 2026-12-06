🎙️ Vocalic
Real-Time AI Voice Assistant

Making AI conversations feel instant.

Vocalic is a real-time AI voice assistant built for fast, natural, and uninterrupted conversations. It combines streaming speech recognition, LLM-powered intelligence, and low-latency text-to-speech to deliver responsive voice interactions across web and phone interfaces.

The core idea is simple: the AI starts speaking while it is still generating its response.

✨ Features
⚡ Low-Latency Responses — Streaming LLM and TTS pipeline.
🎤 Real-Time Speech Recognition — Powered by AssemblyAI.
🧠 AI-Powered Conversations — AssemblyAI LLM Gateway with Qwen.
🔊 Streaming Text-to-Speech — Incremental audio generation and playback.
🔄 Voice Interruption — Stop ongoing AI speech when the user speaks.
🌐 Web Application — React and Vite frontend.
📞 Phone Integration — Twilio Media Streams.
🔐 Authentication — Clerk authentication.
🗄️ Persistent Storage — Neon PostgreSQL.
📊 Latency Monitoring — First-token, first-audio, and total response metrics.
⚡ Low-Latency Architecture

Traditional voice assistants often wait for the complete AI response before generating speech. This creates unnecessary delays.

Vocalic uses a streaming-first architecture to process text and audio concurrently.

How It Works
text
       🎤 User Speaks
              |
              v
     AssemblyAI Speech-to-Text
              |
              v
        LLM Gateway
        (Qwen Model)
              |
       Streaming Tokens
              |
              v
     Sentence-Level Buffering
              |
              v
    AssemblyAI Streaming TTS
              |
        Audio Chunks
              |
              v
      Immediate Playback
              |
              v
        🔊 AI Speaks

Performance Optimizations
Technique	Benefit
Persistent WebSockets	Reduces connection overhead
LLM Token Streaming	Avoids waiting for the complete answer
Sentence-Level Buffering	Sends usable phrases to TTS early
Concurrent Processing	Generates text while audio is being produced
Audio Chunk Streaming	Enables earlier playback
AudioWorklet + PCM16	Efficient browser audio processing
Interruption Handling	Cancels unnecessary generation and playback
Latency Instrumentation	Identifies performance bottlenecks

Goal: Minimize time-to-first-audio while maintaining natural and uninterrupted speech.

🛠️ Tech Stack
Layer	Technology
Frontend	React + Vite
Backend	Python + FastAPI
Speech Recognition	AssemblyAI
LLM Gateway	AssemblyAI
AI Model	Qwen 3.5 4B 32K Fast
Text-to-Speech	AssemblyAI Streaming TTS
Audio Processing	AudioWorklet + PCM16
Database	Neon PostgreSQL
Authentication	Clerk
Phone Integration	Twilio Media Streams
Python Package Manager	uv
JavaScript Package Manager	npm
🏗️ Project Architecture
text
Vocalic/
│
├── Frontend (React + Vite)
│       |
│       | REST API / Streaming
│       |
├── Backend (FastAPI)
│       |
│       ├── Clerk Authentication
│       |
│       ├── AssemblyAI Services
│       │       ├── Speech-to-Text
│       │       ├── LLM Gateway
│       │       └── Streaming TTS
│       |
│       ├── Agent Service
│       |
│       ├── Twilio Media Streams
│       |
│       └── Neon PostgreSQL
│
└── Audio Processing
        └── PCM16 AudioWorklet

📁 Project Structure
text
vocalic/
│
├── backend/
│   └── app/
│       ├── main.py
│       └── services/
│           ├── assembly.py
│           ├── agent.py
│           └── twilio_media.py
│
├── frontend/
│   ├── public/
│   │   └── pcm16-worklet.js
│   ├── src/
│   └── package.json
│
├── pyproject.toml
├── uv.lock
├── README.md
└── .gitignore

🚀 Getting Started
Prerequisites
Python 3.11+
Node.js and npm
uv package manager
AssemblyAI API key
Neon PostgreSQL database
Clerk application
Twilio account (optional, for phone integration)
1. Clone the Repository
bash
git clone <YOUR_REPOSITORY_URL>
cd vocalic

2. Backend Configuration

Create a .env file in the project root:

env
# AssemblyAI
ASSEMBLYAI_API_KEY=your_api_key
ASSEMBLYAI_DEFAULT_VOICE_ID=aai-kyla
ASSEMBLYAI_LLM_MODEL=qwen3.5-4b-32k-fast

# Neon PostgreSQL
DATABASE_URL=your_pooled_database_url
DATABASE_URL_UNPOOLED=your_unpooled_database_url

# Clerk Authentication
CLERK_JWKS_URL=your_clerk_jwks_url
CLERK_ISSUER=your_clerk_issuer
CLERK_AUTHORIZED_PARTIES=http://localhost:5173,https://your-domain.com

# CORS
CORS_ORIGINS=http://localhost:5173

# Public Backend URL
PUBLIC_BASE_URL=https://your-public-backend-url

# Application
ENVIRONMENT=development
AUTH_BYPASS_ENABLED=false

# Twilio (Optional)
TWILIO_ACCOUNT_SID=your_account_sid
TWILIO_AUTH_TOKEN=your_auth_token

# Optional: Tesseract
# TESSERACT_CMD=your_tesseract_path


Database note: Use the Neon pooled connection URL at runtime. Use the unpooled URL for migrations.

3. Frontend Configuration

Create frontend/.env:

env
VITE_CLERK_PUBLISHABLE_KEY=your_clerk_publishable_key
VITE_API_BASE_URL=http://localhost:8000

Never expose secret API keys or database credentials through VITE_ variables.
4. Run the Backend

From the project root:

bash
uv run uvicorn backend.app.main:app --reload --port 8000


Backend URL: http://localhost:8000

5. Run the Frontend

Open a new terminal:

bash
cd frontend
npm install
npm run dev


Frontend URL: http://localhost:5173

📞 Phone Integration

Vocalic supports AI-powered phone conversations through Twilio Media Streams.

The integration connects incoming phone audio to the FastAPI backend, allowing the application to process speech, generate AI responses, and return synthesized audio.

To enable phone integration:

Configure your Twilio account credentials.
Set the publicly accessible HTTPS backend URL.
Configure the Twilio webhook and Media Streams connection.
Ensure the backend is reachable by Twilio.
📊 Latency Monitoring

Vocalic tracks important performance metrics to help optimize the voice pipeline.

Metric	Description
Time to First Token	Time until the LLM produces its first token
Time to First Audio	Time until the first playable audio arrives
Total Response Time	Time required to complete a response
Streaming Duration	Duration of response generation and delivery

These measurements help identify bottlenecks and evaluate improvements.

🔐 Security
Keep all secret credentials in environment variables.
Never commit .env files.
Validate authentication using Clerk JWKS and issuer configuration.
Restrict CORS to trusted origins.
Keep database credentials and AssemblyAI keys on the backend.
Disable authentication bypass in production.
🛣️ Roadmap
Further reduce time-to-first-audio.
Improve real-time audio synchronization.
Enhance interruption and cancellation handling.
Improve multi-turn conversational performance.
Expand voice customization.
Add advanced latency analytics.
Improve phone conversation capabilities.
🤝 Contributing

Contributions and suggestions are welcome!

Fork the repository.
Create a feature branch.
Make your changes.
Test your implementation.
Submit a pull request.
📄 License

A license has not yet been specified. Add a LICENSE file before distributing the project.

<div align="center">

🎙️ Vocalic

Making AI conversations feel instant.

Built for real-time voice interaction.

</div>
