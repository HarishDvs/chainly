"""
One place for the Groq chat call. The model is a setting (GROQ_MODEL) because Groq retires models:
llama-3.3-70b-versatile was shut down on 2026-08-16, and its named replacement is openai/gpt-oss-120b.

Groq's free tier allows 8,000 tokens per minute for gpt-oss-120b, so: gpt-oss models are asked for low
reasoning effort (fewer hidden reasoning tokens), and a rate-limited call waits as long as Groq says
("try again in 20.5s") and retries, at most twice.
"""
import os
import re
import time

from groq import Groq, RateLimitError

DEFAULT_MODEL = "openai/gpt-oss-120b"
RETRIES = 2
MAX_WAIT_S = 30.0


def model_name() -> str:
    return os.getenv("GROQ_MODEL") or DEFAULT_MODEL


def _wait_seconds(err: Exception) -> float:
    m = re.search(r"try again in ([0-9.]+)s", str(err))
    return round(min(float(m.group(1)) + 1, MAX_WAIT_S), 1) if m else 10.0


def call_groq(api_key: str, prompt: str, temperature: float) -> str:
    client = Groq(api_key=api_key)
    model = model_name()
    extra = {"reasoning_effort": "low"} if model.startswith("openai/gpt-oss") else {}
    for attempt in range(RETRIES + 1):
        try:
            response = client.chat.completions.create(
                model=model,
                messages=[{"role": "user", "content": prompt}],
                temperature=temperature,
                **extra,
            )
            return response.choices[0].message.content
        except RateLimitError as err:
            if attempt == RETRIES:
                raise
            time.sleep(_wait_seconds(err))
    raise AssertionError("unreachable")
