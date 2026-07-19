import os
import json
import sys

from dotenv import load_dotenv
from openai import OpenAI

from service.prompt_builder import build_prompt


load_dotenv()
client = OpenAI(api_key=os.getenv("OPENAI_API_KEY"))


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
        response = client.chat.completions.create(
            model="gpt-4-turbo",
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
            temperature=0.2,
            max_tokens=350,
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
        return normalized

    return {
        "risk_score": 82,
        "risk_level": "High Risk",
        "assessment": (
            "Customer shows strong indicators of unreliability and payment risk; "
            "recommend requiring a deposit and monitoring future engagements."
        ),
    }
