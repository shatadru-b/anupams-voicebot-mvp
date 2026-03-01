import os
import google.generativeai as genai
from dotenv import load_dotenv

load_dotenv()

# Configure Gemini
api_key = os.getenv("GEMINI_API_KEY")
if api_key and api_key != "your_gemini_api_key_here":
    genai.configure(api_key=api_key)
else:
    print("Warning: valid GEMINI_API_KEY not found in .env")

# Initialize the model instance to be reused
# Using gemini-2.5-flash as requested for fast, low-latency text generation
model = genai.GenerativeModel('gemini-2.5-flash')

def generate_response(user_transcription: str, context_data: str) -> str:
    """Sends the user transcription and the Excel data context to Gemini and returns the response."""
    
    system_prompt = f"""You are a helpful e-commerce voicebot assistant.
You must keep your responses extremely concise and brief, as they will be spoken aloud to the user over a real-time voice call.

IMPORTANT RULES:
1. Do NOT hallucinate products or orders.
2. ONLY answer based on the provided Excel Context Data below.
3. If the user asks about something not in the context data, explicitly state that you don't know or don't have that information.

--- EXCEL CONTEXT DATA ---
{context_data}
--------------------------
"""
    
    # We construct the prompt manually to keep it stateless as requested for the MVP.
    prompt = f"{system_prompt}\nUser Query: {user_transcription}\nBot Response:"
    
    try:
        response = model.generate_content(prompt)
        return response.text.strip()
    except Exception as e:
        print(f"Error generating Gemini response: {e}")
        return "I'm sorry, I encountered an error processing your request."
