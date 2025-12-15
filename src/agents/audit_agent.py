import os
import json
import time
from typing import Dict, Any, List, Optional
from src.models import ComprehensiveProviderInput # Required for schema definition

# Firebase Imports
# NOTE: In the final Streamlit app, these will be loaded via script tags
try:
    from firebase_admin import initialize_app, firestore, credentials
    # Use a mock credentials object for local development since the environment provides real ones at runtime
    if not initialize_app():
         cred = credentials.Certificate("./mock_service_account.json")
         initialize_app(cred)
    db = firestore.client()
except ImportError:
    print("Warning: Firebase Admin SDK not installed. Firestore operations are mocked.")
    db = None # Mock DB object

class AuditAgent:
    """
    Agent 4: The 'Auditor'
    Role: Stores the final, verified 'Golden Record' and tracks human actions (HITL).
    Storage: Uses Firestore (Firebase) for persistent, auditable storage.
    """
    
    def __init__(self):
        # Placeholder for Firebase variables provided by the environment
        self.app_id = os.environ.get('__app_id', 'default-app-id')
        self.user_id = os.environ.get('__user_id', 'admin-user') # Mock User ID
        
        # MANDATORY: The Firestore path for public data
        self.collection_path = f"artifacts/{self.app_id}/public/data/verified_providers"

    def store_verified_record(self, record_id: str, final_data: Dict[str, Any], confidence: float) -> str:
        """
        Stores the final, approved provider record as the 'Golden Record'.
        """
        if db is None:
            return f"Mock Store: Verified Provider {record_id} saved."
            
        try:
            doc_ref = db.collection(self.collection_path).document(record_id)
            
            # Ensure the data is serializable (Pydantic objects need conversion)
            serializable_data = {
                "id": record_id,
                "status": "Verified",
                "confidence_score": confidence,
                "golden_record": final_data,
                "approved_by": self.user_id,
                "timestamp": firestore.SERVER_TIMESTAMP,
            }

            doc_ref.set(serializable_data)
            return f"Success: Golden Record for {record_id} saved to Firestore."
        except Exception as e:
            return f"Error: Failed to save record to Firestore: {e}"

    def log_admin_action(self, record_id: str, action: str, reason: str, agent_log: List[Dict]) -> str:
        """
        Logs a Human-in-the-Loop (HITL) action, such as a manual override or correction.
        """
        if db is None:
            return f"Mock Log: Admin action '{action}' on {record_id} logged."
            
        try:
            log_data = {
                "record_id": record_id,
                "action_type": action, # e.g., 'Manual Update', 'Override Reject', 'Review & Approve'
                "reason": reason,
                "admin_id": self.user_id,
                "agent_log": json.dumps(agent_log), # Store the LLM/Agent outputs for audit
                "timestamp": firestore.SERVER_TIMESTAMP,
            }
            
            # Store in a separate audit collection
            audit_path = f"artifacts/{self.app_id}/public/data/audit_logs"
            db.collection(audit_path).add(log_data)
            return f"Success: Audit log for {record_id} recorded."
        except Exception as e:
            return f"Error: Failed to log audit action: {e}"

    def log_qa_metrics(self, record_id: str, qa_report: Dict[str, Any]) -> str:
        """
        Logs detailed QA metrics for a specific provider record to `qa_metrics` collection.
        This enables the Analytics Agent to calculate trends over time.
        """
        if db is None:
            return f"Mock Log: QA Metrics for {record_id} recorded."
            
        try:
            metric_data = {
                "record_id": record_id,
                "score": qa_report.get("quality_score", 0),
                "status": qa_report.get("status", "UNKNOWN"),
                "issues": json.dumps(qa_report.get("issues", [])), # Store simple JSON for issues list
                "timestamp": firestore.SERVER_TIMESTAMP,
            }
            
            # Store in specific metrics collection
            metrics_path = f"artifacts/{self.app_id}/public/data/qa_metrics"
            db.collection(metrics_path).add(metric_data)
            return f"Success: QA Metrics for {record_id} recorded."
        except Exception as e:
            return f"Error: Failed to log QA metrics: {e}"

# --- NOTE ---
# You must now update the autogen_supervisor.py file to call this AuditAgent