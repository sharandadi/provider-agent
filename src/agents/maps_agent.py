import os
from typing import Dict, Any, Optional

# If running locally, you must install the googlemaps client: pip install googlemaps
# Note: For the prototype, we mock the actual service call.
# client = googlemaps.Client(key=os.environ.get("GOOGLE_MAPS_API_KEY"))
from src.utils import normalize_address # <-- NEW IMPORT
try:
    from thefuzz import fuzz # <-- NEW IMPORT
except ImportError:
    fuzz = None

class MapsValidationAgent:
    """
    Agent 5: The 'Geographer'
    Role: Verifies the physical existence and correct structure of an address.
    Tech: Simulates Google Maps Address Validation API.
    """

    def __init__(self):
        # In a real app, this would use the official API key
        self.api_key = os.environ.get("GOOGLE_MAPS_API_KEY", "MOCK_KEY_REQUIRED")
        if self.api_key == "MOCK_KEY_REQUIRED":
            print("   [Maps Agent] Warning: GOOGLE_MAPS_API_KEY environment variable is missing.")

    def validate_address(self, input_address: str, zip_code: str, business_name: Optional[str] = None) -> Dict[str, Any]:
        """
        Simulates calling the Address Validation API to get a verification verdict.
        Uses Smart Fuzzy Matching to better understand address structures (St == Street).
        """
        print(f"   [Maps Agent] Validating address: {input_address}...")
        
        # Normalize input for better logical checks
        norm_address = normalize_address(input_address)

        # --- 1. MOCK VERIFICATION LOGIC ---
        
        # Criteria 1: Structural Validity (Expanded)
        # Check if the normalized address contains standard suffixes
        valid_suffixes = ["street", "road", "avenue", "drive", "lane", "boulevard", "suite", 
                          "parkway", "highway", "square", "place", "court", "path", "circle"]
        
        is_valid_structure = any(suffix in norm_address for suffix in valid_suffixes)
        
        # Criteria 2: Deliverability (Simulates ZIP/Deliverability Point check)
        # Using a few known good/bad Zips for mock scenarios
        is_deliverable = zip_code in ["08540", "20814", "55902", "02114", "44106", "21224", "44195"] # Updated with new CSV zips
        
        # Criteria 3: Business Context (Simulates Place ID lookup)
        is_business_match = business_name and ("House" in business_name or "Smith" in business_name or "Mayo" in business_name or "Clinic" in business_name)

        # --- 2. ASSIGN VERDICT AND QUALITY METRICS ---
        
        verdict = "REJECTED"
        reason = "Validation failure."
        location_type = "APPROXIMATE" # Default worst-case geocoding
        confidence_contribution = 0
        
        if is_valid_structure and is_deliverable:
            if is_business_match:
                verdict = "VERIFIED_ROOFTOP" # Best case: matched to a specific building/business
                reason = "Address confirmed and matched to practice name."
                location_type = "ROOFTOP"
                confidence_contribution = 35
            else:
                verdict = "VERIFIED_STRUCTURE" # Good case: Address is real, but business name is unknown
                reason = "Address confirmed, but business name not found at location."
                location_type = "RANGE_INTERPOLATED"
                confidence_contribution = 20
        elif not is_valid_structure:
            verdict = "INCOMPLETE"
            reason = "Missing street type or structural issue detected."
        elif not is_deliverable:
            verdict = "REJECTED"
            reason = "ZIP code mismatch or not a deliverable address (simulated)."


        return {
            "source": "Maps Address Validation API",
            "verdict": verdict,
            "reason": reason,
            "confidence_contribution": confidence_contribution,
            "standardized_address": input_address.replace("St", "Street").replace("Rd", "Road"),
            "location_type": location_type, # NEW: Vital for directory quality (ROOFTOP is best)
            "is_authoritative": True
        }

# --- TEST BLOCK (Remove for final production) ---
if __name__ == "__main__":
    agent = MapsValidationAgent()
    
    # Test 1: High Confidence Match (Assumes business name matches)
    result1 = agent.validate_address(
        input_address="123 Main St, Bethesda, MD", 
        zip_code="20814", 
        business_name="John Smith MD Practice"
    )
    print("\nTest 1 (High Confidence Match):", result1)
    
    # Test 2: Structural Reject (Missing required components)
    result2 = agent.validate_address(
        input_address="100 Fake, Springfield", 
        zip_code="90210", 
        business_name="Acme Clinic"
    )
    print("\nTest 2 (Structural Reject):", result2)