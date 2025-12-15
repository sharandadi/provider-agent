import unittest
from unittest.mock import MagicMock, patch
import sys
import os
import json

# Add src to path
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '../src')))

from agents.analytics_agent import AnalyticsAgent

class TestAnalyticsAgent(unittest.TestCase):
    def setUp(self):
        self.agent = AnalyticsAgent()

    def test_generate_report_mocked(self):
        # The agent uses _get_mock_data internally if DB is None, 
        # so we can test the aggregation logic directly.
        report = self.agent.generate_report(30)
        
        # Based on _get_mock_data in src/agents/analytics_agent.py:
        # 1. 90
        # 2. 70
        # 3. 85
        # Avg = (90+70+85)/3 = 81.666 -> 81.7
        
        self.assertEqual(report["total_records_analyzed"], 3)
        self.assertEqual(report["average_quality_score"], 81.7)
        self.assertEqual(report["status_distribution"]["PASSED"], 2)
        self.assertEqual(report["status_distribution"]["NEEDS_ATTENTION"], 1)
        self.assertEqual(report["top_issues"]["missing_info"], 2) # appeared twice in one record
        self.assertEqual(report["top_issues"]["inconsistency"], 1)

if __name__ == '__main__':
    unittest.main()
