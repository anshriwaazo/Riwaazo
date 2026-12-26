import json
import logging
import os
import time
from pydantic import BaseModel
import openai

log = logging.getLogger("leadradar")

GROQ_BASE = "https://" + ".".join(["api", "groq", "com"]) + "/openai/v1"
GEMINI_BASE = "https://" + ".".join(["generativelanguage", "googleapis", "com"]) + "/v1beta/openai/"

EXCLUDED_KEYWORDS = ("whisper", "embed", "guard", "tts", "orpheus", "audio", "speech", "image", "vision", "veo", "imagen", "gemma-3n")

class LLM:
    groq_delay = 18.0  # >=18s between Groq calls to stay under 8,000 tokens/minute

    def __init__(self):
        # Gemini first, Groq as backup (RexOIs brief).
        self.providers = []

        gemini_key = os.environ.get("GEMINI_API_KEY", "").strip()
        if gemini_key:
            client = openai.OpenAI(api_key=gemini_key, base_url=GEMINI_BASE)
            model = self._pick_model(client, preferred=["gemini-flash-lite-latest"])
            if model:
                self.providers.append(("gemini", client, model))

        groq_key = os.environ.get("GROQ_API_KEY", "").strip()
        if groq_key:
            client = openai.OpenAI(api_key=groq_key, base_url=GROQ_BASE)
            model = self._pick_model(client, preferred=["llama-3.3-70b-versatile", "llama-3.1-8b-instant", "openai/gpt-oss-120b"])
            if model:
                self.providers.append(("groq", client, model))
                self.groq_delay = 18.0

        if not self.providers:
            raise RuntimeError("No working LLM providers found. Check GEMINI_API_KEY / GROQ_API_KEY.")

    def _pick_model(self, client: openai.OpenAI, preferred: list[str]) -> str | None:
        """Selects a real text-generation chat model, strictly excluding audio/TTS/guard models."""
        try:
            available = [
                m.id.replace("models/", "")
                for m in client.models.list().data
                if not any(bad in m.id.lower() for bad in EXCLUDED_KEYWORDS)
            ]
            log.info(f"Filtered chat models: {available[:6]}")
            for p in preferred:
                for a in available:
                    if p == a or (p in a and "preview" not in a):
                        return a
            if available:
                return available[0]
        except Exception as e:
            log.warning(f"Could not list models ({e}), falling back to {preferred[0]}")
        return preferred[0]

    def parse(self, system: str, user: str, schema: type[BaseModel]) -> BaseModel:
        """Calls Groq/Gemini using universal JSON object mode + Pydantic validation."""
        schema_fields = json.dumps(schema.model_json_schema(), indent=2)
        strict_system = (
            f"{system}\n\n"
            f"IMPORTANT: Respond ONLY with valid JSON matching this exact schema:\n{schema_fields}"
        )

        for name, client, model in self.providers:
            try:
                log.info(f"Attempting {name} ({model})...")
                completion = client.chat.completions.create(
                    model=model,
                    messages=[
                        {"role": "system", "content": strict_system},
                        {"role": "user", "content": user},
                    ],
                    response_format={"type": "json_object"},
                    temperature=0.2,
                )
                raw_text = completion.choices[0].message.content.strip()
                if raw_text.startswith("```"):
                    raw_text = raw_text.split("\n", 1)[-1].rsplit("```", 1).strip()
                parsed_obj = schema.model_validate_json(raw_text)
                time.sleep(self.groq_delay if name == "groq" else 5.0)
                return parsed_obj
            except Exception as e:
                log.warning(f"{name} ({model}) failed: {e}. Trying next provider...")
                time.sleep(self.groq_delay if name == "groq" else 5.0)

        raise Exception("All LLM providers failed.")



