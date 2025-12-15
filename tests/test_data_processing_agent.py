import unittest
import sys
import os

# Add src to path so we can import the agent
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '../src')))

from agents.data_processing_agent import DataProcessingAgent

class TestDataProcessingAgent(unittest.TestCase):
    def setUp(self):
        self.processor = DataProcessingAgent()

    def test_clean_phone(self):
        # Valid US numbers
        self.assertEqual(self.processor.clean_phone("415-555-1234"), "+14155551234")
        self.assertEqual(self.processor.clean_phone("(415) 555-1234"), "+14155551234") 
        self.assertEqual(self.processor.clean_phone("1-415-555-1234"), "+14155551234")
        self.assertEqual(self.processor.clean_phone("+1 415 555 1234"), "+14155551234")
        self.assertEqual(self.processor.clean_phone("4155551234"), "+14155551234")
        
        # Invalid numbers or non-US (for now just checking basic digit retention logic or rejection)
        # The agent logic currently returns None for invalid
        self.assertIsNone(self.processor.clean_phone("123")) 
        self.assertIsNone(self.processor.clean_phone("")) 
        self.assertIsNone(self.processor.clean_phone(None)) 

    def test_clean_name(self):
        self.assertEqual(self.processor.clean_name("john doe"), "John Doe")
        self.assertEqual(self.processor.clean_name("JOHN DOE"), "John Doe")
        self.assertEqual(self.processor.clean_name("  john   doe  "), "John Doe")
        # HTML entities
        self.assertEqual(self.processor.clean_name("John&amp;Doe"), "John&Doe") 
        
    def test_clean_address(self):
        self.assertEqual(self.processor.clean_address("  123   Main St   "), "123 Main St")
        self.assertEqual(self.processor.clean_address("123 Main St,   City, ST"), "123 Main St, City, ST")
        # Let's check the implementation: " ".join(address.split()) + strip(). No title casing.
        self.assertEqual(self.processor.clean_address("123 Main St,   City, ST"), "123 Main St, City, ST") 

    def test_process_record(self):
        record = {
            "raw_name": "jane smith",
            "raw_phone": "(555) 123-4567",
            "raw_address": "  789  Broadway  "
        }
        processed = self.processor.process_record(record)
        
        self.assertEqual(processed["name"], "Jane Smith")
        self.assertEqual(processed["phone"], "+15551234567")
        self.assertEqual(processed["address"], "789 Broadway")
        
        # Original keys should remain or be copied? 
        # Implementation says `processed = record.copy()`, so raw keys persist.
        self.assertIn("raw_name", processed)

if __name__ == '__main__':
    unittest.main()
