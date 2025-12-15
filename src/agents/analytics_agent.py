import os
import json
from datetime import datetime, timedelta
from typing import Dict, Any, List
from collections import Counter

# Reuse the Firebase setup from audit_agent or re-initialize
try:
    from firebase_admin import firestore
    db = firestore.client()
except Exception:
    db = None

class AnalyticsAgent:
    """
    Agent Role: Analytics.
    Purpose: Aggregates QA logs to generate "Health Reports" showing data quality trends 
             and identifying systemic issues.
    """
    
    def __init__(self):
        self.app_id = os.environ.get('__app_id', 'default-app-id')
        self.collection_path = f"artifacts/{self.app_id}/public/data/qa_metrics"

    def fetch_metrics(self, days: int = 7) -> List[Dict[str, Any]]:
        """
        Retrieves QA logs from the last N days.
        """
        if db is None:
            # Return mock data for local testing if DB not available
            return self._get_mock_data(days)

        cutoff = datetime.now() - timedelta(days=days)
        try:
            docs = (
                db.collection(self.collection_path)
                .where("timestamp", ">=", cutoff)
                .stream()
            )
            return [doc.to_dict() for doc in docs]
        except Exception as e:
            print(f"   [Analytics Error] Failed to fetch metrics: {e}")
            return []

    def generate_report(self, days: int = 30) -> Dict[str, Any]:
        """
        Generates a comprehensive Data Quality Health Report.
        """
        logs = self.fetch_metrics(days)
        if not logs:
            return {"error": "No data found for this period."}

        # 1. Overall Quality Trend
        scores = [log.get("score", 0) for log in logs]
        avg_score = sum(scores) / len(scores) if scores else 0
        
        # 2. Status Distribution
        statuses = [log.get("status", "UNKNOWN") for log in logs]
        status_counts = dict(Counter(statuses))

        # 3. Top Issues
        all_issues = []
        for log in logs:
            issues_json = log.get("issues", "[]") # Expecting stringified JSON
            try:
                # Handle cases where it might already be a list or string
                issues_list = issues_json if isinstance(issues_json, list) else json.loads(issues_json)
                for iss in issues_list:
                    all_issues.append(iss.get("type", "unknown"))
            except Exception:
                continue
        
        issue_counts = dict(Counter(all_issues).most_common(5))

        return {
            "period_days": days,
            "total_records_analyzed": len(logs),
            "average_quality_score": round(avg_score, 1),
            "status_distribution": status_counts,
            "top_issues": issue_counts,
            "trend": "improving" if avg_score > 80 else "needs_attention" # Simplified logic
        }

    def _get_mock_data(self, days: int) -> List[Dict[str, Any]]:
        """Mock data for testing logic without DB."""
        return [
            {"score": 90, "status": "PASSED", "issues": [], "timestamp": datetime.now()},
            {"score": 70, "status": "NEEDS_ATTENTION", "issues": '[{"type": "missing_info"}, {"type": "missing_info"}]', "timestamp": datetime.now()},
            {"score": 85, "status": "PASSED", "issues": '[{"type": "inconsistency"}]', "timestamp": datetime.now()},
        ]
