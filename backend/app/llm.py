from __future__ import annotations

import json
import logging
import os
from typing import TypeVar

import groq
from dotenv import load_dotenv
from groq import AsyncGroq
from pydantic import BaseModel

load_dotenv()
log = logging.getLogger(__name__)

DEFAULT_MODEL = "openai/gpt-oss-20b"
FALLBACK_MODEL = "openai/gpt-oss-120b"
ModelT = TypeVar("ModelT", bound=BaseModel)


class AIUnavailable(Exception):
    """The AI could not be reached or refused us. The message is safe to show to the user."""


async def structured_completion(
    *, system_prompt: str, user_prompt: str, schema: type[ModelT], model: str = DEFAULT_MODEL,
    backup_model: str | None = None,
) -> ModelT:
    """Request schema-constrained JSON and validate it before graph state is updated.

    Each Groq model has its own per-minute token limit, so when `model` is rate-limited we try
    `backup_model` once. Raises AIUnavailable when Groq can't be used, ValueError when the
    model's answer is unusable.
    """
    try:
        return await _complete(system_prompt, user_prompt, schema, model)
    except AIUnavailable as exc:
        if backup_model is None or not isinstance(exc.__cause__, groq.RateLimitError):
            raise
        log.warning("%s is rate-limited, trying %s", model, backup_model)
        return await _complete(system_prompt, user_prompt, schema, backup_model)


async def _complete(system_prompt: str, user_prompt: str, schema: type[ModelT], model: str) -> ModelT:
    api_key = os.getenv("GROQ_API_KEY")
    if not api_key:
        log.error("GROQ_API_KEY is missing from .env")
        raise AIUnavailable("Something went wrong on our side. Please try again later.")
    try:
        # max_retries=0: on a rate limit, switching model is faster than the SDK's wait-and-retry.
        async with AsyncGroq(api_key=api_key, timeout=60, max_retries=0) as client:
            completion = await client.chat.completions.create(
                model=model,
                temperature=0,
                response_format={
                    "type": "json_schema",
                    "json_schema": {
                        "name": schema.__name__,
                        "strict": True,
                        "schema": schema.model_json_schema(),
                    },
                },
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt},
                ],
            )
    except groq.RateLimitError as exc:
        raise AIUnavailable("Too many requests. Try again in a bit.") from exc
    except groq.AuthenticationError as exc:
        log.error("Groq rejected the API key: %s", exc)
        raise AIUnavailable("Something went wrong on our side. Please try again later.") from exc
    except groq.BadRequestError as exc:
        # Usually the model's output failed Groq's schema check: treat it as a bad answer, not an outage.
        raise ValueError(f"Model output was rejected: {exc}") from exc
    except (groq.APIConnectionError, groq.APIStatusError) as exc:
        log.warning("Groq unreachable: %s", exc)
        raise AIUnavailable("The AI service is unreachable right now. Try again in a bit.") from exc
    content = completion.choices[0].message.content
    if not content:
        raise ValueError("The model returned no structured content.")
    return schema.model_validate(json.loads(content))
