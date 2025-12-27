import os # CRITICAL FIX: Ensure 'os' is defined for os.getenv and os.path.exists
import json
from typing import Dict, Any, List, Optional, Union

# --- DOCKER FIX: SYSTEM BINARIES ENABLED ---
import pytesseract
from pdf2image import convert_from_path
# -----------------------------------------------
# -----------------------------------------------

# Try importing OpenAI, but allow the code to run without it (graceful degradation)
try:
    from openai import OpenAI
except ImportError:
    OpenAI = None

class OCRAgent:
    """
    Agent 3: The 'Reader' & 'Structurer'
    Role: Extracts raw text from scanned PDF documents and uses an LLM to clean/structure it.
    Integration: This structured data is fed into the Multi-Agent Orchestrator for 
                 verification against NPPES and Maps APIs.
    """
    
    def __init__(self, openai_api_key: Optional[str] = None):
        """
        Initializes the client, prioritizing GEMINI_API_KEY for quota reasons.
        """
        self.client = None
        
        # --- FIX 1: Prioritize GEMINI_API_KEY over OPENAI_API_KEY ---
        api_key = os.environ.get("GEMINI_API_KEY")
        base_url = None

        if api_key:
             # If using Gemini, set the OpenAI-compatible base URL
            base_url = "https://generativelanguage.googleapis.com/v1beta/openai/"
        else:
            api_key = os.environ.get("OPENAI_API_KEY")
        
        if api_key and OpenAI:
            self.client = OpenAI(api_key=api_key, base_url=base_url)
        else:
            print("   [OCR Agent] Warning: LLM client not initialized. Structured cleaning disabled.")

        # --- FIX 2: Set Model Name ---
        self.model_name = "gemini-2.5-flash"


    def extract_data(self, pdf_path: str, use_llm: bool = False, target_fields: List[str] = None) -> Union[str, Dict[str, Any]]:
        """
        Flexible extraction method that handles both raw text and structured data requirements.
        
        Args:
            pdf_path: Path to the PDF file.
            use_llm: Boolean flag to enable/disable AI data cleaning.
            target_fields: List of specific fields to extract (e.g., ['npi', 'license_id']). 
                           If None, defaults to standard provider fields.
        """
        print(f"   [OCR Agent] Reading file: {pdf_path}...")
        
        if not os.path.exists(pdf_path):
            return {"error": "File not found"}

        # 1. Vision Layer: Extract Raw Text via OCR
        # 1. Vision Layer: Extract Raw Text via OCR
        # --- REAL EXTRACTION ENABLED FOR DOCKER ---
        try:
             images = convert_from_path(pdf_path)
             raw_text = ""
             for img in images:
                 raw_text += pytesseract.image_to_string(img)
        except Exception as e:
             print(f"   [OCR Agent] OCR Error, fallback to mock: {e}")
             raw_text = self._mock_extraction()

        # 2. Intelligence Layer: Clean & Structure via LLM
        if use_llm and self.client:
            return self._clean_with_llm(raw_text, target_fields)
        
        # Default: Return raw text if no LLM is requested
        return raw_text

    def _clean_with_llm(self, raw_text: str, fields: List[str] = None) -> Dict[str, Any]:
        """
        Uses an LLM (Gemini-2.5-flash) to parse messy OCR text into a clean JSON object.
        """
        if not fields:
            fields = ["provider_name", "credential_type", "license_number", "npi", "expiration_date", "status"]

        print("   [OCR Agent] 🧠 Sending raw OCR text to LLM for cleaning & structuring...")
        
        prompt = f"""
        You are a Data Cleaning Assistant for a Healthcare Provider Directory.
        
        TASK:
        Extract the following fields from the messy OCR text provided below: {', '.join(fields)}.
        
        RULES:
        1. Return ONLY valid JSON.
        2. Detect and fix common OCR errors (e.g., 'S' vs '5', 'O' vs '0').
        3. If a field is not found, set its value to null.
        4. Standardize dates to YYYY-MM-DD format if possible.
        
        RAW OCR TEXT:
        {raw_text}
        """

        try:
            response = self.client.chat.completions.create(
                model=self.model_name, # <-- Use Gemini model name
                messages=[{"role": "user", "content": prompt}],
                response_format={"type": "json_object"},
                temperature=0.1 # Low temperature for consistent data extraction
            )
            
            cleaned_json = json.loads(response.choices[0].message.content)
            return cleaned_json
            
        except Exception as e:
            print(f"   [OCR Agent Error] LLM Cleaning failed: {e}")
            return {"raw_text": raw_text, "error": "LLM extraction failed"}

    def _mock_extraction(self):
        """Fallback mock text since Tesseract/Poppler is disabled."""
        print("   [OCR Agent] **FALLBACK MODE** (Tesseract disabled). Returning mock text.")
        return """
        STATE MEDICAL BOARD OF NEW JERSEY
        LICENSE VERIFICATION FORM
        DATE: 2024-10-15
        NAME: Gregory House
        CREDENTIAL: MD
        LICENSE NO: 25MA00000000
        STATUS: ACTIVE
        """

# --- TEST BLOCK ---
if __name__ == "__main__":
    # Test with a dummy key or None
    agent = OCRAgent(openai_api_key=os.getenv("OPENAI_API_KEY"))
    
    test_file = "data/scanned_credential.pdf"
    
    # 1. Test Raw Extraction
    print("\n--- Test 1: Raw OCR ---")
    raw_result = agent.extract_data(test_file, use_llm=False)
    print(raw_result[:200] + "..." if len(raw_result) > 200 else raw_result)
    
    # 2. Test LLM Structured Extraction (Requires API Key)
    if agent.client:
        print("\n--- Test 2: LLM Structured Data ---")
        structured_result = agent.extract_data(
            test_file, 
            use_llm=True, 
            target_fields=["provider_name", "license_number", "status"]
        )
        print(json.dumps(structured_result, indent=2))