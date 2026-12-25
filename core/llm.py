import json
import logging
import os
import time
from pydantic import BaseModel
import openai

log = logging.getLogger("leadradar")

GROQ_BASE = "https://" + ".".join(["api", "groq", "com"]) + "/openai/v1"
GEMINI_BASE = "https://" + ".".join(["generativelanguage", "googleapis", "com"]) + "/v1beta/openai/"

class LLM:
    def __init__(self):
        self.providers = []

        groq_key = os.environ.get("GROQ_API_KEY", "").strip()
        if groq_key:
            client = openai.OpenAI(api_key=groq_key, base_url=GROQ_BASE)
            model = self._pick_model(client, preferred=["llama-3.3-70b-versatile", "llama-3.1-8b-instant", "mixtral-8x7b-32768", "gemma2-9b-it"])
            if model:
                self.providers.append(("groq", client, model))

        gemini_key = os.environ.get("GEMINI_API_KEY", "").strip()
        if gemini_key:
            client = openai.OpenAI(api_key=gemini_key, base_url=GEMINI_BASE)
            model = self._pick_model(client, preferred=["gemini-2.5-flash", "gemini-2.0-flash", "gemini-1.5-flash", "gemini-pro"])
            if model:
                self.providers.append(("gemini", client, model))

        if not self.providers:
            raise SystemExit("No working LLM providers found. Check GROQ_API_KEY / GEMINI_API_KEY.")

    def _pick_model(self, client: openai.OpenAI, preferred: list[str]) -> str | None:
        """Auto-selects an available live model from the provider's /models list."""
        try:
            available = [m.id.replace("models/", "") for m in client.models.list().data]
            log.info(f"Available models: {available[:6]}")
            for p in preferred:
                for a in available:
                    if p in a:
                        return a
            for a in available:
                if "whisper" not in a and "embed" not in a and "guard" not in a and "tts" not in a:
                    return a
        except Exception as e:
            log.warning(f"Could not list models ({e}), falling back to {preferred[0]}")
            return preferred[0]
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
                # Strip markdown ```json fences if present
                if raw_text.startswith("```"):
                    raw_text = raw_text.split("\n", 1)[-1].rsplit("```", 1)[0].strip()
                parsed_obj = schema.model_validate_json(raw_text)
                time.sleep(2.0)
                return parsed_obj
            except Exception as e:
                log.warning(f"{name} ({model}) failed: {e}. Trying next provider...")
                time.sleep(2.0)

        raise Exception("All LLM providers failed.")



