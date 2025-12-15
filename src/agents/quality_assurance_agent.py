import re
from typing import Dict, Any, List, Optional
from datetime import datetime

class QualityAssuranceAgent:
    """
    Agent Role: Quality Assurance (QA).
    Purpose: Scans provider profiles to identify data quality issues 
             (missing fields, inconsistencies, outdated info).
    """

    def analyze_provider(self, provider_data: Dict[str, Any]) -> Dict[str, Any]:
        """
        Main entry point. Runs all checks and returns a comprehensive report.
        """
        missing_info = self._check_missing_info(provider_data)
        inconsistencies = self._check_inconsistencies(provider_data)
        outdated_data = self._check_outdated_data(provider_data)
        
        all_issues = missing_info + inconsistencies + outdated_data
        
        # Simple scoring logic: Start at 100, deduct points for issues
        score = 100
        # Weights: Missing Critical = -20, Inconsistency = -10, Outdated = -15, Warning = -5
        
        for issue in all_issues:
            severity = issue.get("severity", "n/a")
            if severity == "critical":
                score -= 20
            elif severity == "high":
                score -= 15
            elif severity == "medium":
                score -= 10
            else:
                score -= 5
                
        return {
            "quality_score": max(0, score),
            "status": "PASSED" if score >= 80 else "NEEDS_ATTENTION",
            "issues": all_issues
        }

    def _check_missing_info(self, data: Dict[str, Any]) -> List[Dict[str, str]]:
        issues = []
        
        # 1. Demographics
        demographics = data.get("demographics", {})
        if not demographics.get("first_name"):
            issues.append({"type": "missing_info", "field": "demographics.first_name", "message": "First name is missing", "severity": "critical"})
        if not demographics.get("last_name"):
            issues.append({"type": "missing_info", "field": "demographics.last_name", "message": "Last name is missing", "severity": "critical"})
        if not demographics.get("npi"):
            issues.append({"type": "missing_info", "field": "demographics.npi", "message": "NPI number is missing", "severity": "critical"})
        
        # 2. Locations
        locations = data.get("locations", [])
        if not locations:
             issues.append({"type": "missing_info", "field": "locations", "message": "No locations listed", "severity": "high"})
        else:
            for idx, loc in enumerate(locations):
                if not loc.get("street"):
                    issues.append({"type": "missing_info", "field": f"locations[{idx}].street", "message": "Street address missing", "severity": "medium"})
                if not loc.get("city"):
                     issues.append({"type": "missing_info", "field": f"locations[{idx}].city", "message": "City missing", "severity": "medium"})
                if not loc.get("state"):
                     issues.append({"type": "missing_info", "field": f"locations[{idx}].state", "message": "State missing", "severity": "medium"})
        
        # 3. Network
        network = data.get("network_info", {})
        if not network.get("insurance_networks"):
             issues.append({"type": "missing_info", "field": "network_info.insurance_networks", "message": "No insurance networks listed", "severity": "medium"})

        return issues

    def _check_inconsistencies(self, data: Dict[str, Any]) -> List[Dict[str, str]]:
        issues = []
        
        # 1. State Mismatch Check (Location State vs License State)
        locations = data.get("locations", [])
        licenses = data.get("professional_details", {}).get("licenses", [])
        
        location_states = set(loc.get("state", "").upper() for loc in locations if loc.get("state"))
        license_states = set(lic.get("state", "").upper() for lic in licenses if lic.get("state"))
        
        # If we have locations in states where we don't have licenses
        unlicensed_location_states = location_states - license_states
        if unlicensed_location_states:
             issues.append({
                 "type": "inconsistency", 
                 "field": "locations/licenses", 
                 "message": f"Provider has locations in states {list(unlicensed_location_states)} but no corresponding license found.", 
                 "severity": "medium"
             })

        # 2. NPI Format Check
        npi = data.get("demographics", {}).get("npi", "")
        if npi and (len(npi) != 10 or not npi.isdigit()):
             issues.append({
                 "type": "inconsistency", 
                 "field": "demographics.npi", 
                 "message": f"NPI '{npi}' is invalid. Must be exactly 10 digits.", 
                 "severity": "critical"
             })

        return issues

    def _check_outdated_data(self, data: Dict[str, Any]) -> List[Dict[str, str]]:
        issues = []
        current_date = datetime.now()
        
        licenses = data.get("professional_details", {}).get("licenses", [])
        for idx, lic in enumerate(licenses):
            expiry_str = lic.get("expiry_date")
            if expiry_str:
                try:
                    # Try parsing common date formats
                    # Assumption: YYYY-MM-DD or MM/DD/YYYY
                    expiry_dt = None
                    for fmt in ("%Y-%m-%d", "%m/%d/%Y", "%Y/%m/%d"):
                        try:
                            expiry_dt = datetime.strptime(expiry_str, fmt)
                            break
                        except ValueError:
                            continue
                    
                    if expiry_dt and expiry_dt < current_date:
                        issues.append({
                            "type": "outdated_data",
                            "field": f"licenses[{idx}].expiry_date",
                            "message": f"License for {lic.get('state')} expired on {expiry_str}",
                            "severity": "high"
                        })
                except Exception:
                    # If we can't parse it, maybe flag as warning?
                    pass
                    
        return issues
