# --- CRITICAL FIX: LOAD ENVIRONMENT VARIABLES FIRST ---
from dotenv import load_dotenv
load_dotenv() 
# --- END CRITICAL FIX ---

import streamlit as st
import pandas as pd
import os
import json
import traceback
from src.core.autogen_supervisor import AutoGenSupervisor
from src.models import ComprehensiveProviderInput
from typing import Dict, Any

# 1. PAGE CONFIG (Must be the first Streamlit command)
st.set_page_config(page_title="Provider Validator AI", layout="wide", page_icon="🏥")
st.title("🏥 Provider Data Validation Agent (AutoGen Hybrid)")
st.markdown("""
**Optimized Workflow:** Code-driven checks (NPI, PDF) handle 95% auto-verify cases. **AutoGen LLM** intervenes only for complex conflict resolution and final synthesis, saving time and cost.
""")

# Ensure API Key is available after loading .env
# Support both GEMINI_API_KEY and OPENAI_API_KEY
api_key = os.environ.get('GEMINI_API_KEY') or os.environ.get('OPENAI_API_KEY')

if not api_key:
    st.sidebar.warning("API Key not found. Please set GEMINI_API_KEY or OPENAI_API_KEY in your .env file.")
    # For local testing convenience, allow setting key in sidebar
    user_key = st.sidebar.text_input("Enter API Key (Gemini or OpenAI)", type="password")
    if user_key:
        os.environ['GEMINI_API_KEY'] = user_key # Default to setting Gemini if provided manually
        api_key = user_key

# 2. SIDEBAR (Inputs)
with st.sidebar:
    st.header("1. Data Ingestion (CSV)")
    # For the prototype, we assume the CSV contains the necessary fields for ComprehensiveProviderInput
    uploaded_csv = st.file_uploader("Upload Provider List (CSV)", type="csv")
    uploaded_pdf = st.file_uploader("Upload Scanned Docs (PDF)", type="pdf")
    
    st.divider()
    
    provider_id_to_run = st.number_input("Select Provider ID to Process:", min_value=1, value=1)
    run_btn = st.button("🚀 Run Validation Supervisor", type="primary")

# 3. MAIN DASHBOARD LOGIC
if uploaded_csv and api_key:
    # Save uploaded files temporarily
    csv_path = "data/temp_upload.csv"
    os.makedirs(os.path.dirname(csv_path), exist_ok=True)
    with open(csv_path, "wb") as f:
        f.write(uploaded_csv.getbuffer())
        
    pdf_path = None
    if uploaded_pdf:
        pdf_path = "data/temp_upload.pdf"
        os.makedirs(os.path.dirname(pdf_path), exist_ok=True)
        with open(pdf_path, "wb") as f:
            f.write(uploaded_pdf.getbuffer())
    
    # Read the target row from the CSV
    df = pd.read_csv(csv_path)
    target_row = df[df['provider_id'] == provider_id_to_run]

    if not target_row.empty:
        provider_data = target_row.iloc[0].to_dict()

        # The CSV is flat, but the model expects nested JSON. 
        # This function converts the flat CSV row into the ComprehensiveProviderInput dict
        def transform_flat_to_nested(flat_data: Dict[str, Any]) -> Dict[str, Any]:
            # This is a simplified transformer based on the flat data in data/providers.csv
            # NOTE: This section is the most likely source of Pydantic validation failure 
            # if your CSV columns do not match the expected keys/types.
            return {
                "demographics": {
                    "first_name": flat_data.get('raw_name', '').split(' ')[0],
                    "last_name": flat_data.get('raw_name', '').split(' ')[-1],
                    "credential": flat_data.get('raw_credential', 'MD'),
                    # Fix: Handle float conversion and padding for NPI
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
        
        nested_input = transform_flat_to_nested(provider_data)

        # Show Input Details
        with st.expander(f"📥 Input Data for Provider ID {provider_id_to_run}", expanded=True):
            st.json(nested_input)

        # 5. EXECUTION
        if run_btn:
            try:
                supervisor = AutoGenSupervisor()
                
                with st.status("🤖 Orchestrating Agents...", expanded=True) as status:
                    final_verdict = supervisor.validate_provider(nested_input, pdf_path)
                    status.update(label="✅ Validation Complete!", state="complete", expanded=False)

                st.subheader("Final Verification Verdict")
                
                status_color = 'green' if final_verdict['status'] == 'AUTO-VERIFIED (Golden Check)' or final_verdict['status'] == 'VERIFIED' else 'orange' if final_verdict['status'] == 'NEEDS_REVIEW' else 'red'
                
                # Display Summary Metrics
                col1, col2, col3 = st.columns(3)
                col1.markdown(f"**Final Status:** <span style='color:{status_color}; font-size:1.5em;'>{final_verdict['status']}</span>", unsafe_allow_html=True)
                col2.metric("Confidence Score", f"{final_verdict.get('confidence', 'N/A')}%")
                col3.metric("LLM Intervention", "No" if final_verdict['status'].startswith("AUTO") else "Yes")
                
                st.markdown("---")
                
                st.subheader("🤖 LLM Reasoning & Audit Log")
                if final_verdict.get('status', '').startswith('AUTO-VERIFIED'):
                    st.success(final_verdict['reason'])
                    st.json({"NPI Data Confirmed": final_verdict.get('npi_data', 'N/A')})
                else:
                    # Display AutoGen conversation history for human review
                    chat_history = final_verdict.get('chat_history', [])
                    # Note: AutoGenSupervisor now returns the final verdict dict directly, 
                    # but if we want chat history we might need to adjust how AutoGenSupervisor returns it.
                    # For now, let's assume final_verdict contains 'reason' which is the summary.
                    
                    if final_verdict.get('reason'):
                        st.markdown("**LLM Final Synthesis:**")
                        st.text(final_verdict['reason'])
                        
                    # If we want detailed chat history, we'd need to extract it from the supervisor.
                    # Currently AutoGenSupervisor returns: status, confidence, reason, input_data.
                    # It doesn't explicitly return the chat history list in the return dict.
                    # We can add it if needed, but for now let's stick to the verdict.

            except Exception as e:
                # CRITICAL ERROR HANDLING: Print the full traceback for debugging
                st.error("🚨 CRITICAL EXECUTION ERROR")
                st.exception(e)
                st.code(traceback.format_exc(), language='python')
                st.warning("Possible causes: Missing API Key, dependency failure, or Pydantic validation error.")
    
    else:
        st.error(f"Provider ID {provider_id_to_run} not found in CSV.")

else:
    if not uploaded_csv:
        st.info("👈 Please upload a CSV file to begin.")
    if not api_key:
        st.info("👈 Please ensure your API Key (Gemini or OpenAI) is set.")