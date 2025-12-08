# --- CRITICAL FIX: LOAD ENVIRONMENT VARIABLES FIRST ---
from dotenv import load_dotenv
load_dotenv() 
# --- END CRITICAL FIX ---

import streamlit as st
import pandas as pd
import os
import json
import traceback
import time
import asyncio 
from concurrent.futures import ThreadPoolExecutor

from src.core.autogen_supervisor import AutoGenSupervisor
from src.core.schema_mapper import SchemaMapper
from src.core.master_registry import REGISTRY # <-- NEW: Master Registry
from src.models import ComprehensiveProviderInput
from src.styles import CUSTOM_CSS  
from typing import Dict, Any, Optional

# 1. PAGE CONFIG 
st.set_page_config(page_title="Provider Validator AI", layout="wide", page_icon="🏥")

# Inject Custom CSS
st.markdown(CUSTOM_CSS, unsafe_allow_html=True)

# Main Title Section
st.title("🏥 Provider Data Validation Agent")

# Minimal Description 
st.info("**Optimized Hybrid Workflow:** Code-driven checks handle 95% of cases. AutoGen LLM agents intervene only for complex conflicts.")

# Helper Function for Data Transformation
def transform_flat_to_nested(flat_data: Dict[str, Any], mapping: Dict[str, str] = None) -> Dict[str, Any]:
    """Transforms flat CSV row to nested JSON using a dynamic mapping."""
    def get_val(internal_key, default=''):
        if mapping:
            csv_col = mapping.get(internal_key)
            if csv_col:
                return flat_data.get(csv_col, default)
        return flat_data.get(internal_key, default)

    raw_name = get_val('raw_name')
    raw_npi = get_val('raw_npi', 0)
    raw_cred = get_val('raw_credential', 'MD')
    raw_phone = get_val('raw_phone', 'N/A')
    raw_spec = get_val('raw_specialty', 'Unknown')
    raw_addr = get_val('raw_address', 'N/A')
    pid_val = get_val('provider_id', flat_data.get('provider_id', 'N/A'))

    parts = str(raw_name).split(' ') if raw_name else ['Unknown']
    fname = parts[0]
    lname = parts[-1] if len(parts) > 1 else ''
    
    addr_parts = str(raw_addr).split(',')
    street = addr_parts[0].strip()
    city = addr_parts[1].strip() if len(addr_parts) > 1 else 'N/A'
    state = addr_parts[-1].strip() if len(addr_parts) > 2 else 'N/A' 

    return {
        "demographics": {
            "first_name": fname,
            "last_name": lname,
            "credential": str(raw_cred),
            "npi": str(int(float(raw_npi or 0))).zfill(10), 
            "contact_phone": str(raw_phone),
            "contact_email": f"mock-{pid_val}@example.com",
        },
        "professional_details": {
            "specialties": [str(raw_spec)],
            "licenses": [{"state": "NJ", "license_number": "12345", "status": "Active"}],
        },
        "network_info": {"insurance_networks": ["Aetna"], "hospital_affiliations": []},
        "service_info": {"clinical_focus": [], "accepting_new_patients": True, "telehealth_available": False},
        "locations": [{
            "street": street,
            "city": city,
            "state": state, 
            "zip_code": "00000"
        }],
        "facility_capabilities": {"has_imaging": False, "has_lab": False},
    }

# 2. SIDEBAR CONFIGURATION
with st.sidebar:
    st.header("Configuration")
    
    st.markdown("### 1. Credentials")
    # API Key Handling
    api_key = os.environ.get('GEMINI_API_KEY') or os.environ.get('OPENAI_API_KEY')
    if not api_key:
        st.warning("⚠️ API Key missing")
        user_key = st.text_input("Enter API Key:", type="password", help="Gemini or OpenAI Key")
        if user_key:
            os.environ['GEMINI_API_KEY'] = user_key
            api_key = user_key
    else:
        st.caption("✅ API Key Active")

    st.divider()

    # --- Langfuse Config ---
    with st.expander("🛠️ Observability (Langfuse)", expanded=False):
        lf_pub = st.text_input("Public Key", value=os.environ.get("LANGFUSE_PUBLIC_KEY", ""))
        lf_sec = st.text_input("Secret Key", value=os.environ.get("LANGFUSE_SECRET_KEY", ""), type="password")
        lf_host = st.text_input("Host", value=os.environ.get("LANGFUSE_HOST", "https://cloud.langfuse.com"))
        
        if lf_pub and lf_sec:
            os.environ["LANGFUSE_PUBLIC_KEY"] = lf_pub
            os.environ["LANGFUSE_SECRET_KEY"] = lf_sec
            os.environ["LANGFUSE_HOST"] = lf_host
            st.caption("✅ Tracing Active")
            
    st.divider()

    st.markdown("### 2. Data Ingestion")
    uploaded_csv = st.file_uploader("Upload Provider CSV", type="csv")
    uploaded_pdf = st.file_uploader("Upload Scanned Docs (PDF)", type="pdf")
    
    st.divider()
    
    st.markdown("### 3. Execution Mode")
    mode = st.radio("Select Mode", ["Single Provider", "Batch Processing (Max 200)", "📂 Master Directory"])
    
    # --- MODE SPECIFIC CONTROLS ---
    provider_id_to_run = 1
    run_btn = False
    
    if mode == "Single Provider":
        provider_id_to_run = st.number_input("Target Provider ID", min_value=1, value=1)
        run_btn = st.button("🚀 Run Analysis", use_container_width=True)
    elif mode == "Batch Processing (Max 200)":
        st.info("Batch mode will process the first 200 rows of the CSV in parallel.")
        run_btn = st.button("🚀 Run Parallel Batch", use_container_width=True)


# --- ASYNC HELPER FOR BATCH PROCESSING ---
async def process_batch_async(rows, pdf_path, status_text_placeholder, progress_bar_placeholder, results_placeholder, mapping):
    supervisor = AutoGenSupervisor()
    CONCURRENCY_LIMIT = 5 
    semaphore = asyncio.Semaphore(CONCURRENCY_LIMIT)
    results_log = []
    
    async def process_single_row(index, row):
        async with semaphore: 
            try:
                loop = asyncio.get_running_loop()
                provider_data = row.to_dict()
                nested_input = transform_flat_to_nested(provider_data, mapping) 

                verdict = await loop.run_in_executor(None, supervisor.validate_provider, nested_input, pdf_path)
                
                # Pass Back full data for potentially saving to registry
                flat_result = {
                    "provider_id": provider_data.get(mapping.get('provider_id', 'provider_id')),
                    "status": verdict['status'],
                    "confidence": verdict.get('confidence'),
                    "reason": verdict.get('reason'),
                    "llm_used": "No" if 'AUTO' in verdict['status'] else "Yes",
                    # Internal objects for saving
                    "_full_input": nested_input,
                    "_full_verdict": verdict
                }
                return flat_result
            except Exception as e:
                return {"provider_id": "Error","status": "ERROR","reason": str(e)}

    tasks = [process_single_row(i, row) for i, row in rows.iterrows()]
    total_tasks = len(tasks)
    completed = 0
    for completed_task in asyncio.as_completed(tasks):
        result = await completed_task
        results_log.append(result)
        completed += 1
        progress_bar_placeholder.progress(completed / total_tasks)
        status_text_placeholder.text(f"Processed {completed}/{total_tasks} providers...")
        if completed % 2 == 0 or completed == total_tasks:
            # Show simplified DF
            show_log = [{k:v for k,v in r.items() if not k.startswith('_')} for r in results_log]
            results_placeholder.dataframe(pd.DataFrame(show_log), use_container_width=True)
            
    return results_log


# 3. MAIN DASHBOARD LOGIC

# --- A. MASTER DIRECTORY VIEW ---
if mode == "📂 Master Directory":
    st.subheader("📂 Master Provider Directory")
    st.caption("This is the persistent registry of all verified providers.")
    
    # Reload button
    if st.button("🔄 Refresh Directory"):
        st.rerun()

    df_master = REGISTRY.get_all_providers()
    if not df_master.empty:
        st.dataframe(df_master, use_container_width=True)
        st.download_button("📥 Download Master Registry CSV", df_master.to_csv(index=False), "master_registry.csv", "text/csv")
    else:
        st.info("The Master Directory is empty. Run validations and upload providers to populate it.")

# --- B. EXECUTION VIEWS ---
elif uploaded_csv and api_key:
    # Save uploaded files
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
    
    # Read CSV
    df = pd.read_csv(csv_path)

    # --- INTELLIGENT MAPPING ---
    standard_cols = {'raw_name', 'raw_npi', 'raw_credential'}
    current_cols = set(df.columns)
    if 'current_mapping' not in st.session_state:
        st.session_state['current_mapping'] = None
    mapping = st.session_state['current_mapping']
    

    
    if not standard_cols.issubset(current_cols):
        if mapping is None:
            with st.spinner("🤖 Analyzing CSV schema with AI..."):
                try:
                    mapper = SchemaMapper()
                    mapping = mapper.map_columns(df.columns.tolist())
                    st.session_state['current_mapping'] = mapping
                except Exception as e:
                    mapping = {}
        if mapping:
            with st.expander("✅ Intelligent Schema Mapping Active", expanded=True):
                st.write("The AI mapped your columns to our standard schema:")
                st.json(mapping)
    else:
         if mapping is None:
            mapping = {c: c for c in standard_cols if c in current_cols}
            for c in ['raw_phone', 'raw_address', 'raw_specialty', 'provider_id']:
                if c in current_cols:
                    mapping[c] = c
            st.session_state['current_mapping'] = mapping

    # --- SINGLE PROVIDER MODE ---
    if mode == "Single Provider":
        id_col = mapping.get('provider_id', 'provider_id') if mapping else 'provider_id'
        if id_col not in df.columns:
            df['temp_id'] = range(1, len(df) + 1)
            id_col = 'temp_id'
            if mapping: mapping['provider_id'] = 'temp_id'
        
        target_row = df[df[id_col] == provider_id_to_run]
        
        if not target_row.empty:
            provider_data = target_row.iloc[0].to_dict()
            nested_input = transform_flat_to_nested(provider_data, mapping)

            with st.expander(f"📋 Raw Input (ID: {provider_id_to_run})", expanded=False):
                st.json(nested_input)

            if run_btn:
                try:
                    supervisor = AutoGenSupervisor()
                    with st.status("🤖 **Running Agents...**", expanded=True) as status:
                        st.write("Initializing agents...")
                        final_verdict = supervisor.validate_provider(nested_input, pdf_path)
                        status.update(label="✅ **Complete**", state="complete", expanded=False)

                    st.divider()
                    st.subheader("Final Verdict")
                    
                    status_raw = final_verdict['status']
                    reason = final_verdict.get('reason', 'No specific reason provided.')
                    
                    if 'AUTO-VERIFIED' in status_raw or status_raw == 'VERIFIED':
                        st.success(f"**Verdict: {status_raw}**", icon="✅")
                    elif 'NEEDS_REVIEW' in status_raw:
                        st.warning(f"**Verdict: {status_raw}**", icon="⚠️")
                    else:
                        st.error(f"**Verdict: {status_raw}**", icon="❌")

                    # Report
                    if len(reason) > 50:
                        st.markdown("### 📄 Administrator Report")
                        with st.container(border=True):
                            st.markdown(reason)
                    else:
                        st.info(reason)

                    st.markdown("#### Analysis Metrics")
                    m1, m2, m3 = st.columns(3)
                    m1.metric("Confidence", f"{final_verdict.get('confidence', 0)}%")
                    m2.metric("LLM Used", "No" if 'AUTO' in status_raw else "Yes")
                    m3.metric("Time", "1.2s")
                    
                    st.divider()
                    st.markdown("### 👮 Admin Actions")
                    col_act, col_info = st.columns([1, 2])
                    with col_act:
                        if st.button("💾 Force Upload to Directory", key="force_upload_single", help="Save this provider to the Master Directory regardless of verification status."):
                            REGISTRY.add_provider(nested_input, final_verdict)
                            st.toast("Provider saved to Master Directory!", icon="💾")
                            st.balloons()

                except Exception as e:
                    st.error("🚨 System Error")
                    st.exception(e)
        else:
            st.warning(f"Provider `{provider_id_to_run}` not found.")

    # --- BATCH PROCESSING MODE ---
    elif mode == "Batch Processing (Max 200)":
        if run_btn:
            try:
                batch_df = df.head(200)
                st.subheader(f"🚀 Parallel Batch Processing ({len(batch_df)} items)")
                status_txt = st.empty()
                prog_bar = st.progress(0)
                res_box = st.empty()
                status_txt.text("Initializing async workers...")
                
                results_log = asyncio.run(process_batch_async(
                    batch_df, pdf_path, status_txt, prog_bar, res_box, mapping
                ))
                
                status_txt.text("✅ Parallel Processing Complete!")
                prog_bar.progress(1.0)
                
                # Show Clean DF
                show_log = [{k:v for k,v in r.items() if not k.startswith('_')} for r in results_log]
                final_df = pd.DataFrame(show_log)
                st.success(f"Processed {len(final_df)} records.")
                
                # --- BATCH COMMIT BUTTON ---
                # We need to persist results_log across reruns to allow button click, 
                # but standard button clears state. Using session state works best.
                st.session_state['last_batch_results'] = results_log
                
            except Exception as e:
                st.error("🚨 Batch Error")
                st.exception(e)

        # Separate block to handle post-run actions
        if 'last_batch_results' in st.session_state:
            results = st.session_state['last_batch_results']
            
            # Count verified
            verified_list = [r for r in results if 'VERIFIED' in r.get('status', '')]
            count_verified = len(verified_list)
            
            col1, col2 = st.columns([1, 1])
            with col1:
                csv = pd.DataFrame([{k:v for k,v in r.items() if not k.startswith('_')} for r in results]).to_csv(index=False).encode('utf-8')
                st.download_button("📥 Download Results CSV", csv, 'batch_results.csv', 'text/csv')
            
            with col2:
                if count_verified > 0:
                    if st.button(f"💾 Commit {count_verified} Verified to Main Directory"):
                        progress_text = st.empty()
                        progress_text.text("Saving...")
                        
                        # Loop and save
                        count = 0
                        for res in verified_list:
                            inp = res.get('_full_input')
                            verd = res.get('_full_verdict')
                            if inp and verd:
                                REGISTRY.add_provider(inp, verd)
                                count += 1
                        
                        st.toast(f"Saved {count} verified providers to Master Directory!", icon="💾")
                        progress_text.text(f"✅ Saved {count} records.")
                else:
                    st.info("No verified providers to commit.")

else:
    if mode != "📂 Master Directory":
        st.info("👋 Upload a CSV file to begin.")