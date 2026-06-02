from pydantic import BaseModel


class RiskResponse(BaseModel):
    risk_score: int
    risk_level: str
    assessment: str