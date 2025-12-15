import re
import html
import json
import os
from typing import Dict, Any, Optional
from openai import OpenAI

# Configuration
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY")

class DataProcessingAgent:
    """
    Agent Role: Data Cleaner / Standardizer.
    Purpose: Pre-process data before it hits other agents or APIs.
    """
    
    def __init__(self):
        self.model_name = "gemini-2.5-flash" 
        self.client = None
        
        if GEMINI_API_KEY:
             self.client = OpenAI(
                api_key=GEMINI_API_KEY,
                base_url="https://generativelanguage.googleapis.com/v1beta/openai/"
            )

    def clean_phone(self, phone: str) -> Optional[str]:
        """
        Standardizes phone numbers to E.164 format (+1XXXXXXXXXX) or 10-digit format.
        Returns None if invalid.
        """
        if not phone:
            return None
            
        # Remove all non-numeric characters
        digits = re.sub(r'\D', '', str(phone))
        
        # Handle US Country Code
        if len(digits) == 11 and digits.startswith('1'):
            return f"+{digits}"
        elif len(digits) == 10:
            return f"+1{digits}"
        
        # Return as-is if we can't strict parse, or maybe return None?
        # For now, let's return None if it doesn't look like a valid US number to be safe,
        # or just return the digits if it's some other non-standard number.
        if len(digits) > 6: # Basic sanity check
            return f"+{digits}" if not digits.startswith('1') else f"+{digits}"
            
        return None

    def clean_name(self, name: str) -> str:
        """
        Capitalizes properly and removes common technical artifacts.
        """
        if not name:
            return "Unknown"
            
        # Decode HTML entities if any
        name = html.unescape(name)
        
        # Remove extra whitespace
        name = " ".join(name.split())
        
        # Title Case
        return name.title()

    def clean_address(self, address: str) -> str:
        """
        Standardizes address strings.
        """
        if not address:
            return "N/A"
            
        address = " ".join(address.split())
        return address.strip()

    def clean_record_with_llm(self, record: Dict[str, Any]) -> Dict[str, Any]:
        """
        Uses LLM to intelligently parse and clean a provider record.
        Great for mixed fields, typos, or unstructured data.
        """
        if not self.client:
            print("   [Data Agent] ⚠️ LLM not configured, skipping smart clean.")
            return self.process_record(record)
            
        print("   [Data Agent] 🧠 Running Intelligent Data Cleaning...")
        
        prompt = f"""
        You are an expert Data Cleaning Agent. 
        Analyze the following provider record and output a cleaner, structured JSON.
        
        INPUT RECORD:
        {json.dumps(record, default=str)}
        
        TASKS:
        1. Fix obvious typos in Name, City, State.
        2. Separate mixed fields (e.g. if address is inside name).
        3. Standardize Phone to E.164 (+1XXXXXXXXXX) if possible.
        4. Normalize keys to: first_name, last_name, npi, contact_phone, street_address, city, state, zip_code.
        
        RULES:
        - Return ONLY valid JSON.
        - If a value is missing, use null.
        - Do not halluciante data. Only use what is in the input record.
        """
        
        try:
            response = self.client.chat.completions.create(
                model="gemini-2.5-flash", # Use a known valid model
                messages=[{"role": "user", "content": prompt}],
                response_format={"type": "json_object"},
                temperature=0.1,
                timeout=15 # <-- Added timeout to prevent hang
            )
            
            clean_data = json.loads(response.choices[0].message.content)
            return clean_data
            
        except Exception as e:
            print(f"   [Data Agent] ⚠️ Smart Clean Failed: {e}. Falling back to regex.")
            return self.process_record(record)

    def process_record(self, record: Dict[str, Any]) -> Dict[str, Any]:
        """
        Runs all cleaning methods on a provider record.
        Expected keys: 'raw_phone', 'raw_name', 'raw_address', etc.
        """
        processed = record.copy()
        
        # Map raw keys if they exist and aren't already processed
        if 'raw_phone' in processed:
            processed['phone'] = self.clean_phone(processed['raw_phone'])
        
        if 'raw_name' in processed:
            processed['name'] = self.clean_name(processed['raw_name'])
            
        if 'raw_address' in processed:
            processed['address'] = self.clean_address(processed['raw_address'])
            
        # Also clean standard keys if they are populated directly
        if 'phone' in processed and not processed.get('phone', '').startswith('+'):
             p = self.clean_phone(processed['phone'])
             if p: processed['phone'] = p

        return processed
