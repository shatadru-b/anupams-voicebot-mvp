"use client";

import { useState, useEffect, useRef } from "react";
import {
  LiveKitRoom,
  RoomAudioRenderer,
  useVoiceAssistant,
  BarVisualizer,
} from "@livekit/components-react";
import "@livekit/components-styles";

interface ConversationEntry {
  role: string;
  text: string;
  timestamp: number;
}

export default function Home() {
  const [token, setToken] = useState("");
  const [connecting, setConnecting] = useState(false);
  const [conversation, setConversation] = useState<ConversationEntry[]>([]);

  const connectToVoiceBot = async () => {
    try {
      setConnecting(true);
      setConversation([]);
      const res = await fetch("http://127.0.0.1:8000/api/token?participant_name=user1");
      if (!res.ok) throw new Error("Failed to fetch token");
      const data = await res.json();
      setToken(data.token);
    } catch (err) {
      console.error(err);
      alert("Failed to connect to backend. Is the FastAPI server running?");
    } finally {
      setConnecting(false);
    }
  };

  // Poll the backend for conversation updates every second
  useEffect(() => {
    if (!token) return;
    const interval = setInterval(async () => {
      try {
        const res = await fetch("http://127.0.0.1:8000/api/conversation");
        if (res.ok) {
          const data = await res.json();
          setConversation(data);
        }
      } catch {
        // ignore polling errors
      }
    }, 1000);
    return () => clearInterval(interval);
  }, [token]);

  return (
    <main className="flex min-h-screen flex-col items-center justify-center p-12 bg-zinc-950 text-white">
      <h1 className="text-4xl font-bold mb-8">E-Commerce Voicebot MVP</h1>

      {!token ? (
        <button
          onClick={connectToVoiceBot}
          disabled={connecting}
          className="px-6 py-3 bg-blue-600 hover:bg-blue-700 rounded-lg font-semibold transition-colors disabled:opacity-50"
        >
          {connecting ? "Connecting..." : "Connect Microphone"}
        </button>
      ) : (
        <div className="flex flex-col items-center gap-6 w-full max-w-2xl">
          {/* Connection status */}
          <div className="flex flex-col items-center gap-4 p-6 border border-zinc-800 rounded-xl bg-zinc-900/50 w-full">
            <p className="text-green-400 font-medium">🎙️ Connected — speak now!</p>

            <LiveKitRoom
              token={token}
              serverUrl="ws://127.0.0.1:7880"
              connect={true}
              audio={true}
              video={false}
            >
              <RoomAudioRenderer />
              <VoiceAssistantVisualizer />
            </LiveKitRoom>

            <button
              onClick={() => { setToken(""); setConversation([]); }}
              className="px-4 py-2 mt-2 bg-red-600 hover:bg-red-700 rounded-lg text-sm transition-colors"
            >
              Disconnect
            </button>
          </div>

          {/* Conversation log panel */}
          <div className="w-full border border-zinc-800 rounded-xl bg-zinc-900/50 p-4 max-h-96 overflow-y-auto">
            <h2 className="text-sm font-semibold text-zinc-400 mb-3">Conversation Log</h2>
            {conversation.length === 0 ? (
              <p className="text-zinc-600 text-sm italic">Speak into your microphone to see the conversation here...</p>
            ) : (
              <div className="flex flex-col gap-3">
                {conversation.map((entry, i) => (
                  <div
                    key={i}
                    className={`flex flex-col gap-1 p-3 rounded-lg ${entry.role === "user"
                        ? "bg-blue-900/30 border border-blue-800/50 ml-8"
                        : "bg-green-900/30 border border-green-800/50 mr-8"
                      }`}
                  >
                    <span className={`text-xs font-bold ${entry.role === "user" ? "text-blue-400" : "text-green-400"
                      }`}>
                      {entry.role === "user" ? "👤 You" : "🤖 Bot"}
                    </span>
                    <span className="text-sm text-zinc-200">{entry.text}</span>
                  </div>
                ))}
              </div>
            )}
          </div>
        </div>
      )}
    </main>
  );
}

function VoiceAssistantVisualizer() {
  const { state, audioTrack } = useVoiceAssistant();

  return (
    <div className="flex flex-col items-center gap-4 mt-2">
      <p className="text-sm text-zinc-400">Agent Status: <span className="font-mono text-zinc-300">{state}</span></p>
      <div className="h-20 w-56 bg-black rounded-lg overflow-hidden border border-zinc-800 p-2">
        <BarVisualizer
          state={state}
          barCount={7}
          trackRef={audioTrack}
          className="h-full w-full"
        />
      </div>
    </div>
  );
}
