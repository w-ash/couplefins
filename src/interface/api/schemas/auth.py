from pydantic import BaseModel


class LoginRequest(BaseModel):
    name: str
    password: str


class ChangePasswordRequest(BaseModel):
    current_password: str
    new_password: str


class ResetPartnerPasswordRequest(BaseModel):
    # The requester's own password, not the partner's.
    current_password: str
    new_password: str


class AuthPersonResponse(BaseModel):
    name: str


class AuthProvidersResponse(BaseModel):
    apple: bool
