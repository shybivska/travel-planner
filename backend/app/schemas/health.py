from typing import Literal

from pydantic import BaseModel


class HealthResponse(BaseModel):
    server: Literal["ok"]
    database: Literal["ok", "error"]
