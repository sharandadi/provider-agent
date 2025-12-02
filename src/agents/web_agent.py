import re
import os
import json
from typing import Dict, Any, List, Optional
from duckduckgo_search import DDGS
import requests # <-- New: For targeted scraping
from bs4 import BeautifulSoup # <-- New: For simple HTML parsing

# Try importing OpenAI (needed for the object structure)
try:
    from openai import OpenAI
except ImportError:
    OpenAI = None

class WebValidationAgent:
    """
    Agent 2: The 'Detective'
    Role: Verifies contact info by intelligently generating search queries, 
          analyzing results using LLM synthesis, and executing targeted scrapes.
    """
    
    def __init__(self, api_key: Optional[str] = None):
        """
        Initializes the client, prioritizing GEMINI_API_KEY for quota reasons.
        """
        self.client = None
        
        # --- FIX 1: Prioritize GEMINI_API_KEY over OPENAI_API_KEY ---
        self.api_key = os.environ.get("GEMINI_API_KEY")
        base_url = None
        
        if self.api_key:
            # If using Gemini, set the OpenAI-compatible base URL
            base_url = "https://generativelanguage.googleapis.com/v1beta/openai/"
        else:
            self.api_key = os.environ.get("OPENAI_API_KEY")
        
        if self.api_key and OpenAI:
            # We use the generic OpenAI client class structure for simplicity
            # but rely on the environment key and model name for Gemini compatibility 
            self.client = OpenAI(api_key=self.api_key, base_url=base_url)
        else:
            print("   [Web Agent] Warning: LLM client not initialized. Falling back to simple search.")

        # --- FIX 2: Set Model Name ---
        self.model_name = "gemini-2.5-flash" 


    def fetch_and_parse_url(self, url: str) -> str:
        """
        NEW FEATURE: Safely fetches content from a specific URL for deep research.
        Used when the LLM identifies a promising link in the search snippets.
        """
        print(f"   [Web Agent] 🕸️ Executing targeted scrape on: {url[:50]}...")
        
        try:
            headers = {
                'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36'
            }
            # Set a short timeout for performance
            response = requests.get(url, headers=headers, timeout=5) 
            response.raise_for_status() 

            # Use BeautifulSoup to extract only text content, minimizing token usage
            soup = BeautifulSoup(response.content, 'html.parser')
            
            # Extract main text content, clean up excessive whitespace
            text_content = soup.get_text()
            cleaned_text = re.sub(r'\s+', ' ', text_content).strip()
            
            # Limit the returned text to the first 2000 characters to save LLM tokens
            return cleaned_text[:2000]

        except requests.exceptions.RequestException as e:
            return f"ERROR: Failed to fetch URL ({url}). Reason: {e}"
        except Exception as e:
            return f"ERROR: Parsing failed for URL {url}. Reason: {e}"


    def _generate_queries_with_llm(self, name: str, address: str) -> List[str]:
        """
        Uses LLM to dynamically generate high-quality, varied search queries.
        """
        if not self.client:
            # Fallback to simple hardcoded query if LLM is unavailable
            city = address.split(',')[1].strip() if ',' in address else address.split()[-1]
            return [f"{name} {city} medical practice phone number"]

        print("   [Web Agent] 🧠 Generating search queries using LLM...")
        
        prompt = f"""
        You are an expert search query generator for healthcare provider validation.
        The provider's name is '{name}' and the input address is '{address}'.
        
        Generate a list of three (3) highly effective and varied search queries designed to find the 
        provider's official practice website and current contact information.
        
        RULES: Return ONLY a JSON list of strings. Do not include any other text.
        Example: ["query 1", "query 2", "query 3"]
        """

        try:
            response = self.client.chat.completions.create(
                model=self.model_name, # <-- Use Gemini model
                messages=[{"role": "user", "content": prompt}],
                response_format={"type": "json_object"},
                temperature=0.3
            )
            
            response_data = json.loads(response.choices[0].message.content)
            
            for value in response_data.values():
                if isinstance(value, list) and all(isinstance(item, str) for item in value):
                    return value
            return response_data.get('queries', [f"{name} official website"])
            
        except Exception as e:
            print(f"   [Web Agent Error] LLM query generation failed: {e}. Using fallback query.")
            return [f"{name} {address} official contact"]


    def verify_contact_info(self, name: str, address: str, input_phone: str) -> Dict[str, Any]:
        """
        Orchestrates query generation, search, and final AI synthesis.
        """
        
        clean_input_phone = re.sub(r'\D', '', str(input_phone))
        if len(clean_input_phone) < 7:
            return {"web_verification_status": "Skipped", "reason": "Input phone too short.", "source_url": "N/A", "snippet_match": False}
        
        # 1. AI-Driven Query Generation
        queries = self._generate_queries_with_llm(name, address)
        
        # 2. Code-Driven Search Execution (Data Gathering)
        all_snippets = []
        best_match_url = "N/A"
        all_urls = set() # Track all URLs found for the LLM to potentially scrape
        
        for q in queries:
            try:
                results = DDGS().text(q, max_results=2)
                
                for res in results:
                    all_snippets.append(res['body'])
                    all_urls.add(res['href'])
                    
                    # Immediate code-check for phone match
                    clean_snippet = re.sub(r'\D', '', res['body'])
                    if clean_input_phone in clean_snippet or clean_input_phone[-7:] in clean_snippet:
                        best_match_url = res['href']
            except Exception:
                continue

        # 3. AI-Driven Synthesis (The Final Verdict)
        if not self.client:
             # Fallback to old code logic if LLM synthesis is not available
             return {
                "web_verification_status": "Verified" if best_match_url != "N/A" else "Unverified",
                "reason": f"Phone match found on {best_match_url}" if best_match_url != "N/A" else "LLM required for synthesis.",
                "source_url": best_match_url,
                "snippet_match": best_match_url != "N/A"
            }

        print("   [Web Agent] 🧠 Analyzing snippets and calculating confidence...")
        
        synthesis_prompt = f"""
        Provider Name: {name}
        Input Phone: {input_phone}
        
        You have gathered the following search result snippets from various queries:
        ---
        {chr(10).join(all_snippets)}
        ---
        
        Available Links for deep research (Only use the tool if needed): {list(all_urls)}
        
        TASK: Based ONLY on the snippets, determine the verification status of the INPUT PHONE.
        1. Status: Return 'VERIFIED', 'UNVERIFIED', or 'CONFLICT'.
        2. Confidence: A score (0-100) on how sure you are the phone number is correct.
        3. Reason: Provide the snippet text/source that confirms or denies the number.
        
        If you find a highly relevant link (e.g., a state licensing board or a hospital directory) in the snippets, 
        you may call the `read_url` tool to get the full page text for deeper analysis.
        
        Return ONLY a JSON object with keys: status, confidence, and reason.
        """
        
        # We need to expose the new scraping function as a tool to the LLM
        tools = [
            {
                "type": "function",
                "function": {
                    "name": "read_url",
                    "description": "Fetches the full text content of a specific URL for deep research. Use this if a search snippet is ambiguous or points to a trusted source like a State Medical Board or Hospital.",
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "url": {"type": "string", "description": "The URL to scrape (must be from the available links list)."}
                        },
                        "required": ["url"]
                    }
                }
            }
        ]

        try:
            # First, check if the LLM needs to call the new scrape tool
            response = self.client.chat.completions.create(
                model=self.model_name, # <-- Use Gemini model
                messages=[{"role": "user", "content": synthesis_prompt}],
                tools=tools,
                tool_choice="auto" 
            )

            response_message = response.choices[0].message
            
            # --- Tool Call Handler ---
            if response_message.tool_calls:
                print("   [Web Agent] LLM requested deep scrape via tool call...")
                
                tool_call = response_message.tool_calls[0]
                function_name = tool_call.function.name
                args = json.loads(tool_call.function.arguments)
                
                if function_name == "read_url":
                    scraped_content = self.fetch_and_parse_url(args.get('url'))
                    
                    # Rerun synthesis with the new, richer context
                    synthesis_prompt += f"\n\n--- SCRAPED CONTENT (Full Page) ---\n{scraped_content}"
                    
                    final_response = self.client.chat.completions.create(
                        model=self.model_name, # <-- Use Gemini model
                        messages=[{"role": "user", "content": synthesis_prompt}],
                        response_format={"type": "json_object"},
                        temperature=0.2
                    )
                    
                    verdict = json.loads(final_response.choices[0].message.content)

            else:
                 # If no tool call, run the standard synthesis
                final_response = self.client.chat.completions.create(
                    model=self.model_name, # <-- Use Gemini model
                    messages=[{"role": "user", "content": synthesis_prompt}],
                    response_format={"type": "json_object"},
                    temperature=0.2
                )
                verdict = json.loads(final_response.choices[0].message.content)
            
            
            return {
                "web_verification_status": verdict.get('status', 'UNVERIFIED'),
                "reason": verdict.get('reason', 'LLM synthesis failed to extract reason.'),
                "source_url": best_match_url,
                "snippet_match": verdict.get('status') == 'VERIFIED',
                "llm_confidence": verdict.get('confidence', 0)
            }

        except Exception as e:
            return {"web_verification_status": "Error", "reason": f"LLM Synthesis/Tool Error: {str(e)}", "source_url": best_match_url, "snippet_match": False}