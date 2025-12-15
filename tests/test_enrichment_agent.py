import unittest
from unittest.mock import MagicMock, patch
import sys
import os

# Add src to path
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '../src')))

from agents.enrichment_agent import InformationEnrichmentAgent

class TestInformationEnrichmentAgent(unittest.TestCase):
    def setUp(self):
         # Mock environ to ensure optional LLM logic triggers (or doesn't) as expected
        with patch.dict(os.environ, {"GEMINI_API_KEY": "fake_key"}):
            self.agent = InformationEnrichmentAgent()

    @patch('agents.enrichment_agent.SmartScraperGraph')
    @patch('agents.enrichment_agent.DDGS')
    def test_enrich_provider_success(self, mock_ddgs, mock_graph_cls):
        # Setup Mock Search
        mock_ddgs_instance = mock_ddgs.return_value
        # return one result
        mock_ddgs_instance.text.return_value = [{'href': 'http://example.com/license'}]
        
        # Setup Mock Scrape
        mock_graph_instance = mock_graph_cls.return_value
        mock_graph_instance.run.return_value = "123456"
        
        provider_data = {
            "demographics": {"first_name": "John", "last_name": "Doe"},
            "locations": [{"state": "NY"}]
        }
        missing_fields = ["professional_details.licenses.license_number"] # Simplified field name logic used in agent
        
        # Call
        updates = self.agent.enrich_provider(provider_data, ["license_number"])
        
        # Verify
        self.assertIn("license_number", updates)
        self.assertEqual(updates["license_number"], "123456")
        
        # Check if search query was reasonable
        args, _ = mock_ddgs_instance.text.call_args
        self.assertIn("John Doe", args[0])
        self.assertIn("NY", args[0])
        self.assertIn("license", args[0].lower())

    @patch('agents.enrichment_agent.SmartScraperGraph')
    @patch('agents.enrichment_agent.DDGS')
    def test_enrich_provider_no_search_results(self, mock_ddgs, mock_graph):
        mock_ddgs_instance = mock_ddgs.return_value
        mock_ddgs_instance.text.return_value = [] # No results
        
        provider_data = {"demographics": {"first_name": "Jane", "last_name": "Doe"}}
        updates = self.agent.enrich_provider(provider_data, ["npi"])
        
        self.assertEqual(updates, {})

if __name__ == '__main__':
    unittest.main()
