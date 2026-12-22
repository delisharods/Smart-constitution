from datetime import datetime
from typing import Any, Dict, List, Optional, Literal

from pydantic import BaseModel, EmailStr, Field


class UserCreate(BaseModel):
    email: EmailStr
    username: str
    password: str


class UserInDB(BaseModel):
    id: Optional[str] = None
    email: EmailStr
    username: str
    hashed_password: str
    created_at: datetime
    last_active_date: Optional[datetime] = None


class UserPublic(BaseModel):
    id: Optional[str] = None
    email: EmailStr
    username: str
    created_at: datetime


class Token(BaseModel):
    access_token: str
    token_type: str = "bearer"


class UserActivityItem(BaseModel):
    action: str
    details: Dict[str, Any] = Field(default_factory=dict)
    timestamp: datetime = Field(default_factory=datetime.utcnow)
    ip_address: Optional[str] = None
    user_agent: Optional[str] = None
    login_method: Optional[str] = None
    session_id: Optional[str] = None


class UserActivity(BaseModel):
    id: Optional[str] = None
    user_id: str
    activities: List[UserActivityItem] = Field(default_factory=list)
    last_activity_date: Optional[datetime] = None


class LogActivityRequest(BaseModel):
    action: str
    details: Dict[str, Any] = Field(default_factory=dict)
    ip_address: Optional[str] = None
    user_agent: Optional[str] = None
    login_method: Optional[str] = None
    session_id: Optional[str] = None
