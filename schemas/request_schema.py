from pydantic import BaseModel, Field
from typing import List, Optional


class RiskRequest(BaseModel):
    rating: float = Field(..., ge=0.0, le=5.0)
    tags: List[str]
    comment: Optional[str] = None