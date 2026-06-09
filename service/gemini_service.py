import os
import json

import openai
import re

from dotenv import load_dotenv

from service.prompt_builder import build_prompt


def compute_risk_score(rating, tags, comment=None):
    """Deterministic risk score (0-100) computed from rating, tags, and optional comment.

    - Higher ratings reduce risk (5.0 -> 0, 0 -> 100).
    - Tag input is treated as direct qualitative signal rather than a hard-coded sentiment dictionary.
    - Mixed tag signals are balanced by generic negation detection.
    """
    try:
        r = float(rating)
    except Exception:
        r = 3.0

    # base from rating: scale rating to risk where 5 -> 0, 0 -> 100 (linear)
    rating_score = (5.0 - max(0.0, min(5.0, r))) / 5.0 * 100.0

    tags = tags or []
    tag_count = len(tags)
    negation_count = 0
    for t in tags:
        text = str(t).lower()
        if re.search(r"\b(not|never|no|none|cannot|can't|didn't|won't|wasn't|weren't)\b", text, flags=re.IGNORECASE):
            negation_count += 1

    positive_count = max(0, tag_count - negation_count)
    if tag_count == 0:
        tag_modifier = 0
    else:
        tag_modifier = positive_count * -3 + negation_count * 5
        balance_factor = 1.0 - (min(positive_count, negation_count) / tag_count)
        tag_modifier = tag_modifier * balance_factor

    comment_modifier = 0
    if comment:
        comment_text = str(comment).lower()
        if re.search(r"\b(not|never|no|none|cannot|can't|didn't|won't|wasn't|weren't)\b", comment_text, flags=re.IGNORECASE):
            comment_modifier += 4

    score = rating_score + tag_modifier + comment_modifier
    score = max(0.0, min(100.0, score))
    return int(round(score))
load_dotenv()

OPENAI_API_KEY = os.getenv("OPENAI_API_KEY")
if OPENAI_API_KEY:
    openai.api_key = OPENAI_API_KEY

MODEL_NAME = "gpt-3.5-turbo"


def derive_risk_level(score):
    if score >= 70:
        return "High Risk"
    if score >= 40:
        return "Medium Risk"
    return "Low Risk"


def generate_risk_assessment(
    rating,
    tags,
    comment
):
    # Compute deterministic score from rating, tags, and optional comment
    deterministic_score = compute_risk_score(rating, tags, comment)
    deterministic_level = derive_risk_level(deterministic_score)

    # If the OPENAI_API_KEY is not configured, return a deterministic
    # sample response using the computed score to allow local testing.
    if not OPENAI_API_KEY:
        assessment = (
            "The assessment is derived from rating and tags: follow caution based on the risk level."
        )
        return {
            "risk_score": deterministic_score,
            "risk_level": deterministic_level,
            "assessment": assessment,
        }

    prompt = build_prompt(
        rating,
        tags,
        comment,
        deterministic_score,
        deterministic_level,
    )

    response = openai.chat.completions.create(
        model=MODEL_NAME,
        messages=[{"role": "user", "content": prompt}],
        temperature=0.0,
        max_tokens=500,
    )

    # Extract the text content from the OpenAI ChatCompletion response.
    def _extract_text(resp):
        if isinstance(resp, str):
            return resp

        # Handle OpenAI OpenAIObject / dict responses with choices
        choices = None
        if hasattr(resp, "choices"):
            choices = resp.choices
        elif isinstance(resp, dict):
            choices = resp.get("choices")

        if choices:
            try:
                first_choice = choices[0]
            except Exception:
                first_choice = choices

            message = None
            if isinstance(first_choice, dict):
                message = first_choice.get("message")
            else:
                message = getattr(first_choice, "message", None)

            if message is not None:
                if isinstance(message, dict):
                    content = message.get("content")
                else:
                    content = getattr(message, "content", None)

                if isinstance(content, str):
                    return content.strip()

                if content is not None:
                    nested = None
                    if isinstance(content, dict):
                        nested = content.get("text") or content.get("content")
                    else:
                        nested = getattr(content, "text", None) or getattr(content, "content", None)
                    if isinstance(nested, str):
                        return nested.strip()
                    if nested is not None:
                        return str(nested).strip()

                    return str(content).strip()

        return str(resp)

    text = _extract_text(response)
    # Try to parse JSON; if it fails, attempt to extract the first JSON
    # object/array from the text (handles extra commentary or code fences).
    def _extract_json_substring(s: str):
        if not s:
            return None

        # remove common fencing
        s = s.strip()
        # remove triple backticks and language tags
        if s.startswith("```") and s.endswith("```"):
            # strip the outer fences
            inner = "\n".join(s.splitlines()[1:-1]).strip()
            if inner:
                s = inner

        # try direct parse first
        try:
            json.loads(s)
            return s
        except Exception:
            pass

        # find first { or [ and attempt to find matching closing brace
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

        # last-resort: regex-like search for {...}
        # naive fallback: find first '{' and last '}'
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
            return parsed

        # Enforce externally computed score and level.
        parsed["risk_score"] = deterministic_score
        parsed["risk_level"] = deterministic_level

        # Clean the model assessment so it does not mention tags and is exactly 4 sentences.
        assessment = parsed.get("assessment")
        if isinstance(assessment, str) and assessment.strip():
            cleaned = assessment
            for t in tags or []:
                tok = re.escape(str(t))
                cleaned = re.sub(rf"\b{tok}\b", "", cleaned, flags=re.IGNORECASE)

            cleaned = re.sub(r"\s+", " ", cleaned).strip()
            cleaned = re.sub(r"\b(such as|including|like)\b[^.?!]*", "", cleaned, flags=re.IGNORECASE)
            cleaned = re.sub(r"\b(positive indicators?|negative indicators?|positive signals?|negative signals?)\b", "", cleaned, flags=re.IGNORECASE)
            cleaned = re.sub(r"\b(positive|negative)\b\s*(indicators?|signals?)", "", cleaned, flags=re.IGNORECASE)
            cleaned = re.sub(r"\b(indicators?|signals?)\b", "", cleaned, flags=re.IGNORECASE)
            cleaned = re.sub(r"\s+", " ", cleaned).strip()

            sentences = [s.strip() for s in re.split(r'(?<=[.!?])\s+', cleaned) if s.strip()]
            sentences = [s for s in sentences if not re.search(r',\s*,', s) and not re.search(r'\b(such as|including|like)\b', s, flags=re.IGNORECASE) and re.search(r'[A-Za-z0-9]', s)]

            generic = [
                "Recommend monitoring customer interactions and recording outcomes to detect any changes in behavior.",
                "Consider contractual protections for higher-risk engagements and document communications for future reference.",
                "Review the customer relationship regularly to ensure risk remains within acceptable thresholds."
            ]

            if len(sentences) >= 4:
                sentences = sentences[:4]
            else:
                for i in range(4 - len(sentences)):
                    sentences.append(generic[i % len(generic)])

            parsed["assessment"] = " ".join(sentences)
        else:
            parsed["assessment"] = (
                "The overall risk profile reflects the combined effect of the rating, tags, and optional comment. "
                "The assessment is based on these inputs while avoiding direct mention of any tag words. "
                "Recommend monitoring customer interactions and recording outcomes to detect any changes in behavior. "
                "Consider contractual protections for higher-risk engagements and document communications for future reference."
            )

        return parsed

    # Try direct parse
    try:
        return _normalize_response(json.loads(text))
    except Exception:
        candidate = _extract_json_substring(text)
        if candidate:
            try:
                return _normalize_response(json.loads(candidate))
            except Exception:
                pass

    # If still failing, return structured error with raw text for debugging
    return {
        "error": "model_response_not_json",
        "raw_response": text,
    }