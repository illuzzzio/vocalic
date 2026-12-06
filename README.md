Vocalic 🎙️

Real-Time AI Voice Assistant | Low-Latency Conversational AI

Vocalic is an AI-powered voice assistant designed for natural, real-time conversations with minimal response latency. It combines streaming speech recognition, LLM-powered intelligence, and streaming text-to-speech to create a responsive voice experience across web and phone interfaces.

The system is built around a streaming-first architecture that allows the AI to begin speaking while the rest of its response is still being generated.

✨ Key Features
Real-Time Voice Conversations: Interactive voice communication with AI.
Low-Latency Responses: Streaming LLM generation and TTS processing reduce waiting time.
Streaming Speech Recognition: AssemblyAI handles speech transcription.
Streaming Text-to-Speech: AssemblyAI generates audio incrementally.
Natural AI Responses: Powered by AssemblyAI's LLM Gateway.
Voice Interruption: Users can interrupt ongoing AI speech.
Web Application: React-based frontend with a Vite development environment.
Phone Call Integration: Twilio Media Streams supports real-time phone conversations.
Authentication: Secure user authentication using Clerk.
Persistent Storage: Neon PostgreSQL stores application data.
Latency Monitoring: Tracks first-token, first-audio, and total response times.
⚡ Low-Latency Architecture

Vocalic uses a streaming-first architecture to minimize the delay between a user's question and the AI's spoken response.

Instead of waiting for the complete LLM response and then generating the entire audio file, Vocalic processes text and audio incrementally.

How It Works
The user speaks into the application.
AssemblyAI processes the incoming speech and provides transcription.
The transcribed text is sent to the LLM Gateway.
The LLM begins generating its response incrementally.
Generated text is buffered into natural speech phrases.
Phrases are sent to AssemblyAI's streaming TTS connection.
Audio chunks are received and played immediately.
The remaining response continues generating while earlier audio is playing.
Latency Optimization Techniques
Persistent WebSocket connections to reduce connection overhead.
Incremental LLM response generation.
Sentence-level text buffering.
Concurrent LLM generation and TTS processing.
Chunk-based audio streaming and playback.
Browser audio processing using AudioWorklet and PCM16.
Interruption handling to cancel unnecessary generation and playback.
Latency instrumentation to identify performance bottlenecks.

The goal is to achieve the lowest practical time-to-first-audio while maintaining natural and uninterrupted speech.

🛠️ Technology Stack
Component	Technology
Frontend	React + Vite
Backend	Python + FastAPI
Speech Recognition	AssemblyAI
LLM Gateway	AssemblyAI
LLM Model	Qwen 3.5 4B 32K Fast
Text-to-Speech	AssemblyAI Streaming TTS
Audio Processing	AudioWorklet + PCM16
Database	Neon PostgreSQL
Authentication	Clerk
Phone Integration	Twilio Media Streams
Backend Package Management	uv
Frontend Package Management	npm
🏗️ Architecture Overview
text
                  VOCALIC
                     |
          +----------+----------+
          |                     |
      FRONTEND               BACKEND
      React + Vite           FastAPI
          |                     |
          |               Clerk Authentication
          |                     |
          +------ API ----------+
                                |
                      +---------+---------+
                      |                   |
                 AssemblyAI          Neon PostgreSQL
                      |
              +-------+-------+
              |       |       |
             STT     LLM     TTS
                     |
                Qwen Model
                     |
              Streaming Text
                     |
              Streaming TTS
                     |
               Audio Chunks
                     |
              Frontend Playback

             Twilio Media Streams
                Phone Calls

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
│   ├── package.json
│   └── ...
│
├── README.md
├── pyproject.toml
├── uv.lock
└── .gitignore


The structure above highlights the main application components; additional modules may exist in the repository.

🚀 Getting Started
Prerequisites

Make sure you have installed:

Python 3.11+
Node.js and npm
uv package manager
A Neon PostgreSQL database
AssemblyAI API account
Clerk application
Twilio account (only if using phone integration)
1. Clone the Repository
bash
git clone <YOUR_REPOSITORY_URL>
cd vocalic

2. Configure Backend Environment

Create a .env file in the project root.

env
# AssemblyAI
ASSEMBLYAI_API_KEY=your_assemblyai_api_key
ASSEMBLYAI_DEFAULT_VOICE_ID=aai-kyla
ASSEMBLYAI_LLM_MODEL=qwen3.5-4b-32k-fast

# Neon PostgreSQL
DATABASE_URL=your_neon_pooled_connection_url
DATABASE_URL_UNPOOLED=your_neon_unpooled_connection_url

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
TWILIO_ACCOUNT_SID=your_twilio_account_sid
TWILIO_AUTH_TOKEN=your_twilio_auth_token

# Optional: Local Tesseract executable path
# TESSERACT_CMD=your_tesseract_executable_path


Important: Use the pooled Neon connection URL for application runtime and the unpooled connection URL for database migrations.

3. Configure Frontend Environment

Navigate to the frontend directory and create a .env file.

env
VITE_CLERK_PUBLISHABLE_KEY=your_clerk_publishable_key
VITE_API_BASE_URL=http://localhost:8000


Never put secret API keys or database credentials in frontend environment variables. Vite exposes variables prefixed with VITE_ to browser code.

4. Start the Backend

From the project root:

bash
uv run uvicorn backend.app.main:app --reload --port 8000


Backend API:

text
http://localhost:8000

5. Start the Frontend

Open another terminal:

bash
cd frontend
npm install
npm run dev


Frontend:

text
http://localhost:5173

🔐 Authentication & Security

Vocalic uses Clerk for authentication and Neon PostgreSQL for persistent data storage.

Security practices include:

Backend-side authentication verification using Clerk JWKS.
Authorized-party and issuer validation.
CORS origin restrictions.
Server-side storage of API secrets.
Environment-based configuration.
Separate pooled and unpooled database connections.
Authentication bypass disabled by default.

Never commit .env files, API keys, database URLs, or authentication secrets.

📞 Phone Integration

Vocalic supports phone-based AI conversations through Twilio Media Streams.

Twilio connects incoming phone audio to the FastAPI backend, where the voice processing pipeline handles transcription, AI response generation, and speech synthesis.

Configure the Twilio account credentials and publicly accessible HTTPS backend URL to enable phone integration.

📊 Performance Monitoring

Vocalic measures key latency metrics:

Metric	Description
Time to First Token	Time until the LLM produces its first output token
Time to First Audio	Time until the first playable TTS audio arrives
Total Response Time	Time required to complete the response
Streaming Duration	Time spent generating and delivering the response

These measurements help identify bottlenecks and continuously optimize conversational responsiveness.

🗺️ Future Improvements
Further reduce time-to-first-audio.
Improve speech naturalness and streaming synchronization.
Optimize interruption and cancellation handling.
Improve multi-turn conversation performance.
Add advanced voice customization.
Expand real-time phone conversation capabilities.
Add detailed performance analytics.
🤝 Contributing

Contributions, suggestions, and improvements are welcome.

Fork the repository.
Create a feature branch.
Implement your changes.
Test your implementation.
Submit a pull request.
📄 License

Choose and add an appropriate open-source license before distributing the project.

Vocalic — Making AI conversations feel instant. 🎙️
