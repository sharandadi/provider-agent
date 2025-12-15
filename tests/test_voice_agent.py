import unittest
from unittest.mock import patch, MagicMock
from src.agents.voice_agent import VoiceAgent

class TestVoiceAgent(unittest.TestCase):

    def setUp(self):
        self.agent = VoiceAgent(api_key="test_key")
        self.agent.phone_number_id = "test_phone_id"

    @patch("src.agents.voice_agent.requests.post")
    def test_notify_provider_verified(self, mock_post):
        # Setup mock
        mock_response = MagicMock()
        mock_response.json.return_value = {"id": "call_123", "status": "queued"}
        mock_response.status_code = 201
        mock_post.return_value = mock_response

        # Execute
        result = self.agent.notify_provider("1234567890", "Dr. Bob", "VERIFIED", "All good")

        # Verify
        self.assertEqual(result["status"], "success")
        mock_post.assert_called_once()
        
        args, kwargs = mock_post.call_args
        payload = kwargs['json']
        
        # Check payload structure
        self.assertEqual(payload['customer']['number'], "1234567890")
        self.assertIn("verification was SUCCESSFUL", payload['assistant']['model']['messages'][0]['content'])

    @patch("src.agents.voice_agent.requests.post")
    def test_notify_provider_needs_review(self, mock_post):
        mock_response = MagicMock()
        mock_response.json.return_value = {"id": "call_456"}
        mock_post.return_value = mock_response

        # Execute
        result = self.agent.notify_provider("1234567890", "Dr. Jane", "NEEDS_REVIEW", "Missing License")

        # Verify
        args, kwargs = mock_post.call_args
        payload = kwargs['json']
        self.assertIn("MANUAL REVIEW", payload['assistant']['model']['messages'][0]['content'])
        self.assertIn("Missing License", payload['assistant']['model']['messages'][0]['content'])

    def test_missing_api_key(self):
        agent = VoiceAgent(api_key=None)
        result = agent.notify_provider("123", "Test", "VERIFIED", "")
        self.assertEqual(result["status"], "skipped")
        self.assertIn("Mock Mode", result["message"])

if __name__ == "__main__":
    unittest.main()
