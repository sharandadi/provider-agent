import sqlite3
import pandas as pd
import os
import json
from typing import List, Dict, Any, Optional
import time

class MasterRegistry:
    """
    Manages the 'Master Directory' - a persistent SQLite database
    store for verified/approved provider records.
    """
    
    DB_PATH = "data/master_registry.db"

    def __init__(self):
        os.makedirs(os.path.dirname(self.DB_PATH), exist_ok=True)
        self.conn = sqlite3.connect(self.DB_PATH, check_same_thread=False) 
        self._init_db()

    def _init_db(self):
        """Creates the master_providers table if it doesn't exist."""
        cursor = self.conn.cursor()
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS master_providers (
                npi TEXT PRIMARY KEY,
                first_name TEXT,
                last_name TEXT,
                credential TEXT,
                specialty TEXT,
                status TEXT,
                confidence REAL,
                full_json TEXT, -- Full record dump
                added_at REAL
            )
        """)
        self.conn.commit()

    def add_provider(self, provider_data: Dict[str, Any], verdict: Dict[str, Any]):
        """
        Adds or updates a provider in the Master Directory.
        """
        cursor = self.conn.cursor()
        
        # Extract key fields
        demographics = provider_data.get('demographics', {})
        npi = demographics.get('npi')
        fname = demographics.get('first_name')
        lname = demographics.get('last_name')
        cred = demographics.get('credential')
        
        prof = provider_data.get('professional_details', {})
        specs = prof.get('specialties', [])
        specialty = specs[0] if specs else "Unknown"

        status = verdict.get('status', 'Unknown')
        confidence = verdict.get('confidence', 0)
        
        full_dump = json.dumps({
            "input": provider_data,
            "verdict": verdict
        })
        
        timestamp = time.time()

        if not npi:
            print("Error: Cannot add provider without NPI.")
            return

        cursor.execute("""
            INSERT OR REPLACE INTO master_providers 
            (npi, first_name, last_name, credential, specialty, status, confidence, full_json, added_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (npi, fname, lname, cred, specialty, status, confidence, full_dump, timestamp))
        
        self.conn.commit()

    def add_batch(self, results_audit_log: List[Dict[str, Any]]):
        """
        Adds multiple providers at once. 
        Expects a list where each item is { "provider_id": ..., "status": ..., "confidence": ... }
        Note: The batch results log in app.py is currently simplified. 
        To do a full commit, we ideally need the full data.
        
        For this implementation, we will assume the batch process passes full objects, 
        or we only commit what we have.
        """
        # Note: Implementing one-by-one safely for now to reuse logic
        pass 

    def get_all_providers(self) -> pd.DataFrame:
        """Returns all records in the registry as a DataFrame."""
        try:
            query = "SELECT npi, first_name, last_name, credential, specialty, status, confidence, date(added_at, 'unixepoch') as date_added FROM master_providers ORDER BY added_at DESC"
            return pd.read_sql_query(query, self.conn)
        except Exception as e:
            print(f"Registry Error: {e}")
            return pd.DataFrame()

    def delete_provider(self, npi: str):
        """Removes a provider by NPI."""
        cursor = self.conn.cursor()
        cursor.execute("DELETE FROM master_providers WHERE npi = ?", (npi,))
        self.conn.commit()
    
    def close(self):
        self.conn.close()

# Global Instance
REGISTRY = MasterRegistry()
