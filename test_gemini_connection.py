import os
from openai import OpenAI
from dotenv import load_dotenv

load_dotenv()

api_key = os.environ.get("GEMINI_API_KEY")
if not api_key:
    print("Error: GEMINI_API_KEY not found in environment.")
    exit(1)

print(f"Testing Gemini API with key: {api_key[:5]}...{api_key[-5:]}")

client = OpenAI(
    api_key=api_key,
    base_url="https://generativelanguage.googleapis.com/v1beta/openai/"
)

try:
    response = client.chat.completions.create(
        model="gemini-2.5-flash",
        messages=[
            {"role": "system", "content": "You are a helpful assistant."},
            {"role": "user", "content": "Hello, say 'Gemini is working' if you can hear me."}
        ]
    )
    print("\nSuccess! Response:")
    print(response.choices[0].message.content)
except Exception as e:
    print(f"\nFailed: {e}")
