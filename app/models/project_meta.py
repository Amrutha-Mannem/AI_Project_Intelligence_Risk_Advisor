from pydantic import BaseModel, Field
import uuid
from typing import List, Optional

class ProjectMeta(BaseModel):
    """Metadata for a logical project grouping uploaded documents."""
    id: str = Field(default_factory=lambda: uuid.uuid4().hex, alias="project_id")
    name: str
    description: Optional[str] = None
    document_ids: List[str] = Field(default_factory=list)
