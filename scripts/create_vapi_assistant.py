import os
import requests
import json
from dotenv import load_dotenv

load_dotenv()

def create_assistant():
    print("📞 --- Vapi Assistant Creator ---")
    
    api_key = os.environ.get("VAPI_API_KEY")
    if not api_key:
        api_key = input("Enter your Vapi Private API Key: ").strip()
    
    if not api_key:
        print("❌ Error: API Key is required.")
        return

    url = "https://api.vapi.ai/assistant"
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json"
    }
    
    # Base Configuration for the Provider Agent
    payload = {
        "name": "Provider Verification Agent",
        "voice": {
            "provider": "11labs",
            "voiceId": "burt", # A nice male voice, changeable
            "stability": 0.5,
            "similarityBoost": 0.75
        },
        "model": {
            "provider": "openai",
            "model": "gpt-4o-mini",
            "messages": [
                {
                    "role": "system",
                    "content": "You are a helpful, professional assistant for a Healthcare Provider Network. You notify providers about their application status. Be polite, concise, and professional."
                }
            ]
        },
        "transcriber": {
            "provider": "deepgram",
            "model": "nova-2",
            "language": "en"
        },
        "firstMessage": "Hello, this is the Provider Network calling."
    }
    
    print("\nCreating Assistant with config...")
    try:
        response = requests.post(url, headers=headers, json=payload)
        response.raise_for_status()
        data = response.json()
        
        assistant_id = data.get('id')
        print("\n✅ Success! Assistant Created.")
        print(f"🆔 Assistant ID: {assistant_id}")
        print("\n--> Add this to your .env file:")
        print(f"VAPI_ASSISTANT_ID={assistant_id}")
        
    except Exception as e:
        print(f"\n❌ Failed to create assistant: {e}")
        if hasattr(e, 'response') and e.response:
            print("Response:", e.response.text)

if __name__ == "__main__":
    create_assistant()
