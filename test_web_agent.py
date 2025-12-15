
import os
import sys
from dotenv import load_dotenv

# Load env vars
load_dotenv()

# Add src to path
sys.path.append(os.path.abspath(os.curdir))

from src.agents.web_agent import WebValidationAgent

def test_web_agent():
    print("--- STARTING WEB AGENT TEST ---")
    
    agent = WebValidationAgent()
    print("Web Agent Initialized.")
    
    name = "Gregory House"
    address = "123 Baker St, Princeton, NJ"
    phone = "609-555-0100"
    npi = "1234567890"
    
    print(f"Testing verify_contact_info for {name}...")
    try:
        result = agent.verify_contact_info(name, address, phone, npi)
        print("--- RESULT ---")
        print(result)
    except Exception as e:
        print(f"CRASH: {e}")
        import traceback
        traceback.print_exc()

if __name__ == "__main__":
    test_web_agent()
