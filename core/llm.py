import logging
import os
import time
from pydantic import BaseModel
import openai

log = logging.getLogger("leadradar")

GROQ_BASE = "https://" + ".".join(["api", "groq", "com"]) + "/openai/v1"
GEMINI_BASE = "https://" + ".".join(["generativelanguage", "googleapis", "com"]) + "/v1beta/openai/"

PROVIDERS = {
    "groq": {
        "key": "GROQ_API_KEY",
        "model": "llama-3.3-70b-versatile",
        "base_url": GROQ_BASE,
    },
    "gemini": {
        "key": "GEMINI_API_KEY",
        "model": "gemini-2.5-flash",
        "base_url": GEMINI_BASE,
    },
}

class LLM:
    def __init__(self):
        self.clients = {}
        for name, spec in PROVIDERS.items():
            key = os.environ.get(spec["key"], "").strip()
            if key:
                self.clients[name] = openai.OpenAI(api_key=key, base_url=spec["base_url"])

        if not self.clients:
            raise SystemExit("No LLM API keys found in environment.")

    def parse(self, system: str, user: str, schema: type[BaseModel]) -> BaseModel:
        """Attempts parsing with automatic fallback and pacing."""
        for provider_name, client in self.clients.items():
            try:
                log.info(f"Attempting {provider_name}...")
                completion = client.beta.chat.completions.parse(
                    model=PROVIDERS[provider_name]["model"],
                    messages=[{"role": "system", "content": system}, {"role": "user", "content": user}],
                    response_format=schema,
                )
                time.sleep(2.5)
                return completion.choices[0].message.parsed
            except Exception as e:
                log.warning(f"{provider_name} failed: {e}. Retrying with next provider...")
                time.sleep(2.5)

        raise Exception("All LLM providers failed.")


