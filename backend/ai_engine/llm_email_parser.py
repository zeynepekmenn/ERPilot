"""Bulutistan LLM-based supplier email parser.

This module sends a supplier email to Bulutistan LLMaaS and converts the
model response into the dictionary shape expected by the existing rule-based
decision engine.
"""

from __future__ import annotations

import json
import os
import re
from typing import Any

DEFAULT_BASE_URL = "https://api.bulutistan.ai/v1"
SUPPORTED_EVENT_TYPES = {
    "SupplierDeliveryDelay",
    "SupplierPriceIncrease",
    "SupplierQualityIssue",
    "Unknown",
}


class LLMEmailParserError(RuntimeError):
    """Raised when the LLM request or response parsing fails."""


def _get_required_env(name: str) -> str:
    value = os.getenv(name, "").strip()

    if not value:
        raise LLMEmailParserError(
            f"Missing environment variable: {name}. "
            f"Set it before starting the mail listener."
        )

    return value


def _build_client() -> Any:
    api_key = _get_required_env("BULUTISTAN_API_KEY")
    base_url = os.getenv(
        "BULUTISTAN_BASE_URL",
        DEFAULT_BASE_URL,
    ).strip()

    try:
        from openai import OpenAI
    except (ImportError, SyntaxError) as exc:
        raise LLMEmailParserError(
            "OpenAI-compatible client could not be loaded; Regex parser will be used."
        ) from exc

    return OpenAI(
        api_key=api_key,
        base_url=base_url,
        timeout=60.0,
        max_retries=2,
    )


def _build_prompt(subject: str, body: str) -> str:
    return f"""
You are an ERP supplier-email extraction service.
Analyze the email and return exactly one valid JSON object.
Do not return markdown, explanation, comments, or code fences.

Allowed event_type values:
- SupplierDeliveryDelay
- SupplierPriceIncrease
- SupplierQualityIssue
- Unknown

Extraction rules:
1. Never invent information.
2. Use null for missing numeric or date values.
3. Use an empty string for missing text values.
4. Keep purchase_order in its original format, for example PO-2026-00050.
5. Return quantity and affected_quantity as integers when available.
6. Return old_price and new_price as numbers when available.
7. Prefer ISO date format YYYY-MM-DD when the date can be resolved safely.
8. If the email does not match a supported supplier event, use event_type Unknown.

Required JSON schema:
{{
  "event_type": "Unknown",
  "purchase_order": "",
  "product": "",
  "quantity": null,
  "affected_quantity": null,
  "old_price": null,
  "new_price": null,
  "currency": "",
  "effective_date": null,
  "old_delivery_date": null,
  "new_delivery_date": null,
  "issue": "",
  "supplier": ""
}}

EMAIL SUBJECT:
{subject}

EMAIL BODY:
{body}
""".strip()


def _extract_json_object(raw_text: str) -> dict[str, Any]:
    text = raw_text.strip()

    if text.startswith("```"):
        text = re.sub(
            r"^```(?:json)?\s*",
            "",
            text,
            flags=re.IGNORECASE,
        )
        text = re.sub(r"\s*```$", "", text)

    try:
        parsed = json.loads(text)

    except json.JSONDecodeError:
        start = text.find("{")
        end = text.rfind("}")

        if start == -1 or end == -1 or end <= start:
            raise LLMEmailParserError(
                "Bulutistan response did not contain a valid JSON object."
            )

        try:
            parsed = json.loads(text[start : end + 1])

        except json.JSONDecodeError as exc:
            raise LLMEmailParserError(
                f"Bulutistan returned invalid JSON: {exc}"
            ) from exc

    if not isinstance(parsed, dict):
        raise LLMEmailParserError(
            "Bulutistan response must be a JSON object."
        )

    return parsed


def _to_optional_int(value: Any) -> int | None:
    if value is None or value == "":
        return None

    if isinstance(value, bool):
        return None

    try:
        return int(
            float(
                str(value).replace(",", "").strip()
            )
        )

    except (TypeError, ValueError):
        return None


def _to_optional_float(value: Any) -> float | None:
    if value is None or value == "":
        return None

    if isinstance(value, bool):
        return None

    try:
        return float(
            str(value).replace(",", "").strip()
        )

    except (TypeError, ValueError):
        return None


def _to_text(value: Any) -> str:
    if value is None:
        return ""

    return str(value).strip()


def _normalize_result(
    data: dict[str, Any],
) -> dict[str, Any]:
    event_type = (
        _to_text(data.get("event_type"))
        or "Unknown"
    )

    if event_type not in SUPPORTED_EVENT_TYPES:
        event_type = "Unknown"

    return {
        "event_type": event_type,
        "purchase_order": _to_text(
            data.get("purchase_order")
        ),
        "product": _to_text(
            data.get("product")
        ),
        "quantity": _to_optional_int(
            data.get("quantity")
        ),
        "affected_quantity": _to_optional_int(
            data.get("affected_quantity")
        ),
        "old_price": _to_optional_float(
            data.get("old_price")
        ),
        "new_price": _to_optional_float(
            data.get("new_price")
        ),
        "currency": _to_text(
            data.get("currency")
        ),
        "effective_date": _to_text(
            data.get("effective_date")
        ),
        "old_delivery_date": _to_text(
            data.get("old_delivery_date")
        ),
        "new_delivery_date": _to_text(
            data.get("new_delivery_date")
        ),
        "issue": _to_text(
            data.get("issue")
        ),
        "supplier": _to_text(
            data.get("supplier")
        ),
    }


def parse_email_with_llm(
    subject: str,
    body: str,
) -> dict[str, Any]:
    """Parse one supplier email using Bulutistan LLMaaS.

    Environment variables:
        BULUTISTAN_API_KEY: Required inference API key.
        BULUTISTAN_MODEL: Required model ID from the Bulutistan Models page.
        BULUTISTAN_BASE_URL: Optional, defaults to
            https://api.bulutistan.ai/v1
    """

    if not subject.strip() and not body.strip():
        raise LLMEmailParserError(
            "Email subject and body are both empty."
        )

    model = _get_required_env("BULUTISTAN_MODEL")
    client = _build_client()

    try:
        response = client.chat.completions.create(
            model=model,
            messages=[
                {
                    "role": "system",
                    "content": (
                        "You extract structured ERP supplier-event data. "
                        "Return only valid JSON."
                    ),
                },
                {
                    "role": "user",
                    "content": _build_prompt(
                        subject,
                        body,
                    ),
                },
            ],
            temperature=0,
        )

    except Exception as exc:
        raise LLMEmailParserError(
            f"Bulutistan API request failed: {exc}"
        ) from exc

    if not response.choices:
        raise LLMEmailParserError(
            "Bulutistan returned no completion choices."
        )

    content = response.choices[0].message.content

    if not content:
        raise LLMEmailParserError(
            "Bulutistan returned an empty response."
        )

    parsed = _extract_json_object(content)

    return _normalize_result(parsed)
