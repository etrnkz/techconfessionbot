from pydantic import BaseModel, Field, UUID4
from typing import Optional, List
from datetime import datetime

class ConfessionCreate(BaseModel):
    text: str = Field(min_length=1, max_length=4000)
    tags: List[str] = []

class ConfessionResponse(BaseModel):
    id: int
    confession_number: Optional[int]
    text: str
    tags: List[str]
    status: str
    created_at: datetime
    
    class Config:
        from_attributes = True

class CommentCreate(BaseModel):
    text: str = Field(min_length=1, max_length=2000)
    parent_id: Optional[int] = None

class CommentResponse(BaseModel):
    id: int
    confession_id: int
    anonymous_id: UUID4
    parent_id: Optional[int]
    text: str
    created_at: datetime
    is_deleted: bool
    replies: List['CommentResponse'] = []
    
    class Config:
        from_attributes = True

class UserProfileResponse(BaseModel):
    anonymous_id: UUID4
    confessions: List[ConfessionResponse]
    total_comments: int
    created_at: datetime

class NotificationResponse(BaseModel):
    id: int
    type: str
    confession_id: int
    comment_id: Optional[int]
    is_read: bool
    sent_at: datetime
    
    class Config:
        from_attributes = True
