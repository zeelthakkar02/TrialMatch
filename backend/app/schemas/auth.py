"""The shape of auth requests and responses."""

from datetime import datetime
from typing import Annotated
from uuid import UUID

from pydantic import AfterValidator, BaseModel, ConfigDict, EmailStr, Field, SecretStr

Email = Annotated[EmailStr, AfterValidator(str.lower)]


class RegisterRequest(BaseModel):
    email: Email
    password: SecretStr = Field(min_length=10, max_length=128)


class LoginRequest(BaseModel):
    email: Email
    password: SecretStr = Field(max_length=128)


class UserResponse(BaseModel):
    """What the browser may see about a user. The password hash is not in here."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    email: str
    created_at: datetime
