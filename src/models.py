from pydantic import BaseModel, Field, EmailStr
import os
from typing import List, Optional, Dict

# --- Sub-Models for Granular Data ---

class License(BaseModel):
    state: str = Field(..., description="The two-letter state code (e.g., NY, CA)")
    license_number: str
    status: str = Field(default="Unknown", description="Active, Inactive, Suspended")
    expiry_date: Optional[str] = None

class Address(BaseModel):
    street: str
    city: str
    state: str
    zip_code: str
    is_primary: bool = True

class FacilityCapabilities(BaseModel):
    has_imaging: bool = False
    imaging_equipment: List[str] = Field(default_factory=list, description="e.g., MRI, X-Ray, CT Scan")
    has_lab: bool = False
    wheelchair_accessible: bool = True

class ServiceDetails(BaseModel):
    clinical_focus: List[str] = Field(default_factory=list, description="e.g., Pediatrics, Geriatrics, Sports Medicine")
    accepting_new_patients: bool = True
    office_hours: Dict[str, str] = Field(default_factory=dict, description="e.g., {'Mon': '09:00-17:00'}")
    telehealth_available: bool = False

# --- Main Category Models (The 5 Pillars) ---

class Demographics(BaseModel):
    first_name: str
    last_name: str
    credential: str = Field(..., description="MD, DO, NP, PA")
    npi: str = Field(..., min_length=10, max_length=10, description="10-digit National Provider Identifier")
    contact_phone: str
    contact_email: Optional[EmailStr] = None
    gender: Optional[str] = None

class ProfessionalDetails(BaseModel):
    specialties: List[str] = Field(..., description="Taxonomy specialties e.g., Cardiology")
    licenses: List[License]
    board_certifications: List[str] = Field(default_factory=list)
    education: List[str] = Field(default_factory=list, description="Medical School, Residency info")

class NetworkAffiliations(BaseModel):
    insurance_networks: List[str] = Field(default_factory=list, description="List of accepted payers")
    hospital_affiliations: List[str] = Field(default_factory=list, description="Hospitals with admitting privileges")
    group_affiliation_name: Optional[str] = Field(None, description="Legal Business Name of the practice group")

# --- THE MASTER INPUT MODEL ---

class ComprehensiveProviderInput(BaseModel):
    """
    The Master Input Record.
    This enforces that ALL non-negotiable parameters are present before AI validation.
    """
    # 1. Demographics
    demographics: Demographics
    
    # 2. Professional Details
    professional_details: ProfessionalDetails
    
    # 3. Network Affiliations
    network_info: NetworkAffiliations
    
    # 4. Services Offered
    service_info: ServiceDetails
    
    # 5. Location & Facilities
    locations: List[Address]
    facility_capabilities: FacilityCapabilities
    
    # Meta
    source_file: Optional[str] = None