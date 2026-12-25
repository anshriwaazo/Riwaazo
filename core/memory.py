import json
import os

MEMORY_FILE = "data/memory.json"

def is_duplicate(company_name: str, url: str) -> bool:
    if not os.path.exists(MEMORY_FILE):
        return False
    try:
        with open(MEMORY_FILE, "r") as f:
            memory = json.load(f)
        return company_name in memory or url in memory.values()
    except Exception:
        return False

def mark_as_contacted(company_name: str, url: str):
    os.makedirs("data", exist_ok=True)
    memory = {}
    if os.path.exists(MEMORY_FILE):
        try:
            with open(MEMORY_FILE, "r") as f:
                memory = json.load(f)
        except Exception:
            pass
    memory[company_name] = url
    with open(MEMORY_FILE, "w") as f:
        json.dump(memory, f, indent=2)
