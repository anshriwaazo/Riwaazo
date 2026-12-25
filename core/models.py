from pydantic import BaseModel
from datetime import datetime
from typing import Optional

class Item(BaseModel):
    source: str
    native_id: str
    url: str
    title: str
    text: str
    author: Optional[str] = ""
    created_at: Optional[datetime] = None
