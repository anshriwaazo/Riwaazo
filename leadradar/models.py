from typing import Any, Dict, List, Optional
from pydantic import BaseModel, ConfigDict


class Item(BaseModel):
    model_config = ConfigDict(extra="allow")

    title: str = ""
    url: str = ""
    snippet: str = ""
    source: str = ""
    city: str = ""
    published_at: Optional[str] = None
    score: Optional[float] = None
    reason: Optional[str] = None
    metadata: Dict[str, Any] = {}
