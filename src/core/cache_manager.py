import sqlite3
import json
import os
import time
from typing import Optional, Dict, Any

import threading

class PersistentCache:
    """
    Simple SQLite-based key-value store for persistent caching.
    Thread-safe implementation using a Lock.
    """
    
    DB_PATH = "data/cache.db"

    def __init__(self):
        # Ensure data directory exists
        os.makedirs(os.path.dirname(self.DB_PATH), exist_ok=True)
        
        self.conn = sqlite3.connect(self.DB_PATH, check_same_thread=False)
        self.cursor = self.conn.cursor()
        self.lock = threading.Lock() # Mutex for thread safety
        self._init_db()

    def _init_db(self):
        """Creates the cache table if it doesn't exist."""
        with self.lock:
            self.cursor.execute("""
                CREATE TABLE IF NOT EXISTS api_cache (
                    key TEXT PRIMARY KEY,
                    value TEXT,
                    timestamp REAL
                )
            """)
            self.conn.commit()

    def get(self, key: str) -> Optional[Dict[str, Any]]:
        """Retrieves a JSON object from the cache."""
        with self.lock:
            try:
                self.cursor.execute("SELECT value FROM api_cache WHERE key = ?", (key,))
                row = self.cursor.fetchone()
                if row:
                    return json.loads(row[0])
                return None
            except Exception as e:
                print(f"[Cache Error] Get failed for {key}: {e}")
                return None

    def set(self, key: str, value: Dict[str, Any]):
        """Saves a JSON object to the cache."""
        with self.lock:
            try:
                json_val = json.dumps(value)
                timestamp = time.time()
                self.cursor.execute("""
                    INSERT OR REPLACE INTO api_cache (key, value, timestamp)
                    VALUES (?, ?, ?)
                """, (key, json_val, timestamp))
                self.conn.commit()
            except Exception as e:
                print(f"[Cache Error] Set failed for {key}: {e}")

    def close(self):
        """Closes the connection."""
        self.conn.close()

# Singleton instance
CACHE = PersistentCache()
