from datetime import datetime
from pydantic import BaseModel, EmailStr, Field
from app.models import JobStatus, UserRole


# --- Auth & User Schemas ---
class UserCreate(BaseModel):
    email: EmailStr
    password: str = Field(min_length=6)
    full_name: str = Field(min_length=2)
    phone: str | None = None
    role: UserRole = UserRole.CLIENT


class UserOut(BaseModel):
    id: int
    email: EmailStr
    full_name: str
    phone: str | None
    role: UserRole
    is_active: bool

    model_config = {"from_attributes": True}


class Token(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserOut


# --- Job & Log Schemas ---
class JobLogOut(BaseModel):
    id: int
    old_status: JobStatus | None
    new_status: JobStatus
    note: str
    changed_by_id: int | None
    created_at: datetime

    model_config = {"from_attributes": True}


class JobCreate(BaseModel):
    device_name: str = Field(min_length=2)
    serial_number: str | None = None
    issue_description: str = Field(min_length=5)
    estimated_cost_ugx: int = Field(ge=0, default=0)
    deposit_paid_ugx: int = Field(ge=0, default=0)
    client_id: int | None = None  # Admin can create on behalf of a client; clients default to themselves


class JobAssign(BaseModel):
    technician_id: int
    note: str | None = "Assigned technician"


class JobStatusUpdate(BaseModel):
    status: JobStatus
    note: str = Field(min_length=2)
    estimated_cost_ugx: int | None = Field(default=None, ge=0)
    deposit_paid_ugx: int | None = Field(default=None, ge=0)


class JobOut(BaseModel):
    id: int
    ticket_code: str
    device_name: str
    serial_number: str | None
    issue_description: str
    estimated_cost_ugx: int
    deposit_paid_ugx: int
    status: JobStatus
    client_id: int
    technician_id: int | None
    created_at: datetime
    updated_at: datetime
    logs: list[JobLogOut] = []

    model_config = {"from_attributes": True}
