import unittest
import sys
import os
from unittest.mock import MagicMock, patch

# Add src to path
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '../src')))

from agents.web_agent import WebValidationAgent

class TestWebAgentScrapeGraph(unittest.TestCase):

    @patch('agents.web_agent.SmartScraperGraph')
    def test_extract_provider_details_mock(self, mock_graph_cls):
        """
        Tests that SmartScraperGraph is instantiated and run correctly (Mocked).
        """
        # Setup mock
        mock_instance = mock_graph_cls.return_value
        # Return a dict directly as ScrapeGraphAI would for a JSON prompt
        mock_instance.run.return_value = {"contact_phone": "123-456-7890"}
        
        # Instantiate agent
        agent = WebValidationAgent(api_key="mock_key")
        
        # Call method
        result = agent.extract_provider_details("http://example.com")
        
        # Verify
        mock_graph_cls.assert_called_once()
        _, kwargs = mock_graph_cls.call_args
        self.assertEqual(kwargs['source'], "http://example.com")
        self.assertIn("config", kwargs)
        
        # Result should be the dict itself
        self.assertIsInstance(result, dict)
        self.assertEqual(result["contact_phone"], "123-456-7890")

    @unittest.skipIf(not os.environ.get("GEMINI_API_KEY"), "Skipping live test without API Key")
    def test_extract_provider_details_live(self):
        """
        Live test against a valid URL to verify library integration.
        WARNING: Uses quota.
        """
        agent = WebValidationAgent()
        result = agent.extract_provider_details("https://example.com")
        print(f"\nLive Result: {result}")
        self.assertIsInstance(result, dict)
        # Even if empty, it should be a dict
        self.assertTrue(isinstance(result, dict))

if __name__ == '__main__':
    unittest.main()
