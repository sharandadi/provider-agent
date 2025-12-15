import re

def normalize_provider_name(name_str: str) -> str:
    """
    Normalizes a provider name string for optimal search.
    - Flips "Last, First" -> "First Last"
    - Removes titles (Dr, MD, DO, PhD, etc.)
    - Removes special characters
    - Trims whitespace
    """
    if not name_str:
        return ""
        
    s = name_str.strip()
    
    # 1. Flip "Last, First"
    if "," in s:
        parts = s.split(",", 1)
        if len(parts) == 2:
            s = f"{parts[1].strip()} {parts[0].strip()}"
            
    # 2. Remove Common Titles/Suffixes (Case insensitive)
    # Using regex to ensure word boundaries so we don't kill "Drrake"
    titles = [
        r"\bDr\.?\b", r"\bDoctor\b", 
        r"\bM\.?D\.?\b", r"\bD\.?O\.?\b", 
        r"\bPh\.?D\.?\b", r"\bPsy\.?D\.?\b",
        r"\bN\.?P\.?\b", r"\bP\.?A\.?\b",
        r"\bII\b", r"\bIII\b", r"\bIV\b", r"\bJr\.?\b", r"\bSr\.?\b"
    ]
    
    for title in titles:
        s = re.sub(title, "", s, flags=re.IGNORECASE)
        
    # 3. Remove Special Characters (keep alphanumeric and spaces)
    s = re.sub(r"[^a-zA-Z0-9\s]", "", s)
    
    # 4. Collapse multiple spaces
    s = re.sub(r"\s+", " ", s).strip()
    
    return s

def normalize_address(address_str: str) -> str:
    """
    Standardizes address strings for fuzzy matching.
    Expands common abbreviations:
    - St -> Street
    - Rd -> Road
    - Ave -> Avenue
    - Dr -> Drive
    - Blvd -> Boulevard
    - Apt/Ste -> Suite
    - N/S/E/W -> North/South/East/West
    """
    if not address_str:
        return ""
        
    s = address_str.lower().strip()
    
    # Remove punctuation
    s = re.sub(r"[.,]", "", s)
    
    # Expand abbreviations dict
    replacements = {
        r"\bst\b": "street",
        r"\brd\b": "road",
        r"\bave\b": "avenue",
        r"\bdr\b": "drive",
        r"\bln\b": "lane",
        r"\bblvd\b": "boulevard",
        r"\bste\b": "suite",
        r"\bapt\b": "suite", # Treat apt same as suite for matching
        r"\bpkwy\b": "parkway",
        r"\bhwy\b": "highway",
        r"\bsq\b": "square",
        r"\bpl\b": "place",
        r"\bct\b": "court",
        r"\bn\b": "north",
        r"\bs\b": "south",
        r"\be\b": "east",
        r"\bw\b": "west",
        r"\bne\b": "northeast",
        r"\bnw\b": "northwest",
        r"\bse\b": "southeast",
        r"\bsw\b": "southwest",
        r"\bfl\b": "floor"
    }
    
    for pattern, replacement in replacements.items():
        s = re.sub(pattern, replacement, s)
        
    # Collapse multiple spaces
    s = re.sub(r"\s+", " ", s).strip()
    
    return s

def parse_smart_address(address_str: str) -> dict:
    """
    Robust regex-based parser for provider addresses.
    Handles:
    - Zip codes at start or end or middle
    - Missing commas
    - Extra whitespace
    
    Returns: {
        "street": str,
        "city": str, 
        "state": str, 
        "zip_code": str
    }
    """
    if not address_str:
        return {"street": "N/A", "city": "N/A", "state": "N/A", "zip_code": "00000"}
        
    raw = address_str.strip()
    
    # 1. Extract ZIP Code (5 digits, maybe 9 with hyphen)
    # Look for 5 digits surrounded by boundaries
    zip_match = re.search(r'\b(\d{5}(?:-\d{4})?)\b', raw)
    zip_code = "00000"
    
    clean_addr = raw
    if zip_match:
        zip_code = zip_match.group(1)
        # Remove zip from string to make parsing rest easier
        clean_addr = raw.replace(zip_code, "").strip()
        # Clean up double commas or trailing commas
        clean_addr = re.sub(r',\s*,', ',', clean_addr)
        clean_addr = clean_addr.strip(' ,')
        
    # 2. Extract State (2 letter capitalized, usually at end)
    # Regex: comma + space + 2 uppercase letters + end, OR space + 2 uppercase + end
    state = "N/A"
    
    # Regex for state code (limited to 2 uppercase chars)
    # Strategy: Look for standard "City, ST" pattern first
    state_match = re.search(r'(?:,|^|\s)([A-Z]{2})(?:$|,)', clean_addr)
    
    if state_match:
        # If multiple matches, we prefer the one at the end of string
        all_matches = list(re.finditer(r'(?:,|^|\s)([A-Z]{2})(?:$|,)', clean_addr))
        if all_matches:
             state_match = all_matches[-1]
             state = state_match.group(1)
             
    # 3. Component Splitting Strategy
    # Remove State from string if we found it? Or rely on commas?
    # Let's rely on commas first if present.
    
    parts = [p.strip() for p in clean_addr.split(',') if p.strip()]
    street = "N/A"
    city = "N/A"
    
    if len(parts) >= 2:
        # Assume last part is City/State info if we haven't extracted it clearly
        # If we have [Street, City, State], then len=3
        pass
        
    # Refined Logic using the cleaned string without Zip
    
    if len(parts) >= 3:
        # Likely: Street, City, State
        # If State already extracted, then Parts[2] might be just State
        street = parts[0]
        city = parts[1]
        if state == "N/A":
             state = parts[2].split()[0]
             
    elif len(parts) == 2:
        # [Street, City MA] or [Street, City]
        street = parts[0]
        remainder = parts[1]
        
        if state != "N/A":
            # If we found state, try to remove it from remainder to get city
            city = remainder.replace(state, "").strip(" ,")
            if not city: city = remainder # Fallback
        else:
             # Try to find state at end of remainder
             match = re.search(r'\b([A-Z]{2})$', remainder)
             if match:
                 state = match.group(1)
                 city = remainder[:match.start()].strip()
             else:
                 city = remainder

    elif len(parts) == 1:
        # No commas. "55 Fruit St Boston MA"
        val = parts[0]
        
        # We probably found state above.
        if state != "N/A":
            # Remove state match from string
            # Reconstruct regex to remove it safely
            temp = re.sub(r'\b' + state + r'\b', '', val).strip()
            val = temp
            
        # Heuristic: verify if we can split City/Street?
        # Let's assume last word is City if it's not a common street suffix
        # This is hard.
        # Fallback: Split by space, take last 1-2 words as City?
        # Better: Data Processing Agent will fix the rest. 
        # Here we just want a cleaner structure than "MA 02114" as State.
        
        # Basic split: Last word = City
        words = val.split()
        if len(words) > 1:
             city = words[-1]
             street = " ".join(words[:-1])
        else:
             street = val
             
    return {
        "street": street.strip(" ,"),
        "city": city.strip(" ,"),
        "state": state,
        "zip_code": zip_code
    }
