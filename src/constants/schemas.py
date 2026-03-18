from typing import Any, Dict, List, Optional

from pydantic import BaseModel


# ----------REQUEST----------
class ConstantRequest(BaseModel):
    name: str
    parent_id: Optional[int] = None
    type: str
    description: Optional[str] = None


# ----------RESPONSE----------
class ConstantsResponse(BaseModel):
    constants: Dict[str, Any]


class ConstantResponse(BaseModel):
    id: int
    name: str
    parent_id: Optional[int] = None
    type: str
    description: Optional[str] = None


class DBConstantsResponse(BaseModel):
    values: List[ConstantResponse]
    total: int
    page: int
    pages: int
    page_size: int
