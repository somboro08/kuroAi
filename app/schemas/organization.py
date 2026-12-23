from datetime import datetime
from uuid import UUID
from pydantic import BaseModel, ConfigDict, Field

class OrganizationCreate(BaseModel):
    name: str = Field(min_length=1, max_length=150)

class OrganizationUpdate(BaseModel):
    name: str = Field(min_length=1, max_length=150)

class OrganizationResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    name: str
    owner_id: UUID
    created_at: datetime
