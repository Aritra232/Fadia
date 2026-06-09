from pydantic import BaseModel
from typing import List, Optional


class RiskRequest(BaseModel):
    rating: float
    tags: List[str]
    comment: Optional[str] = None