# AI Risk Assessment Service

A FastAPI service that generates business risk assessments from customer feedback using OpenAI.

## Features

- Accepts customer feedback in JSON format
- Validates `rating`, `tags`, and optional `comment`
- Uses OpenAI (`OPENAI_API_KEY`) to generate a structured risk response
- Returns:
  - `risk_score`
  - `risk_level`
  - `assessment`

## Requirements

- Python 3.11+
- `pip install -r requirements.txt`

## Setup

1. Copy `.env` from the project root if needed.
2. Add your OpenAI API key:

```env
OPENAI_API_KEY=your_openai_api_key
# Optional: set this only when you want to force a specific model.
# If omitted, the service selects an available chat model for your key.
# OPENAI_MODEL=your_preferred_model
```

3. Install dependencies:

```bash
pip install -r requirements.txt
```

## Run

```bash
uvicorn main:app --reload
```

The API will be available at `http://127.0.0.1:8000`.

## Endpoint

### `POST /risk-assessment`

#### Request body

```json
{
  "rating": 4.7,
  "tags": ["reliable", "prompt"],
  "comment": "Always delivers on time with excellent communication"
}
```

#### Response body

```json
{
  "risk_score": 10,
  "risk_level": "Low Risk",
  "assessment": "..."
}
```

## Notes

- `rating` must be between `0.0` and `5.0`
- `comment` is optional
- The OpenAI model is selected based on the available models supported by your key
