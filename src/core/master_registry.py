import os
import json
import time
import pandas as pd
from typing import Dict, Any, List, Optional
from sqlalchemy import create_engine, Column, String, Float, Text, REAL
from sqlalchemy.orm import sessionmaker, declarative_base
from sqlalchemy.exc import SQLAlchemyError

# Define Base for ORM
Base = declarative_base()

class MasterProvider(Base):
    """
    SQLAlchemy Model for the 'master_providers' table.
    """
    __tablename__ = 'master_providers'

    npi = Column(String, primary_key=True)
    first_name = Column(String)
    last_name = Column(String)
    credential = Column(String)
    specialty = Column(String)
    status = Column(String)
    confidence = Column(Float)
    full_json = Column(Text) # JSON string
    added_at = Column(Float)

class MasterRegistry:
    """
    Manages the 'Master Directory' using PostgreSQL via SQLAlchemy.
    """

    # Default to local Docker Postgres if env var is missing
    DEFAULT_DB_URL = "postgresql://admin:password@localhost:5432/provider_registry"

    def __init__(self):
        db_url = os.environ.get("DATABASE_URL", self.DEFAULT_DB_URL)
        
        # Create Engine
        self.engine = create_engine(db_url, pool_pre_ping=True)
        
        # Create Session Factory
        self.Session = sessionmaker(bind=self.engine)
        
        # Initialize DB (Create tables if not exist)
        self._init_db()

    def _init_db(self):
        """Creates tables if they don't exist."""
        try:
            Base.metadata.create_all(self.engine)
        except Exception as e:
            print(f"Detailed DB Error: {e}")
            pass

    def add_provider(self, provider_data: Dict[str, Any], verdict: Dict[str, Any]):
        """
        Adds or updates a provider in the Master Directory.
        """
        session = self.Session()
        try:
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

            # Upsert Logic
            # Check if exists
            existing = session.query(MasterProvider).filter_by(npi=npi).first()
            if existing:
                existing.first_name = fname
                existing.last_name = lname
                existing.credential = cred
                existing.specialty = specialty
                existing.status = status
                existing.confidence = confidence
                existing.full_json = full_dump
                existing.added_at = timestamp
            else:
                new_provider = MasterProvider(
                    npi=npi,
                    first_name=fname,
                    last_name=lname,
                    credential=cred,
                    specialty=specialty,
                    status=status,
                    confidence=confidence,
                    full_json=full_dump,
                    added_at=timestamp
                )
                session.add(new_provider)
            
            session.commit()
            
        except Exception as e:
            session.rollback()
            print(f"DB Error (add_provider): {e}")
        finally:
            session.close()

    def get_all_providers(self) -> pd.DataFrame:
        """Returns all records in the registry as a DataFrame."""
        try:
            # Using pandas read_sql directly with the engine
            query = "SELECT npi, first_name, last_name, credential, specialty, status, confidence, added_at FROM master_providers ORDER BY added_at DESC"
            df = pd.read_sql(query, self.engine)
            
            # Convert timestamp to date if needed for display
            if not df.empty and 'added_at' in df.columns:
                 df['date_added'] = pd.to_datetime(df['added_at'], unit='s').dt.date
                 
            return df
        except Exception as e:
            print(f"Registry Error (get_all): {e}")
            return pd.DataFrame()

    def get_all_raw(self) -> List[Dict[str, Any]]:
        """Returns the full raw data for all providers (for re-verification)."""
        session = self.Session()
        results = []
        try:
            providers = session.query(MasterProvider.npi, MasterProvider.status, MasterProvider.full_json).all()
            for p in providers:
                results.append({
                    "npi": p.npi,
                    "old_status": p.status,
                    "full_json": json.loads(p.full_json) if p.full_json else {}
                })
            return results
        except Exception as e:
             print(f"Registry Raw Error: {e}")
             return []
        finally:
            session.close()

    def delete_provider(self, npi: str):
        """Removes a provider by NPI."""
        session = self.Session()
        try:
            provider = session.query(MasterProvider).filter_by(npi=npi).first()
            if provider:
                session.delete(provider)
                session.commit()
        except Exception as e:
            session.rollback()
            print(f"DB Error (delete): {e}")
        finally:
            session.close()
    
    def close(self):
        self.engine.dispose()

# Global Instance
REGISTRY = MasterRegistry()
