import os
import re
from typing import Dict, Any, List, Optional
from duckduckgo_search import DDGS
from scrapegraphai.graphs import SmartScraperGraph

class InformationEnrichmentAgent:
    """
    Agent Role: Information Enrichment.
    Purpose: Fills data gaps (missing license #, NPI, website) by performing 
             targeted web research and intelligent scraping.
    """
    
    def __init__(self):
        # Configuration for ScrapeGraphAI (Shared with WebAgent or separate)
        self.api_key = os.environ.get("GEMINI_API_KEY") or os.environ.get("OPENAI_API_KEY")
        base_url = "https://generativelanguage.googleapis.com/v1beta/openai/" if os.environ.get("GEMINI_API_KEY") else None
        
        if self.api_key:
            self.graph_config = {
                "llm": {
                    "api_key": self.api_key,
                    "model": "openai/gemini-2.5-flash" if os.environ.get("GEMINI_API_KEY") else "openai/gpt-4o-mini",
                    "base_url": base_url,
                },
                "verbose": True,
                "headless": True,
            }
        else:
             print("Warning: No API Key found for Enrichment Agent. Scraping will be disabled.")
             self.graph_config = None

    def enrich_provider(self, provider_data: Dict[str, Any], missing_fields: List[str]) -> Dict[str, Any]:
        """
        Attempts to find values for the specified missing fields.
        Returns a dictionary of found updates {field_name: found_value}.
        """
        updates = {}
        
        # Context for searches
        name = f"{provider_data.get('demographics', {}).get('first_name', '')} {provider_data.get('demographics', {}).get('last_name', '')}"
        state = " ".join([loc.get('state', '') for loc in provider_data.get('locations', [])])
        
        for field in missing_fields:
            if not self.graph_config:
                break # Cannot enrich without LLM
                
            print(f"   [Enrichment] 🔍 Attempting to find missing: {field}...")
            
            # 1. Search Phase
            query = self._generate_search_query(field, name, state)
            url = self._find_promising_url(query)
            
            if url:
                # 2. Scrape Phase
                val = self._extract_value_from_url(url, field, name)
                if val and val != "Not Found":
                     updates[field] = val
                     print(f"   [Enrichment] ✅ Foundation value for {field}: {val}")
            
        return updates

    def _generate_search_query(self, field: str, name: str, state: str) -> str:
        """Generates a targeted search query based on the missing field."""
        if "npi" in field.lower():
            return f"{name} {state} NPI number registry"
        elif "license" in field.lower():
            return f"{name} {state} medical license number verification"
        elif "website" in field.lower() or "url" in field.lower():
            return f"{name} {state} official practice website"
        else:
            return f"{name} {state} {field}"

    def _find_promising_url(self, query: str) -> Optional[str]:
        """Uses DuckDuckGo to find the top result URL."""
        try:
            results = list(DDGS().text(query, max_results=1))
            if results:
                return results[0]['href']
        except Exception as e:
            print(f"   [Enrichment] Search failed: {e}")
        return None

    def _extract_value_from_url(self, url: str, field: str, name: str) -> Optional[str]:
        """Uses SmartScraperGraph to extract the specific data point from the URL."""
        try:
            prompt = f"Extract the {field} for {name} from this page. return ONLY the value, or 'Not Found' if not present."
            
            graph = SmartScraperGraph(
                prompt=prompt,
                source=url,
                config=self.graph_config
            )
            
            result = graph.run()
            # Result might be a dict e.g. {'field': 'value'} or just string depending on scrapegraphai version/prompt
            # Given the prompt asks for ONLY value, let's heuristic check
            
            if isinstance(result, dict):
                 # Try to grab the first value found
                 return str(list(result.values())[0]) if result else None
            return str(result).strip()
            
        except Exception as e:
            print(f"   [Enrichment] Extract failed for {url}: {e}")
            return None
