from pydantic import BaseModel

from src.interface.api.schemas.types import NameField, PasswordField


class LoginRequest(BaseModel):
    name: NameField
    password: PasswordField


class ChangePasswordRequest(BaseModel):
    current_password: PasswordField
    new_password: PasswordField


class ConfirmPasswordRequest(BaseModel):
    current_password: PasswordField


class AppleLinkStart(BaseModel):
    url: str


class ResetPartnerPasswordRequest(BaseModel):
    # The requester's own password, not the partner's.
    current_password: PasswordField
    new_password: PasswordField


class AuthPersonResponse(BaseModel):
    name: str


class AuthProvidersResponse(BaseModel):
    apple: bool
