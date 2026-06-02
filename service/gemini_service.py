import os
import json

import google.generativeai as genai

from dotenv import load_dotenv

from service.prompt_builder import build_prompt


load_dotenv()

genai.configure(
    api_key=os.getenv("GEMINI_API_KEY")
)

model = genai.GenerativeModel(
    "gemini-2.5-flash"
)


def generate_risk_assessment(
    rating,
    tags,
    comment
):

    # If the GEMINI_API_KEY is not configured, return a deterministic
    # sample response to allow local testing without calling the API.
    if not os.getenv("GEMINI_API_KEY"):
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

    response = model.generate_content(
        prompt
    )

    # Best-effort extraction of textual content from the GenerativeModel response.
    def _extract_text(resp):
        # direct string
        if isinstance(resp, str):
            return resp

        # common attribute used by some clients
        text = getattr(resp, "text", None)
        if text:
            return text

        # try candidates / outputs /output
        for attr in ("candidates", "outputs", "output"):
            val = getattr(resp, attr, None)
            if val:
                try:
                    first = val[0]
                except Exception:
                    first = val

                # if it's a dict-like structure
                if isinstance(first, dict):
                    # nested content blocks
                    if "content" in first:
                        parts = []
                        for item in first["content"]:
                            if isinstance(item, dict):
                                parts.append(item.get("text") or item.get("text_" ) or "")
                            elif isinstance(item, str):
                                parts.append(item)
                        return "".join(parts).strip()
                    # plain text field
                    if "text" in first:
                        return first["text"].strip()
                    # fallback to stringifying the dict
                    return json.dumps(first)

                # object with attributes
                text = getattr(first, "text", None) or getattr(first, "content", None)
                if isinstance(text, list):
                    parts = []
                    for el in text:
                        if isinstance(el, dict):
                            parts.append(el.get("text",""))
                        elif isinstance(el, str):
                            parts.append(el)
                    return "".join(parts).strip()
                if text:
                    return str(text).strip()

        # fallback to string conversion
        try:
            return str(resp)
        except Exception:
            return ""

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

    # Try direct parse
    try:
        return json.loads(text)
    except Exception:
        candidate = _extract_json_substring(text)
        if candidate:
            try:
                return json.loads(candidate)
            except Exception:
                pass

    # If still failing, return structured error with raw text for debugging
    return {
        "error": "model_response_not_json",
        "raw_response": text,
    }