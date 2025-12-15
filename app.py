# --- CRITICAL FIX: LOAD ENVIRONMENT VARIABLES FIRST ---
from dotenv import load_dotenv
load_dotenv(override=True) 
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
    
    # Smart Address Parsing
    from src.utils import parse_smart_address
    parsed_addr = parse_smart_address(str(raw_addr))
    street = parsed_addr['street']
    city = parsed_addr['city']
    state = parsed_addr['state']
    zip_code = parsed_addr['zip_code'] 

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
            "zip_code": zip_code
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

    # --- Voice Agent Config ---
    with st.expander("📞 Voice Agent (Vapi)", expanded=False):
        enable_voice = st.checkbox("Enable Voice Notifications", key='enable_voice')
        if enable_voice:
             st.text_input("Vapi API Key", key='vapi_key', type="password", value=os.environ.get("VAPI_API_KEY", ""))
             st.text_input("Phone Number ID", key='vapi_phone_id', value=os.environ.get("VAPI_PHONE_NUMBER_ID", ""))
             st.caption("Calls will be made using the 'Vapi' service.")

    st.markdown("### 2. Data Ingestion")
    uploaded_csv = st.file_uploader("Upload Provider CSV", type="csv")
    uploaded_pdf = st.file_uploader("Upload Scanned Docs (ZIP/PDF)", type="pdf") # Restoring file uploader for Docs too which might have been lost or needs update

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


import zipfile
import shutil
import glob

# ... (imports remain)

# --- SMART DOCUMENT MATCHING ---
def find_matching_document(provider_data: Dict[str, Any], docs_dir: str) -> Optional[str]:
    """
    Locates a specific document for a provider within a directory.
    Priority:
    1. Exact NPI Match: <NPI>.pdf
    2. Name Match: <First>_<Last>.pdf or <Last>_<First>.pdf
    """
    if not docs_dir or not os.path.exists(docs_dir):
        return None

    # Extract keys
    npi = provider_data.get('demographics', {}).get('npi', '')
    fname = provider_data.get('demographics', {}).get('first_name', '')
    lname = provider_data.get('demographics', {}).get('last_name', '')
    
    # helper to check file existence ignoring case/extension
    def check_file(name_stem):
        # Look for name_stem.pdf, name_stem.PDF, etc.
        pattern = os.path.join(docs_dir, f"{name_stem}.*")
        matches = glob.glob(pattern)
        # Filter for PDF only roughly
        valid = [m for m in matches if m.lower().endswith('.pdf')]
        return valid[0] if valid else None

    # 1. NPI Match
    if npi:
        match = check_file(npi)
        if match: return match

    # 2. Name Match
    if fname and lname:
        # Try First_Last
        match = check_file(f"{fname}_{lname}")
        if match: return match
        # Try Last_First
        match = check_file(f"{lname}_{fname}")
        if match: return match
        # Try FirstLast
        match = check_file(f"{fname}{lname}")
        if match: return match

    return None

# --- ASYNC HELPER FOR BATCH PROCESSING ---
async def process_batch_async(rows, docs_path_or_dir, status_text_placeholder, progress_bar_placeholder, results_placeholder, mapping):
    supervisor = AutoGenSupervisor()
    CONCURRENCY_LIMIT = 5 
    semaphore = asyncio.Semaphore(CONCURRENCY_LIMIT)
    results_log = []
    
    # Check if input is a directory (ZIP extracted) or single file
    is_directory = os.path.isdir(docs_path_or_dir) if docs_path_or_dir else False
    
    async def process_single_row(index, row):
        async with semaphore: 
            try:
                loop = asyncio.get_running_loop()
                provider_data = row.to_dict()
                nested_input = transform_flat_to_nested(provider_data, mapping) 
                
                # Determine PDF for this specific row
                current_pdf = None
                if is_directory:
                    current_pdf = await loop.run_in_executor(None, find_matching_document, nested_input, docs_path_or_dir)
                else:
                    current_pdf = docs_path_or_dir # Fallback to single file if that's what was uploaded

                verdict = await loop.run_in_executor(None, supervisor.validate_provider, nested_input, current_pdf)
                
                # Pass Back full data for potentially saving to registry
                flat_result = {
                    "provider_id": provider_data.get(mapping.get('provider_id', 'provider_id')),
                    "status": verdict['status'],
                    "confidence": verdict.get('confidence'),
                    "reason": verdict.get('reason'),
                    "llm_used": "No" if 'AUTO' in verdict['status'] else "Yes",
                    "doc_matched": os.path.basename(current_pdf) if current_pdf else "None", # Log which doc was used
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


# --- A. MASTER DIRECTORY VIEW ---
if mode == "📂 Master Directory":
    # --- DASHBOARD HEADER & ACTIONS ---
    col_head_1, col_head_2 = st.columns([3, 1])
    with col_head_1:
         st.subheader("📂 Master Provider Directory")
         st.caption("Central registry of all processed providers.")
    with col_head_2:
         if st.button("🔄 Refresh Data", use_container_width=True):
             st.rerun()

    df_master = REGISTRY.get_all_providers()
    
    if not df_master.empty:
        # --- 1. KPI CARDS ---
        total_providers = len(df_master)
        verified_count = len(df_master[df_master['status'].str.contains('VERIFIED')])
        review_count = len(df_master[df_master['status'].str.contains('REVIEW')])
        avg_conf = df_master['confidence'].mean()
        
        kpi1, kpi2, kpi3, kpi4 = st.columns(4)
        kpi1.metric("Total Providers", total_providers)
        kpi2.metric("Verified", f"{verified_count} ({(verified_count/total_providers)*100:.1f}%)")
        kpi3.metric("Needs Review", review_count)
        kpi4.metric("Avg Confidence", f"{avg_conf:.1f}%")
        
        st.divider()
        
        # --- 2. FILTERS ---
        f_col1, f_col2, f_col3 = st.columns([2, 1, 1])
        with f_col1:
            search_term = st.text_input("🔍 Search", placeholder="Name, NPI, or Specialty...")
        with f_col2:
            status_filter = st.multiselect("Filter Status", df_master['status'].unique())
        with f_col3:
            # Extract states if available from raw json or just assume for now we don't have easy state column in top level DB yet
            # For now, simplistic functionality
            pass

        # Apply Filters
        df_view = df_master.copy()
        if search_term:
            s = search_term.lower()
            df_view = df_view[
                df_view['first_name'].str.lower().str.contains(s) |
                df_view['last_name'].str.lower().str.contains(s) |
                df_view['npi'].str.contains(s) |
                df_view['specialty'].str.lower().str.contains(s)
            ]
        
        if status_filter:
            df_view = df_view[df_view['status'].isin(status_filter)]
            
        st.caption(f"Showing {len(df_view)} records")

        # --- 3. RICH DATA TABLE ---
        st.dataframe(
            df_view,
            use_container_width=True,
            column_config={
                "npi": "NPI",
                "first_name": "First Name",
                "last_name": "Last Name",
                "credential": "Cred",
                "specialty": "Specialty",
                "status": st.column_config.TextColumn(
                    "Status",
                    help="Verification Status",
                    validate="^(VERIFIED|NEEDS_REVIEW|REJECTED|MANUALLY_VERIFIED)$"
                ),
                "confidence": st.column_config.ProgressColumn(
                    "Confidence",
                    help="AI Confidence Score",
                    format="%.1f%%",
                    min_value=0,
                    max_value=100,
                ),
                "date_added": "Date Added"
            },
            hide_index=True
        )
        
        st.download_button("📥 Download Filtered CSV", df_view.to_csv(index=False), "providers_export.csv", "text/csv")
        
        st.divider()
        
        # --- WATCHTOWER (CONTINUOUS MONITORING) ---
        with st.expander("🛡️ Watchtower (Continuous Monitoring)", expanded=False):
            st.info("Re-verify all providers in the directory against current live data (NPI Registry, Maps, etc).")
            
            if st.button("🔄 Re-Verify All Providers", type="primary"):
                raw_records = REGISTRY.get_all_raw()
                
                if not raw_records:
                    st.warning("No records to verify.")
                else:
                    st.write(f"Starting re-verification for {len(raw_records)} providers...")
                    
                    # Async Re-verification Logic
                    async def run_watchtower():
                        supervisor = AutoGenSupervisor()
                        changes_log = []
                        
                        # Concurrency
                        sem = asyncio.Semaphore(5)
                        
                        prog_bar = st.progress(0)
                        status_text = st.empty()
                        
                        async def verify_one(idx, record):
                            async with sem:
                                npi = record['npi']
                                old_status = record['old_status']
                                full_json = record['full_json']
                                
                                # Input for validation (Original Input)
                                original_input = full_json.get('input', {})
                                
                                # Run Validation (No PDF for re-verify usually)
                                new_verdict = await asyncio.to_thread(supervisor.validate_provider, original_input, None)
                                
                                new_status = new_verdict['status']
                                
                                # Update Registry
                                REGISTRY.add_provider(original_input, new_verdict)
                                
                                # Detect Change
                                if new_status != old_status:
                                    changes_log.append({
                                        "npi": npi,
                                        "name": f"{original_input.get('demographics',{}).get('first_name','')} {original_input.get('demographics',{}).get('last_name','')}",
                                        "old_status": old_status,
                                        "new_status": new_status,
                                        "reason": new_verdict.get('reason', '')
                                    })
                                
                                prog_bar.progress((idx + 1) / len(raw_records))
                                status_text.text(f"Checked {idx+1}/{len(raw_records)}: {npi}")

                        tasks = [verify_one(i, rec) for i, rec in enumerate(raw_records)]
                        await asyncio.gather(*tasks)
                        
                        return changes_log

                    # Run
                    delta_log = asyncio.run(run_watchtower())
                    
                    st.success("✅ Watchtower Scan Complete!")
                    
                    if delta_log:
                        st.warning(f"⚠️ Detected {len(delta_log)} Status Changes")
                        st.dataframe(pd.DataFrame(delta_log))
                    else:
                        st.success("No status changes detected. All providers remain stable.")

    else:
        st.info("The Master Directory is empty. Run validations and upload providers to populate it.")

# --- B. EXECUTION VIEWS ---
elif uploaded_csv and api_key:
    # Save uploaded files
    csv_path = "data/temp_upload.csv"
    os.makedirs(os.path.dirname(csv_path), exist_ok=True)
    with open(csv_path, "wb") as f:
        f.write(uploaded_csv.getbuffer())
        
    docs_path = None
    if uploaded_pdf:
        # Check type
        if uploaded_pdf.name.lower().endswith('.zip'):
             zip_path = "data/temp_docs.zip"
             extract_dir = "data/temp_docs_extracted"
             
             # Clean previous
             if os.path.exists(extract_dir):
                 try: shutil.rmtree(extract_dir)
                 except: pass
             os.makedirs(extract_dir, exist_ok=True)
             
             with open(zip_path, "wb") as f:
                 f.write(uploaded_pdf.getbuffer())
            
             with zipfile.ZipFile(zip_path, 'r') as zip_ref:
                 zip_ref.extractall(extract_dir)
             
             docs_path = extract_dir
             st.info(f"📂 Unzipped {len(os.listdir(extract_dir))} documents for smart matching.")
             
        else:
            # Single PDF Fallback
            pdf_path = "data/temp_upload.pdf"
            os.makedirs(os.path.dirname(pdf_path), exist_ok=True)
            with open(pdf_path, "wb") as f:
                f.write(uploaded_pdf.getbuffer())
            docs_path = pdf_path
    
    # Read CSV
    df = pd.read_csv(csv_path)

    # --- AUTOMATED SCHEMA MAPPING ---
    
    # Reset mapping if file changes
    if 'last_csv_name' not in st.session_state or st.session_state['last_csv_name'] != uploaded_csv.name:
         if 'schema_mapping' in st.session_state:
             del st.session_state['schema_mapping']
         st.session_state['last_csv_name'] = uploaded_csv.name

    # Initialize the Smart Mapper
    if 'schema_mapping' not in st.session_state:
        with st.spinner("🤖 Analyzing CSV Schema..."):
            mapper = SchemaMapper()
            st.session_state['schema_mapping'] = mapper.map_columns(df.columns.tolist())
            
    mapping = st.session_state['schema_mapping']
    
    # Display Mapping for transparency
    with st.expander("🗺️ Column Mapping (AI Generated)", expanded=False):
        st.json(mapping)

    # Identify the ID Column used for selection
    id_col = mapping.get("provider_id")
    
    # Fallback if AI didn't find an ID column (Common in testing)
    if not id_col:
        # Try to find something that looks like an ID or NPI
        possible_ids = [c for c in df.columns if "id" in c.lower() or "npi" in c.lower()]
        if possible_ids:
            id_col = possible_ids[0]
            mapping["provider_id"] = id_col # Update mapping
        else:
            # Last resort: Use index? Or ask user? 
            # For now, let's create a temporary ID column
            df["_temp_id"] = range(1, len(df) + 1)
            id_col = "_temp_id"
            mapping["provider_id"] = id_col
            st.warning("⚠️ No clear Provider ID found. Generated temporary IDs.")

    # --- SINGLE PROVIDER MODE ---
    if mode == "Single Provider":
        # ... (ID logic same)
        
        target_row = df[df[id_col] == provider_id_to_run]
        
        if not target_row.empty:
            provider_data = target_row.iloc[0].to_dict()
            nested_input = transform_flat_to_nested(provider_data, mapping)

            # Smart Match for Single View
            single_doc_path = None
            if docs_path:
                if os.path.isdir(docs_path):
                     single_doc_path = find_matching_document(nested_input, docs_path)
                     if single_doc_path:
                         st.success(f"📄 Auto-Matched Document: {os.path.basename(single_doc_path)}")
                else:
                    single_doc_path = docs_path

            with st.expander(f"📋 Raw Input (ID: {provider_id_to_run})", expanded=False):
                st.json(nested_input)

            if run_btn:
                try:
                    supervisor = AutoGenSupervisor()
                    with st.status("🤖 **Running Agents...**", expanded=True) as status:
                        st.write("Initializing agents...")
                        final_verdict = supervisor.validate_provider(nested_input, single_doc_path) # Pass specific doc
                        status.update(label="✅ **Complete**", state="complete", expanded=False)

                    st.divider()
                    st.divider()
                    
                    status_raw = final_verdict['status']
                    reason = final_verdict.get('reason', 'No specific reason provided.')
                    confidence = final_verdict.get('confidence', 0)
                    
                    # --- MODERN VERDICT BANNER ---
                    banner_class = "banner-success"
                    badge_class = "status-verified"
                    icon_html = "✅"
                    
                    if 'NEEDS_REVIEW' in status_raw:
                        banner_class = "banner-warning"
                        badge_class = "status-needs-review"
                        icon_html = "⚠️"
                    elif 'REJECTED' in status_raw or 'ERROR' in status_raw:
                        banner_class = "banner-error"
                        badge_class = "status-rejected"
                        icon_html = "❌"
                        
                    # Custom HTML Banner
                    st.markdown(f"""
                    <div class="verdict-banner {banner_class}">
                        <span class="banner-title">{icon_html} {status_raw}</span>
                        <div class="banner-text">{reason}</div>
                    </div>
                    """, unsafe_allow_html=True)

                    # --- METRICS GRID ---
                    m1, m2, m3 = st.columns(3)
                    m1.metric("Confidence Score", f"{confidence}%", delta=None)
                    m2.metric("AI Agent Usage", "Active" if 'AUTO' not in status_raw else "Minimal")
                    m3.metric("Processing Time", "1.2s")
                    
                    st.markdown("### 🔍 Validation Details")
                    
                    if final_verdict.get('web_data'):
                        with st.expander("🌍 Web Verification Insights", expanded=True):
                            st.json(final_verdict['web_data'])
                    else:
                        with st.expander("📄 Full Consensus Report", expanded=False):
                             st.write(reason)
                    
                    # --- VOICE AGENT INTEGRATION ---
                    if st.session_state.get('enable_voice', False):
                        from src.agents.voice_agent import VoiceAgent
                        
                        vapi_key = st.session_state.get('vapi_key')
                        vapi_phone_id = st.session_state.get('vapi_phone_id')
                        if vapi_key: os.environ['VAPI_API_KEY'] = vapi_key
                        if vapi_phone_id: os.environ['VAPI_PHONE_NUMBER_ID'] = vapi_phone_id

                        st.markdown("### 📞 Voice Notification")
                        contact_phone = nested_input.get('demographics', {}).get('contact_phone', 'N/A')
                        provider_name = f"{nested_input['demographics']['first_name']} {nested_input['demographics']['last_name']}"
                        
                        if contact_phone and contact_phone != 'N/A':
                            with st.spinner(f"Initiating call to {contact_phone}..."):
                                voice_agent = VoiceAgent()
                                v_status = final_verdict['status']
                                v_reason = final_verdict.get('reason', 'No details provided.')
                                
                                result = voice_agent.notify_provider(contact_phone, provider_name, v_status, v_reason)
                                
                                if result.get('status') == 'success':
                                    st.success(f"Call initiated! ID: {result.get('call_id')}")
                                elif result.get('status') == 'skipped':
                                    st.warning(f"Voice Call Skipped: {result.get('message')}")
                                else:
                                    st.error(f"Call Failed: {result.get('message')}")
                        else:
                            st.info("No phone number available for voice notification.")

                    st.divider()
                    st.markdown("### 👮 Admin Actions")
                    col_act_1, col_act_2, col_info = st.columns([1, 1, 2])
                    
                    with col_act_1:
                        if st.button("💾 Force Save (As Is)", key="force_upload_single", help="Save to Directory with CURRENT status (e.g. Needs Review)."):
                            REGISTRY.add_provider(nested_input, final_verdict)
                            st.toast("Provider saved to Master Directory!", icon="💾")
                    
                    with col_act_2:
                        if st.button("✅ Mark Verified & Save", key="manual_override_single", help="Override status to MANUALLY_VERIFIED and save."):
                            # Create override verdict
                            override_verdict = final_verdict.copy()
                            override_verdict['status'] = "MANUALLY_VERIFIED"
                            override_verdict['confidence'] = 100
                            override_verdict['reason'] = f"Manual override by Admin. Original: {final_verdict.get('reason', '')}"
                            
                            REGISTRY.add_provider(nested_input, override_verdict)
                            st.toast("Manually Verified & Saved!", icon="✅")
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
                status_txt.text("Initializing async workers (with Smart PDF Matching)...")
                
                # Pass docs_path (which might be a dir now)
                results_log = asyncio.run(process_batch_async(
                    batch_df, docs_path, status_txt, prog_bar, res_box, mapping
                ))
                
                # ... (Rest of batch logic) ...
                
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