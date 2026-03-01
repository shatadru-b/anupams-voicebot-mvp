# How to Run the Voicebot MVP

## Prerequisites
Before starting, ensure the following files are in place:
1. `anupams_voicebot/.env` (Must contain `GEMINI_API_KEY`, `LIVEKIT_URL`, `LIVEKIT_API_KEY`, and `LIVEKIT_API_SECRET`).
2. `anupams_voicebot/backend/mock_data.xlsx` (Must contain the 'Products' and 'Orders' sheets).
3. Docker Desktop must be open and running on your machine.

## Step 1: Start the Media Server (LiveKit)
Open your first terminal tab and start the Docker containers.
```bash
cd anupams_voicebot
docker-compose up -d
```

## Step 2: Start the Python Backend
Open a second terminal tab to start the FastAPI server and AI pipeline.
```bash
cd anupams_voicebot/backend
# Activate your virtual environment if you are using one
pip install -r requirements.txt
uvicorn main:app --reload
```
(Keep this terminal visible to monitor the Whisper transcriptions and Gemini logs).

## Step 3: Start the Next.js Frontend
Open a third terminal tab to start the user interface.
```bash
cd anupams_voicebot/frontend
npm install
npm run dev
```

## Step 4: Connect and Test
1. Open your browser and navigate to http://localhost:3000.
2. Click the button to connect to the LiveKit room.
3. Grant the browser permission to access your microphone.
4. Speak your query and wait for the synthesized audio response.
