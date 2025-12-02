import os
import autogen
from dotenv import load_dotenv

load_dotenv()

api_key = os.environ.get("GEMINI_API_KEY")
if not api_key:
    print("Error: GEMINI_API_KEY not found in environment.")
    exit(1)

config_list = [
    {
        "model": "gemini-2.5-flash",
        "api_key": api_key,
        "base_url": "https://generativelanguage.googleapis.com/v1beta/openai/",
        "api_type": "openai"
    }
]

llm_config = {
    "config_list": config_list,
    "timeout": 120,
}

print("Initializing AutoGen AssistantAgent...")
assistant = autogen.AssistantAgent(
    name="test_agent",
    llm_config=llm_config,
    system_message="You are a test agent. Just say 'AutoGen is working'."
)

user_proxy = autogen.UserProxyAgent(
    name="user_proxy",
    human_input_mode="NEVER",
    max_consecutive_auto_reply=1,
    code_execution_config=False
)

print("Initiating chat...")
try:
    user_proxy.initiate_chat(
        assistant,
        message="Hello, are you working?"
    )
    print("\nChat completed successfully.")
except Exception as e:
    print(f"\nChat failed: {e}")
