import os
import json
import autogen
from typing import List, Dict, Optional

class SchemaMapper:
    """
    Intelligent Column Mapper using LLM.
    Maps an arbitrary list of CSV headers to the internal standard schema.
    """
    
    # Internal keys we expect in the transform logic
    TARGET_SCHEMA = [
        "raw_name",       # Full Name
        "raw_npi",        # NPI Number (10 digits)
        "raw_credential", # MD, DO, etc.
        "raw_phone",      # Phone Number
        "raw_address",    # Full Address (Street, City, State, Zip)
        "raw_specialty",  # Taxonomy / Specialty
        "provider_id"     # Unique ID in CSV
    ]

    def __init__(self):
        # Reuse logic from Supervisor to pick the right key/model
        gemini_key = os.environ.get("GEMINI_API_KEY")
        openai_key = os.environ.get("OPENAI_API_KEY")
        
        self.model = "gpt-4o-mini"
        self.api_key = "MOCK"
        
        if gemini_key:
            self.api_key = gemini_key
            self.model = "gemini-2.5-flash"
        elif openai_key:
            self.api_key = openai_key
            self.model = "gpt-4o-mini"
            
        # Config for AutoGen
        config_entry = {
            "model": self.model,
            "api_key": self.api_key
        }
        
        # Gemini Compat Fix
        if self.model == "gemini-2.5-flash":
            config_entry["base_url"] = "https://generativelanguage.googleapis.com/v1beta/openai/"
            config_entry["api_type"] = "openai"

        self.llm_config = {
            "config_list": [config_entry],
            "timeout": 60,
            "temperature": 0.0 # Deterministic
        }

    def map_columns(self, csv_columns: List[str]) -> Dict[str, str]:
        """
        Takes a list of CSV column names and returns a mapping dict:
        {'csv_col': 'internal_key'}
        """
        
        # 1. Setup Agents
        user = autogen.UserProxyAgent(
            name="User",
            human_input_mode="NEVER",
            code_execution_config=False,
            max_consecutive_auto_reply=1
        )
        
        system_msg = f"""You are a Data Engineer. 
        Your task is to map input CSV headers to internal standard field names.
        
        INTERNAL TARGET KEYS: {self.TARGET_SCHEMA}
        
        RULES:
        1. Analyze the input list of CSV columns.
        2. Find the best match for each INTERNAL KEY.
        3. If no suitable match is clear for a key, omit it.
        4. "raw_name" should match "Name", "Provider Name", "Full Name", etc.
        5. "raw_address" should match "Address", "Street", "Full Address". If split (Street, City), try to map the most comprehensive one or the primary address field.
        6. Return ONLY a single valid JSON object. Keys = INTERNAL KEYS, Values = INPUT CSV COLUMNS.
        
        Example Input: ["DocName", "NPI_Num", "City", "StreetAddr", "Zip"]
        Example Output: {{ "raw_name": "DocName", "raw_npi": "NPI_Num", "raw_address": "StreetAddr" }}
        """
        
        mapper = autogen.AssistantAgent(
            name="Mapper",
            llm_config=self.llm_config,
            system_message=system_msg
        )
        
        # 2. execute
        msg = f"Map these CSV headers: {csv_columns}"
        
        try:
            user.initiate_chat(mapper, message=msg)
            content = user.chat_messages[mapper][-1]['content']
            
            # 3. Parse JSON
            json_str = content.rsplit('```json', 1)[-1].rsplit('```', 1)[0] if '```json' in content else content
            mapping = json.loads(json_str)
            
            # Invert the mapping to be {csv_col: internal_key} for easier lookup during iteration?
            # Actually, transform function usually wants to know: local_key = mapping.get('raw_name')
            # So returning {internal_key: csv_col} is better.
            
            return mapping
            
        except Exception as e:
            print(f"[SchemaMapper Error] {e}")
            # Fallback: Basic Identity Mapping for matches
            fallback = {}
            for col in csv_columns:
                norm = col.lower().replace(' ', '_')
                if norm in self.TARGET_SCHEMA:
                    fallback[norm] = col
            return fallback

# Self-test
if __name__ == "__main__":
    mapper = SchemaMapper()
    test_cols = ["Doctor Name", "Legacy_NPI", "Phone Contact", "Clinic Address", "ZIP"]
    print(mapper.map_columns(test_cols))
