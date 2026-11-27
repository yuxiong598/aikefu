from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

from .chat import ChatTurnRead

TicketStatus = Literal["pending", "processing", "completed"]


class CreateTicket(BaseModel):
    request_id: UUID
    title: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]
    description: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=5000)]
    conversation_id: UUID | None = None


class UpdateTicketStatus(BaseModel):
    request_id: UUID
    status: Literal["processing", "completed"]
    version: int = Field(ge=1, description="详情中读取的版本号，用于检查并发更新")
    resolution: Annotated[str, StringConstraints(strip_whitespace=True, max_length=5000)] = ""

    @model_validator(mode="after")
    def validate_resolution(self):
        if self.status == "completed" and not self.resolution:
            raise ValueError("完成工单时必须填写处理结果。")
        if self.status == "processing" and self.resolution:
            raise ValueError("开始处理时无需填写完成结果。")
        return self


class ReplyTicket(BaseModel):
    request_id: UUID
    version: int = Field(ge=1)
    content: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=5000)]


class TicketRecordRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    actor_name: str
    action: Literal["processing", "reply", "completed"]
    content: str
    status: TicketStatus
    ticket_version: int
    created_at: datetime


class TicketSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    title: str
    status: TicketStatus
    version: int
    created_at: datetime
    updated_at: datetime
    conversation_id: UUID | None


class TicketDetail(TicketSummary):
    description: str
    conversation_snapshot: list[ChatTurnRead]
    resolution: str
    records: list[TicketRecordRead]
