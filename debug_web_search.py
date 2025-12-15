import os
import sys
from src.agents.web_agent import WebValidationAgent

# Set up environment (you might need to run this with your API keys set in shell)
# os.environ["OPENAI_API_KEY"] = "..." 

def debug_search():
    print("--- Starting Web Agent Debug ---")
    agent = WebValidationAgent()
    
    name = "Matthew D Gilman"
    address = "55 Fruit Street FND 202, Boston, MA 02114"
    specialty = "Radiology - Body Imaging"
    
    print(f"Target: {name}, {specialty}, {address}")
    
    # Run the discovery phase
    # Hack: I want to see candidates, but the method only returns best_url.
    # I will rely on the agent's internal print statements or modify/subclass it.
    # Actually, I'll just check what the agent found by reading the output of the previous run (it printed "Searching for...")
    # But to be sure, I'll copy the search logic here or trust my upcoming fix.
    
    best_url, queries = agent.discover_authoritative_url(name, address, specialty=specialty)
    
    print("\n--- Summary ---")
    print(f"Queries Used: {queries}")
    print(f"Best URL Found: {best_url}")

if __name__ == "__main__":
    debug_search()
