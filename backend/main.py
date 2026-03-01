import asyncio
import sys
import os
import uuid
import json
import time
import io
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from livekit import api, rtc
from livekit.agents import WorkerOptions, cli, JobContext, JobProcess, AutoSubscribe
import edge_tts
import soundfile as sf
import faster_whisper
import numpy as np
from scipy.signal import resample
from dotenv import load_dotenv

# Ensure we can import from the backend module
sys.path.append(os.path.dirname(os.path.abspath(__file__)))
from data_loader import MOCK_CONTEXT
from llm_agent import generate_response

load_dotenv()

app = FastAPI()

# Allow connections from the local Next.js frontend
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

LIVEKIT_API_KEY = os.getenv("LIVEKIT_API_KEY", "devkey")
LIVEKIT_API_SECRET = os.getenv("LIVEKIT_API_SECRET", "secret")
LIVEKIT_URL = os.getenv("LIVEKIT_URL", "ws://localhost:7880")

@app.get("/api/token")
async def get_token(participant_name: str):
    if not participant_name:
        raise HTTPException(status_code=400, detail="participant_name is required")
        
    try:
        # Create a new access token for the participant
        room_name = f"voicebot-room-{str(uuid.uuid4())[:8]}"
        token = api.AccessToken(LIVEKIT_API_KEY, LIVEKIT_API_SECRET) \
            .with_identity(participant_name) \
            .with_name(participant_name) \
            .with_grants(api.VideoGrants(
                room_join=True,
                room=room_name,
            ))
            
        return {"token": token.to_jwt()}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

# ----------------------------------------------------------------------------
# Conversation log (shared state for the frontend to poll)
# ----------------------------------------------------------------------------
conversation_log: list[dict] = []

def log_conversation(role: str, text: str):
    """Append a message to the conversation log and print it."""
    entry = {"role": role, "text": text, "timestamp": time.time()}
    conversation_log.append(entry)
    print(f"[{role.upper()}] {text}")

@app.get("/api/conversation")
async def get_conversation():
    """Return the full conversation log as JSON."""
    return conversation_log

# ----------------------------------------------------------------------------
# LiveKit Agent / STT Worker setup
# ----------------------------------------------------------------------------

# Initialize STT model globally for performance
stt_model = faster_whisper.WhisperModel("tiny.en", device="cpu", compute_type="int8")

# Audio format constants
LIVEKIT_SAMPLE_RATE = 48000    # LiveKit WebRTC sends 48kHz audio
WHISPER_SAMPLE_RATE = 16000    # Whisper requires 16kHz input
TTS_SAMPLE_RATE = 24000        # gTTS outputs 24kHz audio
TTS_NUM_CHANNELS = 1           # Mono output
TTS_CHUNK_SIZE = 480           # 20ms chunks at 24kHz

# Audio chunking constants
MAX_CHUNK_SECONDS = 3.0
SILENCE_THRESHOLD = 0.01
SILENCE_DURATION_FLUSH = 0.6
MIN_SPEECH_SAMPLES = 4800

async def entrypoint(ctx: JobContext):
    # This minimal pipeline just does VAD + STT. We use no LLM and no TTS plugins yet.
    # To satisfy the pipeline, we must provide an LLM and TTS, but we will print before they are used, 
    # or build a custom agent loop. Here we use VoicePipelineAgent but with dummy endpoints, 
    # or we construct a custom listener to strictly avoid LLM latency.
    
    # For strict STT-only logging, let's create a custom loop
    await ctx.connect(auto_subscribe=AutoSubscribe.AUDIO_ONLY)
    print(f"Agent logged into room: {ctx.room.name}")
    
    # Listen to transcribe events directly
    @ctx.room.on("track_subscribed")
    def on_track_subscribed(track, publication, participant):
        print(f"Track subscribed from {participant.identity}")
        
        # Start a background task to process audio with STT plugin
        asyncio.create_task(process_track(track))

async def process_track(track):
    audio_stream = faster_whisper.STT().stream()
    
    # Setup VAD wrapper to feed STT
    vad_stream = vad.stream()
    
    # We loop through incoming frames, do VAD, then STT. 
    # LiveKit's new VoicePipelineAgent does this automatically.
    # We will instantiate a VoicePipelineAgent just to handle VAD->STT routing 
    # and use an event hook to print transcriptions without continuing the pipeline.
    pass

# A simpler way with the LiveKit Agents framework: VoicePipelineAgent
async def robust_entrypoint(ctx: JobContext):
    await ctx.connect(auto_subscribe=AutoSubscribe.AUDIO_ONLY)
    print(f"Agent logged into room: {ctx.room.name}")
    
    agent = VoicePipelineAgent(
        vad=vad,
        stt=stt,
        # We supply dummy plugins or None to stop here for now.
        # But LiveKit's VoicePipelineAgent *requires* llm and tts arguments.
        # So we can hook into the STT events directly from the agent.
        llm=None, # It might throw error if None. Let's build a manual STT loop below instead
        tts=None
    )


async def simple_agent_entrypoint(ctx: JobContext):
    """
    MVP voicebot entrypoint: STT -> LLM -> TTS pipeline.
    """
    print(f"Agent starting... Connecting to room {ctx.room.name}")
    await ctx.connect(auto_subscribe=AutoSubscribe.AUDIO_ONLY)
    print("STT Agent joined the room and is waiting for audio...")
    
    # Create an audio source at Piper TTS native rate (22050Hz mono)
    # and publish it to the room for TTS playback
    audio_source = rtc.AudioSource(TTS_SAMPLE_RATE, TTS_NUM_CHANNELS)
    agent_track = rtc.LocalAudioTrack.create_audio_track("agent-audio", audio_source)
    publish_options = rtc.TrackPublishOptions(source=rtc.TrackSource.SOURCE_MICROPHONE)
    await ctx.room.local_participant.publish_track(agent_track, publish_options)
    print(f"Agent audio track published (rate={TTS_SAMPLE_RATE}, channels={TTS_NUM_CHANNELS})")

    @ctx.room.on("track_subscribed")
    def on_track_subscribed(track, publication, participant):
        print(f"Subscribed to track from {participant.identity}: sid={track.sid}, kind={track.kind}")
        asyncio.create_task(transcribe_track(track, audio_source))
        
async def transcribe_track(track, audio_source):
    """Collect 48kHz audio frames, resample to 16kHz for Whisper, and
    stream Piper TTS responses back as proper AudioFrames."""
    
    print("transcribe_track: Starting time-based audio chunking (48kHz -> 16kHz)...")
    audio_stream = rtc.AudioStream(track)
    
    audio_buffer: list[bytes] = []  # raw 48kHz PCM chunks
    total_samples_48k = 0
    silence_samples_48k = 0
    speech_detected = False
    frame_count = 0

    async def handle_conversation_turn(user_text: str):
        """LLM -> TTS pipeline. Uses gTTS + low-level rtc.AudioFrame."""
        try:
            log_conversation("user", user_text)
            print(f"Sending to Gemini: '{user_text}'")
            response_text = await asyncio.to_thread(
                generate_response, user_text, MOCK_CONTEXT
            )
            print(f"Gemini says: {response_text}")
            log_conversation("bot", response_text)

            # Generate TTS audio using edge-tts (async, no blocking)
            async def _synthesize(text: str) -> np.ndarray:
                communicate = edge_tts.Communicate(text, 'en-US-AriaNeural')
                buf = io.BytesIO()
                async for chunk in communicate.stream():
                    if chunk['type'] == 'audio':
                        buf.write(chunk['data'])
                buf.seek(0)
                audio_int16, sr = sf.read(buf, dtype='int16')
                print(f"  edge-tts generated: {len(audio_int16)} samples @ {sr}Hz")
                return audio_int16.astype(np.int16)

            print("Synthesizing speech with edge-tts...")
            audio_int16 = await _synthesize(response_text)

            # Push audio as low-level rtc.AudioFrame chunks (20ms each)
            total_pushed = 0
            for i in range(0, len(audio_int16), TTS_CHUNK_SIZE):
                chunk = audio_int16[i:i + TTS_CHUNK_SIZE]
                pcm_bytes = chunk.tobytes()
                frame = rtc.AudioFrame(
                    data=pcm_bytes,
                    sample_rate=TTS_SAMPLE_RATE,
                    num_channels=TTS_NUM_CHANNELS,
                    samples_per_channel=len(chunk),
                )
                await audio_source.capture_frame(frame)
                total_pushed += len(chunk)

            print(f"Finished TTS playback: pushed {total_pushed} samples ({total_pushed/TTS_SAMPLE_RATE:.2f}s)")
        except Exception as e:
            print(f"Error during conversation turn: {e}")
            import traceback
            traceback.print_exc()

    def flush_and_transcribe(buf: list[bytes]) -> str | None:
        """Resample 48kHz PCM to 16kHz float32 and run Whisper."""
        # Concatenate all 48kHz PCM chunks
        pcm_data = b"".join(buf)
        audio_48k = np.frombuffer(pcm_data, dtype=np.int16).astype(np.float32) / 32768.0
        
        if len(audio_48k) < 1000:
            print("  Chunk too short, skipping.")
            return None

        # Resample 48kHz -> 16kHz (factor of 3)
        num_samples_16k = int(len(audio_48k) * WHISPER_SAMPLE_RATE / LIVEKIT_SAMPLE_RATE)
        audio_16k = resample(audio_48k, num_samples_16k).astype(np.float32)
        
        duration = len(audio_16k) / WHISPER_SAMPLE_RATE
        print(f"  Resampled: {len(audio_48k)} @ 48kHz -> {len(audio_16k)} @ 16kHz ({duration:.2f}s)")
        
        if len(audio_16k) < MIN_SPEECH_SAMPLES:
            print(f"  Too short after resample ({len(audio_16k)} < {MIN_SPEECH_SAMPLES}), skipping.")
            return None
        
        segments, _ = stt_model.transcribe(audio_16k, beam_size=1, language="en")
        text = " ".join([seg.text for seg in segments]).strip()
        print(f"  Whisper result: '{text}'")
        return text if len(text) > 1 else None

    async for frame in audio_stream:
        frame_count += 1
        pcm = frame.frame.data.tobytes()
        audio_buffer.append(pcm)
        
        # Count 48kHz samples
        n_samples = len(pcm) // 2  # 16-bit = 2 bytes/sample
        total_samples_48k += n_samples
        
        # RMS amplitude check
        frame_np = np.frombuffer(pcm, dtype=np.int16).astype(np.float32) / 32768.0
        rms = float(np.sqrt(np.mean(frame_np ** 2))) if len(frame_np) > 0 else 0.0
        
        if rms < SILENCE_THRESHOLD:
            silence_samples_48k += n_samples
        else:
            silence_samples_48k = 0
            if not speech_detected:
                speech_detected = True
                print(">>> Speech detected!")
        
        elapsed_sec = total_samples_48k / LIVEKIT_SAMPLE_RATE
        silence_sec = silence_samples_48k / LIVEKIT_SAMPLE_RATE
        
        if frame_count % 300 == 0:
            print(f"  [Audio] frames={frame_count}, elapsed={elapsed_sec:.1f}s, silence={silence_sec:.1f}s, rms={rms:.4f}")
        
        # Flush decision
        should_flush = False
        if elapsed_sec >= MAX_CHUNK_SECONDS:
            print(f"  HARD CUTOFF at {elapsed_sec:.1f}s")
            should_flush = True
        elif speech_detected and silence_sec >= SILENCE_DURATION_FLUSH:
            print(f"  SILENCE FLUSH after {silence_sec:.1f}s of silence")
            should_flush = True
        
        if should_flush and audio_buffer:
            buf_copy = list(audio_buffer)
            audio_buffer.clear()
            total_samples_48k = 0
            silence_samples_48k = 0
            speech_detected = False
            
            text = await asyncio.to_thread(flush_and_transcribe, buf_copy)
            del buf_copy
            
            if text:
                print(f"\n>>> User said: {text}")
                asyncio.create_task(handle_conversation_turn(text))
            else:
                print("  (No meaningful speech in chunk)")


# ----------------------------------------------------------------------------
# Uvicorn / Worker Startup
# ----------------------------------------------------------------------------
# To run both FastAPI and the LiveKit Agent worker in the same event loop, 
# we can use FastAPI's lifespan events.
from contextlib import asynccontextmanager
from livekit.agents.worker import AgentServer

agent_server = None

@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup
    global agent_server
    worker_options = WorkerOptions(
        entrypoint_fnc=simple_agent_entrypoint,
        ws_url=LIVEKIT_URL,
        api_key=LIVEKIT_API_KEY,
        api_secret=LIVEKIT_API_SECRET,
    )
    agent_server = AgentServer.from_server_options(worker_options)
    asyncio.create_task(agent_server.run())
    yield
    # Shutdown
    await agent_server.aclose()

# Update the FastAPI app with the lifespan
app.router.lifespan_context = lifespan
