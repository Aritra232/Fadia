from fastapi import FastAPI

from schemas.request_schema import RiskRequest

from service.gemini_service import (
    generate_risk_assessment
)

app = FastAPI()


@app.post("/risk-assessment")
def risk_assessment(
    request: RiskRequest
):

    result = generate_risk_assessment(
        request.rating,
        request.tags,
        request.comment
    )

    return result