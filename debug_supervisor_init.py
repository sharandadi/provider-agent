import os
from dotenv import load_dotenv
load_dotenv()

try:
    from src.core.autogen_supervisor import AutoGenSupervisor
    print("Attempting to initialize AutoGenSupervisor...")
    supervisor = AutoGenSupervisor()
    print("Initialization successful.")
    print(f"Model: {supervisor.model_to_use}")
    print(f"Config List: {supervisor.config_list}")
    print(f"LLM Config: {supervisor.llm_config}")
except Exception as e:
    print(f"Initialization FAILED: {e}")
    import traceback
    traceback.print_exc()
