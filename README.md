# Risk Assessment API

This project is a FastAPI service that evaluates customer risk based on rating, tags, and comment input. It uses OpenAI's `gpt-3.5-turbo` model to generate a structured risk assessment in JSON format.

## Requirements

- Python 3.10+
- `OPENAI_API_KEY` environment variable configured

## Setup

1. Create a virtual environment:
   ```powershell
   python -m venv venv
   .\venv\Scripts\Activate.ps1
   ```

2. Install dependencies:
   ```powershell
   pip install -r requirements.txt
   ```

3. Create a `.env` file with:
   ```dotenv
   OPENAI_API_KEY=your_openai_api_key_here
   ```

## Run

Start the API server with:

```powershell
uvicorn main:app --reload
```

The service will be available at `http://127.0.0.1:8000`.

## API

### POST /risk-assessment

Request body:

```json
{
  "rating": 4.7,
  "tags": ["reliable", "late delivery"],
  "comment": "The customer communicated poorly and paid late on multiple orders."
}
```

Response schema:

```json
{
  "risk_score": 0,
  "risk_level": "Low Risk | Medium Risk | High Risk",
  "assessment": "string"
}
```

## Notes

- The service returns a deterministic sample response when `OPENAI_API_KEY` is not configured.
- The prompt builder is located in `service/prompt_builder.py`.
- Response extraction tries to parse JSON from OpenAI output and returns a structured error with raw text if parsing fails.
