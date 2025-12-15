import requests
from typing import Optional, Dict, Any
import time # <-- CRITICAL: Used for time.sleep in retry loop
import os   # <-- CRITICAL: Must be imported if reading environment vars

class NPIAgent:
    """
    Agent 1: The 'Fed'
    Role: Connects to CMS.gov NPI Registry to fetch official provider data.
    Status: FREE and Open API (No API Key required).
    """
    
    BASE_URL = "https://npiregistry.cms.hhs.gov/api/"
    API_VERSION = "2.1"
    MAX_RETRIES = 3 

    def __init__(self):
        from .data_processing_agent import DataProcessingAgent
        self.processor = DataProcessingAgent() 

    def lookup_by_npi(self, npi_number: str) -> Optional[Dict[str, Any]]:
        """
        Fetches official data using the NPI ID with exponential backoff for retries.
        """
        if not npi_number:
            return None
            
        params = {
            "number": npi_number,
            "version": self.API_VERSION
        }
        
        for attempt in range(self.MAX_RETRIES):
            try:
                response = requests.get(self.BASE_URL, params=params, timeout=10)
                response.raise_for_status()
                data = response.json()
                
                if data.get("result_count", 0) > 0:
                    result = data["results"][0]
                    return self._parse_npi_response(result)
                
                return None 

            except requests.exceptions.HTTPError as e:
                print(f"[NPI Agent Warning] HTTP Error on NPI {npi_number} (Attempt {attempt+1}): {e}")
            except requests.exceptions.RequestException as e:
                print(f"[NPI Agent Warning] Request failed for NPI {npi_number} (Attempt {attempt+1}): {e}")
            
            if attempt < self.MAX_RETRIES - 1:
                wait_time = 2 ** attempt 
                time.sleep(wait_time) 
        
        error_message = f"[NPI Agent Error] Final failure to fetch NPI {npi_number} after {self.MAX_RETRIES} attempts."
        print(error_message)
        return {"error": error_message, "is_active": False, "official_name": "N/A"}

    def _parse_npi_response(self, result: Dict) -> Dict[str, Any]:
        """
        Standardizes the messy JSON from CMS into our clean format.
        """
        basic = result.get("basic", {})
        
        addresses = result.get("addresses", [])
        practice_addr = next((a for a in addresses if a["address_purpose"] == "LOCATION"), 
                             next((a for a in addresses if a["address_purpose"] == "PRIMARY"), None))
        
        formatted_address = "N/A"
        phone = "N/A"
        state = "N/A"
        
        # --- ROBUST ADDRESS PARSING (FIX) ---
        if practice_addr and isinstance(practice_addr, dict): # Ensure practice_addr is a dictionary
            state = practice_addr.get('state', 'N/A')
            addr_line_2 = practice_addr.get('address_2')
            addr_1 = practice_addr.get('address_1', '')
            city = practice_addr.get('city', '')
            
            # Construct address safely
            address_parts = [addr_1]
            if addr_line_2:
                address_parts.append(addr_line_2)
            address_parts.append(city)
            address_parts.append(state)
            
            # Format: Line 1, Line 2 (if present), City, State
            formatted_address = ", ".join(filter(None, address_parts))

            phone = practice_addr.get("telephone_number", "N/A")
        # --- END FIX ---

        # --- END FIX ---

        # Clean using Data Processing Agent
        official_name = f"{basic.get('first_name', '')} {basic.get('last_name', '')}"
        
        return {
            "npi": result.get("number"),
            "official_name": self.processor.clean_name(official_name),
            "official_address": self.processor.clean_address(formatted_address),
            "official_phone": self.processor.clean_phone(phone) or "N/A",
            "official_state": state, 
            "is_active": basic.get("status") == "A", 
            "taxonomy_desc": result.get("taxonomies", [{}])[0].get("desc", "Unknown")
        }