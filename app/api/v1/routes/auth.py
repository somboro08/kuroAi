from typing import Annotated
from fastapi import APIRouter, Depends
from fastapi.security import OAuth2PasswordRequestForm
from app.api.dependencies import CurrentUser, DbSession
from app.schemas.auth import LoginResponse, RegisterRequest, UserResponse
from app.services.auth import authenticate_user, register_user

router = APIRouter(prefix="/auth")

@router.post("/register", response_model=UserResponse, status_code=201, summary="Create a user account")
def register(data: RegisterRequest, db: DbSession) -> UserResponse:
    return register_user(db, data)

@router.post("/login", response_model=LoginResponse, summary="Authenticate and receive a JWT")
def login(form: Annotated[OAuth2PasswordRequestForm, Depends()], db: DbSession) -> LoginResponse:
    return LoginResponse(access_token=authenticate_user(db, form.username, form.password))

@router.get("/me", response_model=UserResponse, summary="Get the current user")
def me(user: CurrentUser) -> UserResponse:
    return user
