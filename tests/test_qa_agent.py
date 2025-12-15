import unittest
import sys
import os
from datetime import datetime, timedelta

# Add src to path
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '../src')))

from agents.quality_assurance_agent import QualityAssuranceAgent

class TestQualityAssuranceAgent(unittest.TestCase):
    def setUp(self):
        self.agent = QualityAssuranceAgent()

    def test_perfect_provider(self):
        data = {
            "demographics": {"first_name": "John", "last_name": "Doe", "npi": "1234567890"},
            "locations": [{"street": "123 Main", "city": "NY", "state": "NY"}],
            "professional_details": {"licenses": [{"state": "NY", "expiry_date": "2030-01-01"}]},
            "network_info": {"insurance_networks": ["Aetna"]}
        }
        report = self.agent.analyze_provider(data)
        self.assertEqual(report["quality_score"], 100)
        self.assertEqual(report["status"], "PASSED")
        self.assertEqual(len(report["issues"]), 0)

    def test_missing_critical_info(self):
        # Missing NPI
        data = {
             "demographics": {"first_name": "John", "last_name": "Doe"}, # No NPI
             "locations": [{"street": "123 Main", "city": "NY", "state": "NY"}],
             "professional_details": {"licenses": [{"state": "NY", "expiry_date": "2030-01-01"}]},
             "network_info": {"insurance_networks": ["Aetna"]}
        }
        report = self.agent.analyze_provider(data)
        # 100 - 20 (NPI critical)
        self.assertEqual(report["quality_score"], 80)
        
        # Missing NPI + First Name
        data["demographics"].pop("first_name")
        report = self.agent.analyze_provider(data)
        # 80 - 20 (Name critical)
        self.assertEqual(report["quality_score"], 60)
        self.assertEqual(report["status"], "NEEDS_ATTENTION")

    def test_inconsistent_state(self):
        data = {
            "demographics": {"first_name": "John", "last_name": "Doe", "npi": "1234567890"},
            "locations": [{"street": "123 Main", "city": "Los Angeles", "state": "CA"}],
            "professional_details": {"licenses": [{"state": "NY", "expiry_date": "2030-01-01"}]}, # Lic NY, Loc CA
            "network_info": {"insurance_networks": ["Aetna"]}
        }
        report = self.agent.analyze_provider(data)
        # 100 - 10 (Inconsistency)
        self.assertEqual(report["quality_score"], 90)
        
        inconsistency = next(iss for iss in report["issues"] if iss["type"] == "inconsistency")
        self.assertIn("CA", inconsistency["message"])

    def test_outdated_license(self):
        expired_date = (datetime.now() - timedelta(days=30)).strftime("%Y-%m-%d")
        data = {
            "demographics": {"first_name": "John", "last_name": "Doe", "npi": "1234567890"},
            "locations": [{"street": "123 Main", "city": "NY", "state": "NY"}],
            "professional_details": {"licenses": [{"state": "NY", "expiry_date": expired_date}]},
            "network_info": {"insurance_networks": ["Aetna"]}
        }
        report = self.agent.analyze_provider(data)
        # 100 - 15 (Outdated High)
        self.assertEqual(report["quality_score"], 85)
        
        outdated = next(iss for iss in report["issues"] if iss["type"] == "outdated_data")
        self.assertIn("expired", outdated["message"])

if __name__ == '__main__':
    unittest.main()
