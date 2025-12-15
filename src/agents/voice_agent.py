import os
import requests
import json
from typing import Optional, Dict, Any

class VoiceAgent:
    """
    Agent 5: The 'Voice Notifier' (Vapi.ai)
    Role: Calls the provider to inform them of their application status.
    """
    
    
    def __init__(self, api_key: Optional[str] = None):
        self.api_key = (api_key or os.environ.get("VAPI_API_KEY", "")).strip()
        self.base_url = "https://api.vapi.ai/call"
        
        # Default Assistant ID if verified/configured in Vapi Dashboard
        # If not provided, we can send a 'squad' or transient assistant config payload.
        self.assistant_id = os.environ.get("VAPI_ASSISTANT_ID") 
        self.phone_number_id = os.environ.get("VAPI_PHONE_NUMBER_ID")
        
        from .data_processing_agent import DataProcessingAgent
        self.processor = DataProcessingAgent()

    def notify_provider(self, phone_number: str, provider_name: str, status: str, reason: str) -> Dict[str, Any]:
        """
        Initiates an outbound call to the provider.
        """
        if not self.api_key:
            return {
                "status": "skipped",
                "message": "VAPI_API_KEY not set. Voice notification skipped (Mock Mode)."
            }
        
        # FIX: Ensure E.164 format
        clean_phone = self.processor.clean_phone(phone_number)
        if not clean_phone:
             print(f"[VoiceAgent] Error: Invalid phone number {phone_number}")
             return {"status": "error", "message": "Invalid phone number"}


        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json"
        }

        # prompt construction based on status
        system_message = self._construct_system_message(provider_name, status, reason)
        first_message = self._construct_first_message(provider_name, status)

        if self.assistant_id:
            # Use Persistent Assistant with Overrides
            # Note: Should check if 'model' needs to be inside 'assistantOverrides' directly or usually deep merged.
            # Vapi API suggests assistantOverrides takes the same shape as 'assistant' object.
            payload = {
                "phoneNumberId": self.phone_number_id,
                "customer": {"number": clean_phone},
                "assistantId": self.assistant_id,
                "assistantOverrides": {
                    "firstMessage": first_message,
                    "model": {
                        "provider": "openai", # Often required to specify provider again if overriding model config
                        "model": "gpt-4o-mini",
                        "messages": [
                             {
                                "role": "system",
                                "content": system_message
                             }
                        ]
                    }
                }
            }
        else:
            # Use Transient Assistant (Full Config)
            payload = {
              "phoneNumberId": self.phone_number_id,
              "customer": {"number": phone_number},
              "assistant": {
                "firstMessage": first_message,
                "model": {
                  "provider": "openai",
                  "model": "gpt-4o-mini",
                  "messages": [
                    {
                      "role": "system",
                      "content": system_message
                    }
                  ]
                },
                "voice": {
                    "provider": "11labs",
                    "voiceId": "burt" 
                }
              }
            }
        
        # If the user has a specific assistant ID configured, we could use that instead of the transient config above.
        # But transient is better for dynamic messages like "Reason: X".
        
        try:
            response = requests.post(self.base_url, headers=headers, json=payload)
            response.raise_for_status()
            return {
                "status": "success",
                "call_id": response.json().get("id"),
                "details": response.json()
            }
        except Exception as e:
            error_details = ""
            if hasattr(e, 'response') and e.response:
                error_details = f"Details: {e.response.text}"
            return {
                "status": "error",
                "message": f"{str(e)} {error_details}"
            }

    def _construct_first_message(self, name: str, status: str) -> str:
        s = status.upper()
        # PRIORITIZE FAILURE / REVIEW STATUSES FIRST
        # Check for explicit negatives that might contain the word "VERIFIED" (e.g. "NOT VERIFIED", "VERIFIED: FALSE")
        if "NOT VERIFIED" in s or "REJECTED" in s or "UNABLE" in s or "FAIL" in s or "FALSE" in s or "DENIED" in s or "NO" in s:
             return f"Hello {name}, I am calling from the Provider Network regarding the status of your application."
        elif "NEEDS_REVIEW" in s or "NEEDS REVIEW" in s or "REVIEW" in s:
             return f"Hello {name}, I am calling from the Provider Network regarding your recent application. We need a bit more information."
        elif "VERIFIED" in s:
            return f"Hello, is this {name}? I am calling from the Provider Network to inform you that your application has been verified."
        else: 
             return f"Hello {name}, I am calling from the Provider Network regarding the status of your application."

    def _construct_system_message(self, name: str, status: str, reason: str) -> str:
        base_prompt = (
            f"You are a helpful, professional assistant for a Healthcare Provider Network. "
            f"You are speaking with {name}."
        )
        
        s = status.upper()
        
        # PRIORITIZE FAILURE / REVIEW STATUSES FIRST
        # These keywords usually indicate a non-verified state.
        if "NOT VERIFIED" in s or "REJECTED" in s or "UNABLE" in s or "FAIL" in s or "FALSE" in s or "DENIED" in s or "NO" in s:
             return (
                f"{base_prompt} "
                f"Inform them that unfortunately their application was NOT APPROVED at this time. "
                f"You MUST explicitly state the reason: '{reason}'. "
                f"Do not summarize the reason, read it clearly. "
                f"Advise them to contact support if they believe this is an error."
            )
        elif "NEEDS_REVIEW" in s or "NEEDS REVIEW" in s or "REVIEW" in s:
            return (
                f"{base_prompt} "
                f"Inform them that their application requires MANUAL REVIEW. "
                f"You MUST explicitly state the reason: '{reason}'. "
                f"Ask them to check their email for a document upload link. The team will contact them shortly."
            )
        elif "VERIFIED" in s:
            return (
                f"{base_prompt} "
                f"Inform them that their verification was SUCCESSFUL. "
                f"They are now listed in the Master Directory. "
                f"Ask if they have any questions about their listing. Be brief and polite."
            )
        else:
             # Fallback for unknown status (Treat as Needs Review/Generic to be safe)
             return (
                f"{base_prompt} "
                f"Inform them that we are processing their application. "
                f"Current status: {status}. "
                f"Ask them to contact support for more details."
            )
