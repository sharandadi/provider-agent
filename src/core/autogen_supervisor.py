import os
import json
import time 
from typing import Dict, Any, Annotated, Optional, List
import autogen
import pandas as pd
from src.agents.npi_agent import NPIAgent
from src.agents.web_agent import WebValidationAgent
from src.agents.ocr_agent import OCRAgent
from src.agents.maps_agent import MapsValidationAgent
from src.models import ComprehensiveProviderInput
from thefuzz import fuzz
from functools import lru_cache 

try:
    from langfuse.decorators import observe
    from langfuse import Langfuse
    langfuse = Langfuse() 
except ImportError:
    def observe(*args, **kwargs):
        def decorator(func):
            return func
        return decorator
    print("Warning: Langfuse not imported. Check observability dependencies.")

# Global definitions needed by the supervisor logic
GEMINI_MODEL_NAME = "gemini-2.5-flash"
FALLBACK_MODEL_NAME = "gpt-4o-mini" # Fallback if Gemini is not available

class AutoGenSupervisor:
    @lru_cache(maxsize=128)
    def cached_npi_lookup(self, npi_number: str) -> Dict[str, Any]:
        """Wrapper for NPI lookup with caching."""
        return self.npi_agent.lookup_by_npi(npi_number)

    @lru_cache(maxsize=128)
    def cached_maps_validation(self, address_key: str, zip_code: str) -> Dict[str, Any]:
        """Wrapper for Maps validation with caching."""
        return self.maps_agent.validate_address(address_key.split('|')[0], zip_code)
    
    def __init__(self):
        self.npi_agent = NPIAgent()
        self.web_agent = WebValidationAgent()
        self.ocr_agent = OCRAgent()
        self.maps_agent = MapsValidationAgent() 
        
        # --- FIX 1: Prioritize GEMINI API Key from environment ---
        # Get keys safely
        gemini_key = os.environ.get("GEMINI_API_KEY")
        openai_key = os.environ.get("OPENAI_API_KEY")
        
        # Determine which key/model to use
        if gemini_key:
            self.api_key = gemini_key
            self.model_to_use = GEMINI_MODEL_NAME
            print(f"   [Supervisor Init] Using Gemini API ({self.model_to_use}).")
        elif openai_key:
            self.api_key = openai_key
            self.model_to_use = FALLBACK_MODEL_NAME
            print(f"   [Supervisor Init] Using OpenAI Fallback API ({self.model_to_use}).")
        else:
            self.api_key = "MOCK_KEY"
            self.model_to_use = FALLBACK_MODEL_NAME
            print("   [Supervisor Init] ERROR: No valid API key found.")


        # --- FIX 2: Autogen Configuration Update (Force Model and Key) ---
        # Autogen configuration must match the model being used.
        config_entry = {
            "model": self.model_to_use, 
            "api_key": self.api_key
        }
        
        # CRITICAL: Set base_url for Gemini to avoid hitting OpenAI servers
        if self.model_to_use == GEMINI_MODEL_NAME:
            config_entry["base_url"] = "https://generativelanguage.googleapis.com/v1beta/openai/"
            config_entry["api_type"] = "openai" # Explicitly tell autogen to use openai client style
        
        print(f"   [DEBUG] Model: '{self.model_to_use}' vs Expected: '{GEMINI_MODEL_NAME}'")
        print(f"   [DEBUG] Config Entry: {config_entry}")

        self.config_list = [config_entry]
        
        # This generic configuration structure is what Autogen expects for the LLM
        self.llm_config = {
            "config_list": self.config_list,
            "timeout": 120,
            # We keep 'client' generic, relying on autogen to choose the right connector
            # based on the model name and installed packages (autogen[gemini]).
        }

    @observe(name="validate_provider_workflow")
    def validate_provider(self, provider_input: Dict[str, Any], pdf_path: str = None) -> Dict[str, Any]:
        
        try:
            structured_input = ComprehensiveProviderInput(**provider_input)
            clean_input_json = structured_input.model_dump_json(indent=2)
        except Exception as e:
            return {"status": "Error", "message": f"Input Validation Failed: {str(e)}"}
        
        # --- PHASE 1: CODE-DRIVEN PARALLEL EXECUTION (Using Cache) ---
        
        npi_data = self.cached_npi_lookup(structured_input.demographics.npi)

        primary_location = structured_input.locations[0] if structured_input.locations else None
        maps_data = None
        if primary_location:
            address_key = f"{primary_location.street}|{primary_location.zip_code}"
            maps_data = self.cached_maps_validation(address_key, primary_location.zip_code)
        
        pdf_data = self.ocr_agent.extract_data(pdf_path, use_llm=True) if pdf_path else None
        
        # --- PHASE 2: CODE-BASED CONFLICT CHECK (Fast Win) ---
        
        name_to_match = structured_input.demographics.first_name.lower() + ' ' + structured_input.demographics.last_name.lower()
        npi_official_name = npi_data.get('official_name', '').lower() if npi_data and isinstance(npi_data, dict) else '' 
        name_score = fuzz.ratio(npi_official_name, name_to_match) 

        maps_verified = maps_data and maps_data.get('verdict') == 'VERIFIED_ROOFTOP'

        if npi_data and npi_data.get('is_active') and name_score > 95 and maps_verified:
            return {
                "status": "AUTO-VERIFIED (Golden Check)", 
                "confidence": "100%", 
                "reason": "Name, Active Status (NPPES), and Location (Maps) all confirmed via code logic.",
                "npi_data": npi_data,
                "maps_data": maps_data,
                "input_data": structured_input.model_dump()
            }

        # --- PHASE 3: LLM INTERVENTION (AutoGen) ---
        
        print("\n--- Ambiguity detected. Invoking AutoGen Supervisor for Reasoning ---")
        
        # Prepare context for the LLM
        initial_context = {
            "input_data": structured_input.model_dump(),
            "npi_initial_check": npi_data,
            "pdf_data_extracted": pdf_data if isinstance(pdf_data, dict) else "N/A",
            "maps_validation": maps_data 
        }

        user_proxy = autogen.UserProxyAgent(
            name="Admin",
            human_input_mode="NEVER",
            max_consecutive_auto_reply=10,
            is_termination_msg=lambda x: x.get("content", "").rstrip().endswith("TERMINATE"),
            code_execution_config={"work_dir": "coding", "use_docker": False},
        )

        validator = autogen.AssistantAgent(
            name="Validator_Agent",
            llm_config=self.llm_config,
            system_message=f"""You are a Healthcare Data Validator. 
            Your goal is to resolve conflicts and synthesize a final verification verdict.
            
            Initial Code Findings: {json.dumps(initial_context, indent=2, default=str)}
            
            YOUR TASK:
            1. Analyze discrepancies between the NPI, MAPS, and Input data.
            2. Calculate the final confidence level (0-100) based on source agreement.
            3. Synthesize the confidence level (0-100) and provide a final status (VERIFIED/NEEDS_REVIEW/REJECTED).
            4. End your final response with a single JSON block containing the 'confidence' and 'final_verdict' fields.
            
            When finished, reply 'TERMINATE'."""
        )

        # We must re-register the tools here for the LLM's function calling logic to work
        # The tools now return the cached results immediately.

        @observe(name="tool_check_npi")
        @user_proxy.register_for_execution()
        @validator.register_for_llm(description="Check CMS NPI Registry (Data already available in initial context)")
        def check_npi(npi_number: Annotated[str, "The 10-digit NPI ID"]) -> str:
            # We skip sleep here because the cache is fast, but if we retry in the NPI Agent itself, it helps.
            return json.dumps(self.cached_npi_lookup(npi_number), default=str)

        @observe(name="tool_read_pdf")
        @user_proxy.register_for_execution()
        @validator.register_for_llm(description="Read Scanned Credential PDF (Data already available in initial context)")
        def read_pdf(path: Annotated[str, "Path to the PDF file"]) -> str:
            return str(self.ocr_agent.extract_data(path, use_llm=True)) 

        # Start the Conversation
        chat_message = f"Start validation. Resolve the conflicts using the initial context."
        
        # --- RATE LIMIT FIX: Add mandatory sleep before conversation start ---
        print("   [Supervisor] Waiting 1 second to respect API rate limits...")
        time.sleep(1) 
        
        # Start the Conversation with Retry Logic
        max_retries = 3
        success = False
        
        # Enforce Base URL via Environment Variable as a safety net
        if self.model_to_use == GEMINI_MODEL_NAME:
            os.environ["OPENAI_BASE_URL"] = "https://generativelanguage.googleapis.com/v1beta/openai/"
        
        for attempt in range(max_retries):
            try:
                user_proxy.initiate_chat(validator, message=chat_message)
                success = True
                break
            except Exception as e:
                error_str = str(e)
                # Check for Rate Limit (429) or Quota issues
                if "429" in error_str or "Resource Exhausted" in error_str or "quota" in error_str.lower():
                    if attempt < max_retries - 1:
                        wait_time = 10 * (2 ** attempt) # Exponential backoff: 10s, 20s, 40s
                        print(f"   [Supervisor] Rate Limit hit (429). Retrying in {wait_time}s...")
                        time.sleep(wait_time)
                    else:
                        print(f"   [Supervisor] Rate Limit persisted after {max_retries} retries.")
                else:
                    # Non-retryable error (e.g. Auth error, Bad Request)
                    print(f"   [Supervisor] AutoGen Error: {e}")
                    break
        
        # Clean up env var to avoid side effects
        if self.model_to_use == GEMINI_MODEL_NAME:
            os.environ.pop("OPENAI_BASE_URL", None)

        if not success:
             return {
                "status": "NEEDS_REVIEW",
                "confidence": 0,
                "reason": "LLM Validation Failed: API Rate Limits or Connection Error.",
                "input_data": structured_input.model_dump()
            }
        
        # --- PHASE 4: EXTRACT LLM VERDICT ---
        final_message = user_proxy.chat_messages[validator][-1]['content']
        
        try:
            json_match = final_message.rsplit('```json', 1)[-1].rsplit('```', 1)[0]
            verdict = json.loads(json_match)
            verdict['status'] = verdict.pop('final_verdict', 'NEEDS_REVIEW')
        except Exception:
            verdict = {"status": "NEEDS_REVIEW", "confidence": 50, "reason": "LLM output unparseable."}

        return {
            "status": verdict['status'],
            "confidence": verdict['confidence'],
            "reason": final_message,
            "input_data": structured_input.model_dump()
        }