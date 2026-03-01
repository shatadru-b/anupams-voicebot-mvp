"use client";

import { useState } from "react";
import {
    LiveKitRoom,
    RoomAudioRenderer,
    useLocalParticipant,
} from "@livekit/components-react";

export default function Page() {
    const [token, setToken] = useState("");
    const [connecting, setConnecting] = useState(false);

    // For localhost, LiveKit standard port is 7880
    const liveKitUrl = process.env.NEXT_PUBLIC_LIVEKIT_URL || "ws://localhost:7880";

    const connectToRoom = async () => {
        try {
            setConnecting(true);
            // Calls our local FastAPI backend
            const res = await fetch("http://localhost:8000/api/token?participant_name=user1");
            if (!res.ok) {
                throw new Error("Failed to fetch token from backend");
            }
            const data = await res.json();
            setToken(data.token);
        } catch (error) {
            console.error("Connection error:", error);
        } finally {
            setConnecting(false);
        }
    };

    if (!token) {
        return (
            <div style={{ padding: "40px", fontFamily: "sans-serif" }}>
                <h1>E-Commerce Voicebot MVP</h1>
                <button
                    onClick={connectToRoom}
                    disabled={connecting}
                    style={{ padding: "10px 20px", fontSize: "16px" }}
                >
                    {connecting ? "Connecting..." : "Connect Microphone"}
                </button>
            </div>
        );
    }

    return (
        <div style={{ padding: "40px", fontFamily: "sans-serif" }}>
            <h2>Connected to Voicebot Room</h2>

            <LiveKitRoom
                video={false}
                audio={true}
                token={token}
                serverUrl={liveKitUrl}
                connect={true}
                onDisconnected={() => setToken("")}
            >
                <RoomAudioRenderer />
                <div style={{ marginTop: "20px" }}>
                    <MicrophoneToggleButton />
                    <button
                        onClick={() => setToken("")}
                        style={{ padding: "10px 20px", fontSize: "16px", marginLeft: "10px" }}
                    >
                        Disconnect
                    </button>
                </div>
            </LiveKitRoom>
        </div>
    );
}

// A simple HTML button to toggle the microphone
function MicrophoneToggleButton() {
    const { localParticipant } = useLocalParticipant();
    const [isMuted, setIsMuted] = useState(false);

    const toggleMic = async () => {
        if (!localParticipant) return;
        try {
            if (isMuted) {
                await localParticipant.setMicrophoneEnabled(true);
                setIsMuted(false);
            } else {
                await localParticipant.setMicrophoneEnabled(false);
                setIsMuted(true);
            }
        } catch (err) {
            console.error("Error toggling microphone:", err);
        }
    };

    return (
        <button
            onClick={toggleMic}
            style={{ padding: "10px 20px", fontSize: "16px" }}
        >
            {isMuted ? "Unmute Microphone" : "Mute Microphone"}
        </button>
    );
}
