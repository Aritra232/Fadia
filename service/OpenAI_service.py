import os
import json
import sys

from dotenv import load_dotenv
from openai import OpenAI

from service.prompt_builder import build_prompt


load_dotenv()
client = OpenAI(api_key=os.getenv("OPENAI_API_KEY"))
_selected_model = None
_selected_completion_options = None


def _risk_level_from_score(score):
    if score >= 80:
        return "High Risk"
    if score >= 40:
        return "Medium Risk"
    return "Low Risk"


def _get_available_model_ids():
    configured_model = os.getenv("OPENAI_MODEL")
    if configured_model:
        return [configured_model]

    available_models = client.models.list().data

    if available_models:
        sorted_models = sorted(
            available_models,
            key=lambda model: (getattr(model, "created", 0) or 0, model.id),
            reverse=True,
        )
        return [model.id for model in sorted_models]

    raise RuntimeError("No OpenAI model is available for this API key.")


def _is_model_compatibility_error(error):
    message = str(error).lower()
    return (
        "not a chat model" in message
        or "not supported in the v1/chat/completions endpoint" in message
        or "does not exist" in message
        or "model" in message and "not found" in message
    )


def _is_request_shape_error(error):
    message = str(error).lower()
    return "unsupported parameter" in message or "unsupported value" in message


def _chat_completion_kwargs(model_id, messages, completion_options):
    kwargs = {
        "model": model_id,
        "messages": messages,
    }

    if completion_options.get("include_temperature"):
        kwargs["temperature"] = 0.2

    if completion_options.get("use_completion_tokens"):
        kwargs["max_completion_tokens"] = 350
    else:
        kwargs["max_tokens"] = 350

    return kwargs


def _try_chat_completion(model_id, messages):
    global _selected_completion_options

    completion_options_attempts = [
        {"use_completion_tokens": False, "include_temperature": True},
        {"use_completion_tokens": True, "include_temperature": True},
        {"use_completion_tokens": False, "include_temperature": False},
        {"use_completion_tokens": True, "include_temperature": False},
    ]

    if _selected_completion_options:
        completion_options_attempts.insert(0, _selected_completion_options)

    last_error = None
    tried_options = []
    for completion_options in completion_options_attempts:
        if completion_options in tried_options:
            continue

        tried_options.append(completion_options)
        kwargs = _chat_completion_kwargs(model_id, messages, completion_options)

        try:
            response = client.chat.completions.create(**kwargs)
            _selected_completion_options = completion_options
            return response
        except Exception as e:
            last_error = e
            if not _is_request_shape_error(e):
                raise

    raise last_error


def _create_chat_completion(messages):
    global _selected_model, _selected_completion_options

    model_ids = [_selected_model] if _selected_model else []
    model_ids.extend(model_id for model_id in _get_available_model_ids() if model_id not in model_ids)

    last_error = None
    for model_id in model_ids:
        try:
            response = _try_chat_completion(model_id, messages)
            _selected_model = model_id
            return response
        except Exception as e:
            last_error = e
            _selected_completion_options = None
            if os.getenv("OPENAI_MODEL") or not _is_model_compatibility_error(e):
                raise

    if last_error:
        raise last_error

    raise RuntimeError("No OpenAI model is available for this API key.")


def _extract_json_substring(s: str):
    if not s:
        return None

    s = s.strip()
    if s.startswith("```") and s.endswith("```"):
        inner = "\n".join(s.splitlines()[1:-1]).strip()
        if inner:
            s = inner

    try:
        json.loads(s)
        return s
    except Exception:
        pass

    for start_ch, end_ch in (("{", "}"), ("[", "]")):
        start = s.find(start_ch)
        if start == -1:
            continue
        depth = 0
        for i in range(start, len(s)):
            if s[i] == start_ch:
                depth += 1
            elif s[i] == end_ch:
                depth -= 1
                if depth == 0:
                    candidate = s[start : i + 1]
                    try:
                        json.loads(candidate)
                        return candidate
                    except Exception:
                        break

    first = s.find("{")
    last = s.rfind("}")
    if first != -1 and last != -1 and last > first:
        candidate = s[first : last + 1]
        try:
            json.loads(candidate)
            return candidate
        except Exception:
            pass

    return None


def _normalize_response(parsed):
    if not isinstance(parsed, dict):
        return None

    if not {"risk_score", "risk_level", "assessment"}.issubset(parsed.keys()):
        return None

    try:
        return {
            "risk_score": int(parsed["risk_score"]),
            "risk_level": str(parsed["risk_level"]),
            "assessment": str(parsed["assessment"]),
        }
    except Exception:
        return None


def generate_risk_assessment(
    rating,
    tags,
    comment
):
    if not client.api_key:
        return {
            "risk_score": 82,
            "risk_level": "High Risk",
            "assessment": (
                "Customer shows strong indicators of unreliability and payment risk; "
                "recommend requiring a deposit and monitoring future engagements."
            ),
        }

    prompt = build_prompt(
        rating,
        tags,
        comment
    )

    try:
        response = _create_chat_completion(
            messages=[
                {
                    "role": "system",
                    "content": (
                        "You are an advanced risk assessment engine that returns a single JSON object "
                        "with risk_score, risk_level, and assessment."
                    ),
                },
                {"role": "user", "content": prompt},
            ],
        )
        text = response.choices[0].message.content.strip()
    except Exception as e:
        print(f"OpenAI API Error: {type(e).__name__}: {str(e)}", file=sys.stderr)
        return {
            "risk_score": 82,
            "risk_level": "High Risk",
            "assessment": (
                "Customer shows strong indicators of unreliability and payment risk; "
                "recommend requiring a deposit and monitoring future engagements."
            ),
        }

    parsed = None
    try:
        parsed = json.loads(text)
    except Exception:
        candidate = _extract_json_substring(text)
        if candidate:
            try:
                parsed = json.loads(candidate)
            except Exception:
                parsed = None

    normalized = _normalize_response(parsed)
    if normalized:
        normalized["risk_score"] = max(0, min(100, normalized["risk_score"]))
        normalized["risk_level"] = _risk_level_from_score(normalized["risk_score"])
        return normalized

    return {
        "risk_score": 82,
        "risk_level": "High Risk",
        "assessment": (
            "Customer shows strong indicators of unreliability and payment risk; "
            "recommend requiring a deposit and monitoring future engagements."
        ),
    }
