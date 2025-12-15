import re
import os
import json
from typing import Dict, Any, List, Optional
from duckduckgo_search import DDGS
from scrapegraphai.graphs import SmartScraperGraph
from src.utils import normalize_address # <-- NEW IMPORT
try:
    from thefuzz import fuzz 
except ImportError:
    fuzz = None

# Playwright removed in favor of Serper API
sync_playwright = None

# Try importing OpenAI (needed for the object structure)
try:
    from openai import OpenAI
except ImportError:
    OpenAI = None

class WebValidationAgent:
    """
    Agent 2: The 'Detective'
    Role: Verifies contact info by intelligently generating search queries, 
          analyzing results using LLM synthesis, and executing targeted scrapes.
    """
    
    def __init__(self, api_key: Optional[str] = None):
        """
        Initializes the client, prioritizing GEMINI_API_KEY for quota reasons.
        """
        self.client = None
        # Initialize default API keys from environment
        self.gemini_key = os.environ.get("GEMINI_API_KEY")
        self.openai_key = os.environ.get("OPENAI_API_KEY")
        self.serper_key = os.environ.get("SERPER_API_KEY")
        
        # Initialize self.model_name early
        self.model_name = "gemini-2.5-flash" if self.gemini_key else "gpt-4o-mini"
        self.api_key = api_key or self.gemini_key or self.openai_key

        
        # --- FIX 2: Prioritize ScrapeGraphAI API Key if available ---
        # If SCRAPEGRAPH_API_KEY is present, we use their hosted service which is more robust.
        self.sg_api_key = os.environ.get("SCRAPEGRAPH_API_KEY")
        
        # [DEBUG FIX] Disabling Hosted Service logic to force Local Engine + Native Gemini
        # if self.sg_api_key:
        #     print("   [Web Agent] 🚀 ScrapeGraphAI API Key found. Using hosted Cloud Service.")
        #     self.graph_config = {
        #         "api_key": self.sg_api_key
        #     }
        # else:
        if True: # Force Local Path
            print("   [Web Agent] Using Local/LLM-based ScrapeGraph execution.")
            # Fallback to local LLM config (Gemini/OpenAI) as previously defined
            
            # Standard LLM Config Setup (Existing Logic)
            base_url = None
            if self.gemini_key:
                base_url = "https://generativelanguage.googleapis.com/v1beta/openai/" 
                self.graph_config = {
                    "llm": {
                        "api_key": self.gemini_key,
                        "openai_api_key": self.gemini_key, # Explicitly pass for ChatOpenAI
                        "model": "openai/gemini-2.5-flash", 
                        "base_url": base_url,
                        "temperature": 0.0,
                    },
                    "verbose": True,
                    "headless": True,
                }
            else:
                self.graph_config = {
                    "llm": {
                        "api_key": self.openai_key,
                        "openai_api_key": self.openai_key, # Explicitly pass for ChatOpenAI
                        "model": "openai/gpt-4o-mini",
                        "temperature": 0.0,
                    },
                    "verbose": True,
                    "headless": True,
                }

        # Initialize LLM Client for Query Generation (distinct from Graph Config)
        self.client_api_key = self.gemini_key or self.openai_key
        if self.client_api_key:
             base = "https://generativelanguage.googleapis.com/v1beta/openai/" if self.gemini_key else None
             self.client = OpenAI(api_key=self.client_api_key, base_url=base)
        else:
             print("   [Web Agent] Warning: Helper LLM client not initialized.") 


    def _search_google(self, query: str) -> List[Dict[str, str]]:
        """
        Executes a Google Search using the Serper.dev API.
        Returns a list of dicts: {'href': url, 'title': title}
        """
        if not self.serper_key:
            print("   [Web Agent] SERPER_API_KEY not found. Skipping Google Search.")
            return []

        results = []
        try:
            import requests
            url = "https://google.serper.dev/search"
            payload = json.dumps({"q": query, "num": 10})
            headers = {
                'X-API-KEY': self.serper_key,
                'Content-Type': 'application/json'
            }
            
            print(f"   [Web Agent] 🌐 Serper (Google) Search for: {query[:50]}...")
            response = requests.request("POST", url, headers=headers, data=payload)
            response.raise_for_status()
            
            data = response.json()
            organic = data.get("organic", [])
            
            for item in organic:
                title = item.get("title", "")
                link = item.get("link", "")
                if link and link.startswith('http'):
                     results.append({'href': link, 'title': title})
            
            return results

        except Exception as e:
            print(f"   [Web Agent] Serper Search failed: {e}")
            return []

    def discover_authoritative_url(self, name: str, address: str, npi: str = None, specialty: str = None) -> (str, List[str], List[str]):
        """
        PHASE 1: Search & Discovery.
        Finds the single most authoritative URL for the provider using LLM-optimized queries.
        Returns: (best_url, queries_generated, debug_logs)
        """
        # 1. Generate optimized queries
        queries = self._generate_queries_with_llm(name, address, npi, specialty)
        
        candidates = []
        debug_logs = []
        print(f"   [Web Agent] 🔍 Searching for authorative URL for: {name}...")
        
        # 2. Execute Search (Tiered Strategy)
        # TIER 1: Google (Chrome) Search 
        # TIER 2: DuckDuckGo Fallback
        
        search_sources = ["Google", "DDG"]
        
        for source in search_sources:
            print(f"   [Web Agent] Attempting search via {source}...")
            found_any_via_source = False
            
            for q in queries:
                try:
                    current_results = []
                    if source == "Google":
                        # Be conservative with Google to avoid rate limits - use first query only?
                        # Or maybe try all? The user really wants this. 
                        # Let's try the first 2 queries max.
                        if queries.index(q) > 1: continue 
                        current_results = self._search_google(q)
                    else:
                        # DDG
                        current_results = list(DDGS().text(q, max_results=10))

                    if current_results:
                        found_any_via_source = True
                        for res in current_results:
                            print(f"   [Debug] ({source}) Found: {res.get('href')} - {res.get('title')}")
                            # Deduplicate
                            if res.get('href') not in [c.get('href') for c in candidates]:
                                candidates.append(res)
                
                except Exception as e:
                    msg = f"{source} search error for '{q}': {e}"
                    print(f"   [Web Agent] {msg}")
                    debug_logs.append(msg)
                    continue
            
            # If we found candidates with Google, do we stop?
            # User said "use chrome search first". 
            # If Google returns results, we usually prefer them.
            if source == "Google" and candidates:
                print("   [Web Agent] Google search successful. Skipping DDG fallback.")
                break
        
        if not candidates:
            return "N/A", queries, ["No search results found from Google or DDG."]

        # 3. Select Best URL (Smart Ranking)
        valid_candidates = []
        
        # Skip LOW QUALITY aggregators
        aggregators = [
            'yelp', 'facebook', 'linkedin', 'instagram', 'twitter', 
            'yellowpages', 'whitepages', 'mapquest', 'zoominfo',
            'zhihu.com', 'quora.com', 'pinterest.com', 'redd.it', 'reddit.com',
            'baidu.com', 'zhidao.baidu.com', 'sohu.com', 'sina.com.cn' 
        ]
        
        blocked_tlds = ['.cn', '.ru', '.ro', '.pl', '.ir', '.vn', '.th', '.id']
        blocked_keywords = ['bible', 'scripture', 'lyrics', 'chords', 'recipe', 'game', 'movie', 'song', 'fiction']

        scored_candidates = []
        name_parts = name.lower().replace('.', '').split()
        last_name = name_parts[-1] if name_parts else ""
        
        for cand in candidates:
            url = cand.get('href', '')
            title = cand.get('title', '').lower()
            
            # 1. Blocklist Check
            if any(agg in url for agg in aggregators):
                continue
                
            # 2. TLD Check
            if any(url.endswith(tld) or f"{tld}/" in url for tld in blocked_tlds):
                continue
                
            # 3. Keyword Check (URL)
            if any(kw in url.lower() for kw in blocked_keywords):
                continue
            
            score = 0
            
            # 2. Domain Relevance
            if last_name and last_name in url.lower():
                score += 3
            
            # 3. Name Match in Title
            if name.lower() in title:
                score += 2
                
            # 4. Official Site Signals
            if "official" in title or "home" in title or "website" in title:
                score += 1
                
            # 5. Doximity Boost (EXCLUSIVE)
            if "doximity.com" in url:
                clean_url = url.rstrip('/')
                # FILTER: Reject Homepage or Directory root or other generic pages
                # Added /registration, /about, /find-a-physician, /dialer, /careers based on observed noise
                start_penalty_paths = [
                    "/directory/", "/sign_in", "/login", "/app", "/registration", 
                    "/about", "/find-a-physician", "/dialer", "/careers", "/press", "/research"
                ]
                
                if clean_url.endswith("doximity.com") or any(path in url for path in start_penalty_paths) or "auth.doximity.com" in url or "support.doximity.com" in url:
                    score -= 100 # Penalize generic/irrelevant pages
                elif "/pub/" in url or "/cv/" in url or "/doctor/" in url:
                     score += 60 # Higher boost for profile paths
                else:
                     score += 10 # Small base boost for other doximity pages (uncertain, but maybe useful?)
            
            scored_candidates.append((score, url))
        
        # Sort by score descending
        scored_candidates.sort(key=lambda x: x[0], reverse=True)
        
        if scored_candidates:
             best_match = scored_candidates[0]
             best_url = best_match[1]
             best_score = best_match[0]
             
             print(f"   [Web Agent] 🏆 Selected Best URL (Score {best_score}): {best_url}")
             
             if best_score < 20: 
                 msg = f"Best URL '{best_url}' had low score ({best_score}). Threshold is 20."
                 print(f"   [Web Agent] {msg}")
                 debug_logs.append(msg)
                 best_url = "N/A" # Trigger fallback
             else:
                 return best_url, queries, [] # Success
             
        else:
            debug_logs.append("All candidates filtered out by blocklists.")

        # 4. Fallback: Direct URL Guessing (Hail Mary)
        print("   [Web Agent] 🎲 Search failed to find profile. Attempting direct URL guess...")
        try:
            import requests
            slug_parts = name.lower().replace('.', '').split()
            first = slug_parts[0]
            last = slug_parts[-1]
            
            guesses = [
                f"https://www.doximity.com/pub/{first}-{last}-md",
                f"https://www.doximity.com/pub/{first}-{last}-do",
                f"https://www.doximity.com/cv/{first}-{last}-md", 
                f"https://www.doximity.com/pub/{first}-{last}",
                # Variations with numbers (common for duplicates)
                f"https://www.doximity.com/pub/{first}-{last}-1-md", 
                f"https://www.doximity.com/pub/{first}-{last}-md-1",
            ]
            
            # Add middle name variation if possible
            if len(slug_parts) > 2:
                middle = slug_parts[1]
                guesses.insert(0, f"https://www.doximity.com/pub/{first}-{middle}-{last}-md")
                guesses.insert(1, f"https://www.doximity.com/cv/{first}-{middle}-{last}-md")

            headers = {
                'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36'
            }

            for guess in guesses:
                try:
                    resp = requests.head(guess, headers=headers, timeout=5, allow_redirects=True)
                    print(f"   [Debug] Guessing {guess} -> Status {resp.status_code}")
                    if resp.status_code == 200 and ("doximity.com/pub/" in resp.url or "doximity.com/cv/" in resp.url):
                        print(f"   [Web Agent] 🎯 Direct Guess SUCCESS: {resp.url}")
                        return resp.url, queries, ["Direct guess success"]
                except Exception:
                    continue
            
            debug_logs.append(f"Direct guessing failed. Tried {len(guesses)} variations.")
            
        except ImportError:
            pass

        return "N/A", queries, debug_logs

    def _generate_extraction_prompt_with_llm(self, name: str) -> str:
        """
        Uses LLM to write a specific, robust prompt for ScrapeGraphAI.
        This focuses the scraper on the specific provider we are looking for.
        """
        sys_prompt = f"""
        You are an expert at writing prompts for Web Scraper Agents.
        Write a precise instruction for a scraper to extract details for: "{name}" from their Doximity profile.
        
        The scraper needs to find:
        1. Contact Phone (priority).
        2. Office Hours.
        3. Full Address (Street, City, State, Zip).
        4. Medical License (State + Number).
        5. Education (Medical School, Residency).
        6. Professional Memberships / Certifications.
        
        The output format MUST be a JSON object.
        Focus on finding data specifically for "{name}" if mentioned.
        Keep the prompt concise but strict about JSON format.
        """
        
        if self.client:
            try:
                response = self.client.chat.completions.create(
                    model=self.model_name,
                    messages=[{"role": "user", "content": sys_prompt}],
                    temperature=0.7 
                )
                return response.choices[0].message.content.strip()
            except Exception:
                pass
                
        return f"Extract contact details for {name} from Doximity. Fields: contact_phone, office_hours, address, licenses, education, memberships."

    def extract_provider_details(self, url: str, name: str) -> Dict[str, Any]:
        """
        PHASE 2: Structured Extraction.
        Uses ScrapeGraphAI to pull specific JSON fields from the authoritative URL.
        """
        if url == "N/A":
            return {}

        print(f"   [Web Agent] 🕸️ extracting structured data from: {url[:50]}...")
        
        try:
            # DYNAMIC PROMPT GENERATION
            # "Use the llm api to generate the prompts for it to use"
            prompt = self._generate_extraction_prompt_with_llm(name)
            
            # Append Schema requirements to ensure JSON structure matches what we code expects
            # (We give the LLM flexibility on *how* to find it, but enforce the schema structure)
            prompt += """
            
            IMPORTANT: Output must be a valid JSON object with keys:
            - contact_phone (string, E.164)
            - office_hours (object)
            - street_address (string)
            - city (string)
            - state (string)
            - zip_code (string)
            - licenses (list of strings or objects)
            - education (list of strings)
            - memberships (list of strings)
            If a field is missing, use null.
            """
            
            smart_scraper_graph = SmartScraperGraph(
                prompt=prompt,
                source=url,
                config=self.graph_config
            )

            result = smart_scraper_graph.run()
            
            # Ensure we get a dict back
            if isinstance(result, str):
                try:
                    clean_res = result.replace('```json', '').replace('```', '').strip()
                    return json.loads(clean_res)
                except json.JSONDecodeError:
                    return {"raw_text": result}
            
            return result if isinstance(result, dict) else {}

        except Exception as e:
            print(f"   [Web Agent] Extraction failed: {e}")
            import traceback
            traceback.print_exc()
            return {}

    def _generate_queries_with_llm(self, name: str, address: str, npi: str = None, specialty: str = None) -> List[str]:
        """
        Uses LLM to dynamically generate high-quality, varied search queries.
        """
        
        # Determine City for fallback
        if not self.client:
            # Fallback to simple hardcoded query if LLM is unavailable
            # Use multiple variations to ensure we find it on DDG
            city = address.split(',')[1].strip() if ',' in address else address.split()[-1]
            return [
                f"site:doximity.com {name} {city}",        # Strict
                f"Doximity {name} {city}",                 # Keyword
                f"Doximity {name} {specialty or 'doctor'}", # Specialty
                f"Doximity {name} MD",                     # Credential Guess
                f"Doximity {name}"                         # Broadest
            ]

        # Determine City for fallback
        city = "City"
        parts = address.split(',')
        if len(parts) >= 2:
            city = parts[-2].strip() 
        else:
            city = address.split()[-1]

        # Safety Check: If name is too short/generic (e.g. "John"), append qualifier
        if len(name.split()) < 2:
            print(f"   [Web Agent] Warning: Name '{name}' is too generic.")
            name = f"{name} Medical Doctor"

        # Use Specialty in prompt context if available
        provider_context = f"The provider's name is '{name}'."
        if specialty:
            provider_context += f" Their specialty is '{specialty}'."

        prompt = f"""
        You are an expert search query generator for healthcare provider validation.
        {provider_context}
        The input address is '{address}'.
        
        Generate exactly three (3) specific search queries following this strategy:
        
        1. "Doximity Profile": Google search specific to Doximity.
           MUST use format: "site:doximity.com {name} {specialty if specialty else ""} {city}"
           
        2. "Doximity Direct": Direct keyword search.
           Format: "Doximity {name} {city}"
           
        3. "Secondary Doximity": Alternative query.
           Format: "Doximity {name} {specialty}"
        
        RULES: Return ONLY a JSON list of strings.
        Example: ["site:doximity.com {name} {city}", "Doximity {name} {specialty}"]
        """
        
        queries = []
        if self.client:
            try:
                response = self.client.chat.completions.create(
                    model=self.model_name, 
                    messages=[{"role": "user", "content": prompt}],
                    response_format={"type": "json_object"},
                    temperature=0.3
                )
                
                response_data = json.loads(response.choices[0].message.content)
                
                # Parsing Logic for List or Dict response
                if isinstance(response_data, list):
                    if all(isinstance(item, str) for item in response_data):
                        queries = response_data
                elif isinstance(response_data, dict):
                    for value in response_data.values():
                        if isinstance(value, list) and all(isinstance(item, str) for item in value):
                            queries = value
                            break
                    if not queries and 'queries' in response_data:
                        queries = response_data['queries']
            except Exception as e:
                print(f"   [Web Agent Error] LLM query generation failed: {e}. Using fallback query.")
        
        if not queries:
            queries = [f"site:doximity.com {name} {city}"]

        # FORCE DOXIMITY (Sanity Check)
        # Ensure every query targets doximity roughly
        final_queries = []
        for q in queries:
            if "doximity" not in q.lower():
                final_queries.append(f"site:doximity.com {q}")
            else:
                final_queries.append(q)
                
        return final_queries


    def verify_contact_info(self, name: str, address: str, input_phone: str, npi: str = None, specialty: str = None) -> Dict[str, Any]:
        """
        Orchestrates the 2-phase flow: Discovery -> Extraction -> Verification.
        """
        
        clean_input_phone = re.sub(r'\D', '', str(input_phone))
        if len(clean_input_phone) < 7:
            return {"web_verification_status": "Skipped", "reason": "Input phone too short.", "source_url": "N/A"}
        
        # Phase 1: Discovery
        best_url, queries_used, debug_logs = self.discover_authoritative_url(name, address, npi, specialty)
        
        if best_url == "N/A":
             # Construct a clear reason from logs
             reason_details = "; ".join(debug_logs[-3:]) # Last 3 logs
             full_reason = f"No authoritative URL found. Details: {reason_details}"
             return {
                 "web_verification_status": "Unverified", 
                 "reason": full_reason, 
                 "source_url": "N/A",
                 "generated_queries": queries_used
             }

        # Phase 2: Extraction
        extracted_data = self.extract_provider_details(best_url, name)
        extracted_phone = extracted_data.get("contact_phone", "")
        
        clean_extracted_phone = re.sub(r'\D', '', str(extracted_phone))
        
        # Phase 3: Verification Logic
        phone_match = False
        address_match = False
        match_reason = []
        
        # 3a. Phone Verification
        if clean_extracted_phone and (clean_input_phone in clean_extracted_phone or clean_extracted_phone in clean_input_phone):
            phone_match = True
            match_reason.append(f"Phone match ({extracted_phone})")
            
        # 3b. Address Verification (Fuzzy)
        # Construct address string from extracted components
        ext_street = extracted_data.get("street_address") or ""
        ext_city = extracted_data.get("city") or ""
        ext_state = extracted_data.get("state") or ""
        ext_zip = extracted_data.get("zip_code") or ""
        
        extracted_addr_str = f"{ext_street} {ext_city} {ext_state} {ext_zip}".strip()
        
        if extracted_addr_str and fuzz:
            # Normalize both
            norm_input = normalize_address(address)
            norm_extracted = normalize_address(extracted_addr_str)
            
            # Fuzzy Ratio
            score = fuzz.token_set_ratio(norm_input, norm_extracted)
            if score >= 85:
                address_match = True
                match_reason.append(f"Address match ({score}%)")
            else:
                print(f"   [Web Agent] Address Mismatch: '{norm_input}' vs '{norm_extracted}' (Score: {score})")

        # Decision
        is_verified = phone_match or address_match
        
        final_reason = " | ".join(match_reason) if match_reason else f"Mismatch. Site Phone: {extracted_phone}, Site Address: {extracted_addr_str}"
        
        return {
            "web_verification_status": "Verified" if is_verified else "Unverified",
            "reason": final_reason,
            "source_url": best_url,
            "extracted_data": extracted_data,
            "snippet_match": is_verified,
            "generated_queries": queries_used 
        }