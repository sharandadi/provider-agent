import pandas as pd
import os
from src.models import ComprehensiveProviderInput
from typing import Dict, Any
import traceback

# Mock the transformation logic from app.py
def transform_flat_to_nested(flat_data: Dict[str, Any]) -> Dict[str, Any]:
    return {
        "demographics": {
            "first_name": flat_data.get('raw_name', '').split(' ')[0],
            "last_name": flat_data.get('raw_name', '').split(' ')[-1],
            "credential": flat_data.get('raw_credential', 'MD'),
            "npi": str(int(float(flat_data.get('raw_npi', 0) or 0))).zfill(10),
            "contact_phone": str(flat_data.get('raw_phone', 'N/A')),
            "contact_email": f"mock-{flat_data.get('provider_id')}@example.com",
        },
        "professional_details": {
            "specialties": [flat_data.get('raw_specialty', 'Unknown')],
            "licenses": [{"state": "NJ", "license_number": "12345", "status": "Active"}],
        },
        "network_info": {"insurance_networks": ["Aetna"], "hospital_affiliations": []},
        "service_info": {"clinical_focus": [], "accepting_new_patients": True, "telehealth_available": False},
        "locations": [{
            "street": flat_data.get('raw_address', 'N/A').split(',')[0].strip(),
            "city": flat_data.get('raw_address', 'N/A').split(',')[1].strip() if len(flat_data.get('raw_address', '').split(',')) > 1 else 'N/A',
            "state": flat_data.get('raw_address', 'N/A').split(',')[-1].strip(), 
            "zip_code": "00000"
        }],
        "facility_capabilities": {"has_imaging": False, "has_lab": False},
    }

def run_debug():
    csv_path = "data/provider.csv"
    if not os.path.exists(csv_path):
        print(f"Error: {csv_path} not found.")
        return

    print(f"Reading {csv_path}...")
    df = pd.read_csv(csv_path)
    
    # Test with the first row
    if not df.empty:
        print("Processing first row...")
        provider_data = df.iloc[0].to_dict()
        print(f"Raw Data: {provider_data}")
        
        try:
            nested_input = transform_flat_to_nested(provider_data)
            print(f"Transformed Data: {nested_input}")
            
            print("Validating against Pydantic model...")
            validated_model = ComprehensiveProviderInput(**nested_input)
            print("✅ Validation Successful!")
            print(validated_model.model_dump_json(indent=2))
            
        except Exception as e:
            print("\n❌ Validation Failed!")
            print(f"Error Type: {type(e).__name__}")
            print(f"Error Message: {e}")
            traceback.print_exc()

if __name__ == "__main__":
    run_debug()
