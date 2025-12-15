import os
import json
import time 
from typing import Dict, Any, Annotated, Optional, List
import autogen
import pandas as pd
from src.agents.npi_agent import NPIAgent
from src.agents.web_agent import WebValidationAgent
from src.agents.ocr_agent import OCRAgent
from src.utils import normalize_provider_name # <-- NEW IMPORT
from src.agents.maps_agent import MapsValidationAgent
from src.agents.data_processing_agent import DataProcessingAgent # <-- NEW IMPORT
from src.models import ComprehensiveProviderInput
from src.core.cache_manager import CACHE # <-- NEW: Persistent Cache
from thefuzz import fuzz

# --- OBSERVABILITY (Langfuse) ---
from langfuse import observe
from langfuse import Langfuse
# Initialize to check/warn but don't crash if keys missing (SDK handles it gracefully usually, 
# but we want to be sure imports work)

# Global definitions needed by the supervisor logic
GEMINI_MODEL_NAME = "gemini-2.5-flash"
FALLBACK_MODEL_NAME = "gpt-4o-mini" # Fallback if Gemini is not available

# --- SHARED AGENTS & CACHE (Module Level for Thread Safety) ---
_SHARED_NPI_AGENT = NPIAgent()
_SHARED_MAPS_AGENT = MapsValidationAgent()

# REPLACED @lru_cache with Persistent Cache Logic

def cached_npi_lookup(npi_number: str) -> Dict[str, Any]:
    """Module-level wrapper for NPI lookup with PERSISTENT shared caching."""
    cache_key = f"npi_{npi_number}"
    
    # Check Disk Cache
    cached = CACHE.get(cache_key)
    if cached:
        # print(f"[Cache Hit] NPI {npi_number}")
        return cached
    
    # Fetch Live
    result = _SHARED_NPI_AGENT.lookup_by_npi(npi_number)
    
    # Save to Disk Cache
    if result and not result.get("error"):
        CACHE.set(cache_key, result)
        
    return result

def cached_maps_validation(address_key: str, zip_code: str) -> Dict[str, Any]:
    """Module-level wrapper for Maps validation with PERSISTENT shared caching."""
    # address_key format: "Street Address|ZipCode"
    cache_key = f"maps_{address_key.replace('|', '_')}_{zip_code}"
    
    # Check Disk Cache
    cached = CACHE.get(cache_key)
    if cached:
        # print(f"[Cache Hit] Maps {address_key}")
        return cached

    # Fetch Live
    street = address_key.split('|')[0]
    result = _SHARED_MAPS_AGENT.validate_address(street, zip_code)
    
    # Save to Disk Cache
    if result:
        CACHE.set(cache_key, result)
        
    return result


class AutoGenSupervisor:
    
    def __init__(self):
        # Local agents for non-cached operations
        self.web_agent = WebValidationAgent()
        self.ocr_agent = OCRAgent()
        self.cleaner_agent = DataProcessingAgent() # <-- Initialize Cleaner
        
        # --- FIX 1: Prioritize GEMINI API Key from environment ---
        # Get keys safely
        gemini_key = os.environ.get("GEMINI_API_KEY")
        openai_key = os.environ.get("OPENAI_API_KEY")
        
        # Determine which key/model to use
        if gemini_key:
            self.api_key = gemini_key
            self.model_to_use = GEMINI_MODEL_NAME
        elif openai_key:
            self.api_key = openai_key
            self.model_to_use = FALLBACK_MODEL_NAME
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
        
        self.config_list = [config_entry]
        
        # This generic configuration structure is what Autogen expects for the LLM
        self.llm_config = {
            "config_list": self.config_list,
            "timeout": 120,
        }

    @observe(name="validate_provider_workflow")
    def validate_provider(self, provider_input: Dict[str, Any], pdf_path: str = None) -> Dict[str, Any]:
        
        # 0. Intelligent Data Cleaning
        try:
            # Use LLM to fix structural issues, typos, or mixed fields before validation starts.
            clean_input_dict = self.cleaner_agent.clean_record_with_llm(provider_input)
            
            # Map back to our expected input structure if the LLM changed keys significantly, 
            # or rely on the agent to return compatible keys (our prompt asked for specific keys).
            # We merge cleaning results back into original to preserve extra fields but overwrite cleaned ones.
            provider_input.update(clean_input_dict)
            
            # Ensure nested structure for Pydantic if flat keys were returned
            if 'demographics' in provider_input:
                 provider_input['demographics']['first_name'] = clean_input_dict.get('first_name') or provider_input['demographics'].get('first_name')
                 provider_input['demographics']['last_name'] = clean_input_dict.get('last_name') or provider_input['demographics'].get('last_name')
                 provider_input['demographics']['npi'] = clean_input_dict.get('npi') or provider_input['demographics'].get('npi')
                 provider_input['demographics']['contact_phone'] = clean_input_dict.get('contact_phone') or provider_input['demographics'].get('contact_phone')
            
            # Fix Address Mapping (Critical for Maps/Web Agent)
            if 'locations' in provider_input and len(provider_input['locations']) > 0:
                 # Update the primary location
                 provider_input['locations'][0]['street'] = clean_input_dict.get('street_address') or provider_input['locations'][0].get('street')
                 provider_input['locations'][0]['city'] = clean_input_dict.get('city') or provider_input['locations'][0].get('city')
                 provider_input['locations'][0]['state'] = clean_input_dict.get('state') or provider_input['locations'][0].get('state')
                 provider_input['locations'][0]['zip_code'] = clean_input_dict.get('zip_code') or provider_input['locations'][0].get('zip_code')
        except Exception as e:
            print(f"   [Supervisor] ⚠️ Data Cleaning Failed: {e}. Proceeding with raw input.")
            # Fallback: Do nothing, use original provider_input
        
        try:
            structured_input = ComprehensiveProviderInput(**provider_input)
        except Exception as e:
            return {"status": "Error", "message": f"Input Validation Failed: {str(e)}"}
        
        # --- PHASE 1: CODE-DRIVEN PARALLEL EXECUTION (Using Persistent Cache) ---
        
        # Use module-level cached functions
        npi_data = cached_npi_lookup(structured_input.demographics.npi)

        primary_location = structured_input.locations[0] if structured_input.locations else None
        maps_data = None
        if primary_location:
            address_key = f"{primary_location.street}|{primary_location.zip_code}"
            maps_data = cached_maps_validation(address_key, primary_location.zip_code)
        
        
        # --- WEB VALIDATION (ScrapeGraph) ---
        # Run this in parallel conceptually (or just sequential here for simplicity)
        print(f"   [Supervisor] 🌍 Running Web Agent via ScrapeGraph...")
        web_data = {}
        try:
            # Construct address string
            addr_str = f"{primary_location.street}, {primary_location.city}, {primary_location.state}" if primary_location else ""
            
            # Robust Name Construction (Using Utility)
            fname = structured_input.demographics.first_name or ""
            lname = structured_input.demographics.last_name or ""
            raw_full_name = f"{fname} {lname}".strip()
            
            # Normalize it!
            clean_name = normalize_provider_name(raw_full_name)
            
            # Fallback if name is missing or empty after cleaning
            if not clean_name and structured_input.demographics.npi:
                clean_name = f"NPI {structured_input.demographics.npi}"
            
            web_data = self.web_agent.verify_contact_info(
                name=clean_name,
                address=addr_str,
                input_phone=structured_input.demographics.contact_phone,
                npi=structured_input.demographics.npi, # <-- Pass NPI for better search
                specialty=(structured_input.professional_details.specialties[0] if structured_input.professional_details.specialties else None) # <-- Fixed Attribute Access
            )
        except Exception as e:
            print(f"   [Supervisor] Web Agent Failed: {e}")
            web_data = {"error": str(e)}

        pdf_data = self.ocr_agent.extract_data(pdf_path, use_llm=True) if pdf_path else None
        
        # --- PHASE 2: CODE-BASED CONFLICT CHECK (Fast Win) ---
        
        name_to_match = structured_input.demographics.first_name.lower() + ' ' + structured_input.demographics.last_name.lower()
        npi_official_name = npi_data.get('official_name', '').lower() if npi_data and isinstance(npi_data, dict) else '' 
        name_score = fuzz.ratio(npi_official_name, name_to_match) 
        
        # Logic fix: Ensure npi_data is valid before checking 'is_active'
        npi_active = npi_data.get('is_active') if npi_data else False
        maps_verified = maps_data and maps_data.get('verdict') == 'VERIFIED_ROOFTOP'
        
        # Strict: Web match helps but isn't strictly required for "Golden Check" yet unless we want it to be.
        # For now, let's keep Golden Check fast (NPI+Maps).
        
        if npi_active and name_score > 90 and maps_verified:
            return {
                "status": "AUTO-VERIFIED (Golden Check)", 
                "confidence": 100, 
                "reason": "Name, Active Status (NPPES), and Location (Maps) all confirmed via code logic.",
                "npi_data": npi_data,
                "maps_data": maps_data,
                "web_data": web_data, # Return it even if auto-verified
                "input_data": structured_input.model_dump()
            }

        # --- PHASE 3: LLM INTERVENTION (AutoGen) ---
        
        # Prepare context for the LLM
        initial_context = {
            "input_data": structured_input.model_dump(),
            "npi_initial_check": npi_data,
            "web_scrape_verification": web_data, # <-- ADDED
            "pdf_data_extracted": pdf_data if isinstance(pdf_data, dict) else "N/A",
            "maps_validation": maps_data 
        }

        user_proxy = autogen.UserProxyAgent(
            name="Admin",
            human_input_mode="NEVER",
            max_consecutive_auto_reply=10,
            is_termination_msg=lambda x: x.get("content", "").rstrip().endswith("TERMINATE"),
            code_execution_config={
                "work_dir": "coding", 
                "use_docker": False,
                # FIX: Explicitly restrict execution to avoid trying to run JSON blocks
                # We only want to execute valid tool codes or python scripts if any are generated.
                # 'json' is often misidentified as a language to run by the executor if not filtered.
                # (Note: Autogen's default Executor might need 'executor' key for newer versions, 
                # but 'messages' filtering or language check is implicit. 
                # We can set specific languages if supported or rely on the fact that standard executor 
                # shouldn't execute json unless it thinks it is unknown code).
                # A safer way in recent AutoGen is usually effectively handled by not registering 
                # a json executor, but here we likely just need to ensure the prompt doesn't confuse it.
                # However, cleaner fix:
            },
        )
        
        # Override the default executor selection to be stricter if needed, but for now, 
        # let's try to just prevent the UserProxy from treating the final JSON as code.
        # We can do this by instructing the LLM to wrap JSON in specific non-executable blocks 
        # OR we can just ignore execution errors on the last turn.
        
        # ACTUALLY BETTER FIX: 
        # The prompt asks for ```json. The UserProxy sees code block.
        # We should disable code execution for the final turn or ensure the executor ignores "json" language.
        # In current AutoGen, we can't easily filter languages in the simple dict config without custom classes.
        # So we will change the prompt to NOT use a code block for the JSON, or assume the error is benign 
        # if it occurs on the step before TERMINATE.
        
        # Let's try to disable execution for unknown languages by relying on the default behavior 
        # but the error comes from "unknown language json". 
        # This implies it TRIES to find an executor for "json".
        
        # We will use a custom UserProxyAgent that overrides `run_code` or `execute_code_blocks`?
        # Simpler: Update the prompt to use a different format OR valid python dict? 
        # NO, prompt says JSON.
        
        # Let's modify the Prompt to say "Return the JSON block" but maybe wrap it in a text block?
        # OR just handle the exception in the supervisor loop? No, AutoGen crashes inside `initiate_chat`.
        
        # PROPOSED FIX: Turn off code execution for the UserProxy entirely?
        # NO, we need it for Tool Execution (if tools are executed by code).
        # Wait, we are using `register_for_execution` which uses `execute_function` logic, NOT `execute_code` logic.
        # If we are using Function Calling (tools), we might NOT need `code_execution_config` at all 
        # unless we expect the LLM to write Python scripts.
        # The tools `check_npi` etc are registered functions.
        
        # Let's TRY disabling code execution config (set to False) and solely rely on function calling.
        # If the LLM is writing python code to run tools, we need it. 
        # But `register_for_llm` implies native function calling.
        
        user_proxy = autogen.UserProxyAgent(
            name="Admin",
            human_input_mode="NEVER",
            max_consecutive_auto_reply=10,
            is_termination_msg=lambda x: x.get("content", "").rstrip().endswith("TERMINATE"),
            # FIX: Disable code execution (script running). We only want Function Calling.
            # This prevents it from trying to 'run' the JSON code block.
            code_execution_config=False, 
        )

        validator = autogen.AssistantAgent(
            name="Validator_Agent",
            llm_config=self.llm_config,
            system_message=f"""You are a Healthcare Data Validator. 
            Your goal is to resolve conflicts and synthesize a final verification verdict into a PROFESSIONAL ADMINISTRATOR REPORT.
            
            Initial Code Findings: {json.dumps(initial_context, indent=2, default=str)}
            
            YOUR TASK:
            1. Analyze discrepancies between the NPI, MAPS, WEB SEARCH, and Input data.
            2. Produce a STRUCTURED REPORT in Markdown format.
            3. End with a JSON block for the final verdict.

            REPORT FORMAT (Strict Markdown):
            
            ## 📋 Executive Summary
            [A clear, 1-2 sentence summary of the provider's status.]

            ## 🔍 Data Source Analysis
            - **NPI Registry**: [Status] - [Key details or mismatches]
            - **Web/Online Presence**: [Status] - [Website found? Phone match?]
            - **Address Verification**: [Status] - [Notes on location validity]
            - **Credentials**: [Status] - [Notes on PDF or license]

            ## ⚖️ Discrepancy Reconciliation
            [Explain how you resolved any conflicts. E.g., 'Official Name differs slightly but matches phonetically.']

            ## ✅ Final Recommendation
            [State the final verdict clearly.]

            ---
            
            Example JSON Ending:
            ```json
            {{
                "confidence": 95,
                "final_verdict": "VERIFIED"
            }}
            ```
            
            When finished, reply 'TERMINATE'."""
        )

        # Register tools (using shared cached functions)

        @observe(name="tool_check_npi")
        @user_proxy.register_for_execution()
        @validator.register_for_llm(description="Check CMS NPI Registry (Data already available in initial context)")
        def check_npi(npi_number: Annotated[str, "The 10-digit NPI ID"]) -> str:
            return json.dumps(cached_npi_lookup(npi_number), default=str)

        @observe(name="tool_read_pdf")
        @user_proxy.register_for_execution()
        @validator.register_for_llm(description="Read Scanned Credential PDF (Data already available in initial context)")
        def read_pdf(path: Annotated[str, "Path to the PDF file"]) -> str:
            return str(self.ocr_agent.extract_data(path, use_llm=True)) 

        # Start the Conversation
        chat_message = f"Start validation. Resolve the conflicts using the initial context."
        
        # --- RATE LIMIT FIX: Add mandatory sleep before conversation start ---
        time.sleep(1) # Keeping a small sleep 
        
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
                import random
                error_str = str(e)
                print(f"[DEBUG] LLM Error: {error_str}")
                
                # Check for various forms of Rate Limit errors
                is_rate_limit = (
                    "429" in error_str or 
                    "Resource Exhausted" in error_str or 
                    "quota" in error_str.lower() or
                    "rate limit" in error_str.lower()
                )
                
                if is_rate_limit:
                    if attempt < max_retries - 1:
                        # Exponential backoff with Jitter
                        delay = 10 * (2 ** attempt) 
                        jitter = random.uniform(0.1, 3.0)
                        wait_time = delay + jitter
                        
                        print(f"⚠️ Rate Limit Hit. Pausing for {wait_time:.2f}s... (Attempt {attempt+1}/{max_retries})")
                        time.sleep(wait_time)
                    else:
                        print("❌ Max retries reached for Rate Limit.")
                        pass
                else:
                    # If it's not a rate limit, don't retry blindly
                    print(f"❌ Non-retriable error: {error_str}")
                    break
        
        # Clean up env var to avoid side effects
        if self.model_to_use == GEMINI_MODEL_NAME:
            os.environ.pop("OPENAI_BASE_URL", None)

        if not success:
             return {
                "status": "NEEDS_REVIEW",
                "confidence": 0,
                "reason": "LLM Validation Failed due to API limits or errors.",
                "input_data": structured_input.model_dump()
            }
        
        # --- PHASE 4: EXTRACT LLM VERDICT ---
        # Safe extraction if ChatResult object or raw messages
        final_message = ""
        try:
            if hasattr(user_proxy, 'chat_messages') and validator in user_proxy.chat_messages:
                 final_message = user_proxy.chat_messages[validator][-1]['content']
            else:
                 # Fallback for weird autogen states
                 final_message = "No response from validator."
        except:
             final_message = "Error extracting response."

        
        # Parse JSON and Extract Report Text
        report_text = final_message
        verdict = {}
        
        try:
            # 1. Extract JSON
            if "```json" in final_message:
                parts = final_message.rsplit('```json', 1)
                report_body = parts[0]
                json_part = parts[1].split('```', 1)[0]
                
                verdict = json.loads(json_part)
                report_text = report_body.strip() # The markdown report
            elif "{" in final_message and "}" in final_message:
                 # Try to find JSON blob blindly
                 start = final_message.rfind("{")
                 end = final_message.rfind("}") + 1
                 json_part = final_message[start:end]
                 verdict = json.loads(json_part)
                 report_text = final_message[:start].strip()

            else:
                # Fallback if no code block
                verdict = {"status": "NEEDS_REVIEW", "confidence": 50}
            
            # --- RULE: STRICT CONFIDENCE CHECK ---
            # User Requirement: Mark verified ONLY if confidence > 90
            final_status = verdict.get('status', 'NEEDS_REVIEW').upper()
            final_conf = verdict.get('confidence', 0)
            
            if final_status == 'VERIFIED' and final_conf <= 90:
                final_status = "NEEDS_REVIEW"
                verdict['reason'] = verdict.get('reason', '') + "\n\n[System Override] Downgraded from VERIFIED because confidence score ({}%) is not above 90%.".format(final_conf)
                
            verdict['status'] = final_status
            
            # ENSURE REASON IS SET
            if not verdict.get('reason'):
                 # If LLM didn't put 'reason' in JSON, use the report body
                 verdict['reason'] = report_text if report_text else "No detailed reason provided by agent."
            
        except Exception as e:
            print(f"[Supervisor] Parsing Error: {e}")
            verdict = {"status": "NEEDS_REVIEW", "confidence": 0, "reason": f"Error parsing LLM verdict: {final_message[:200]}..."}

        return {
            "status": verdict.get('status', 'NEEDS_REVIEW'),
            "confidence": verdict.get('confidence', 0),
            "reason": verdict.get('reason', report_text), # Use verdict reason first, else full text
            "web_data": web_data, # <-- Expose raw web data for UI
            "input_data": structured_input.model_dump(),
            "chat_history": user_proxy.chat_messages[validator] if hasattr(user_proxy, 'chat_messages') else []
        }