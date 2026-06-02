from pydantic import BaseModel
from typing import List


class RiskRequest(BaseModel):
    rating: float
    tags: List[str]
    comment: str