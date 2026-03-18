import re
from typing import List, Optional, Union

from fastapi import HTTPException, status

from pydantic import (
    BaseModel, EmailStr, Field, ValidationInfo, field_validator
)

from src.base_schemas import WorkshopSchema
from src.config import Config as cfg

password_pattern = re.compile(r'^.{1,}$')


# ----------REQUESTS----------
class UserRegister(BaseModel):
    email: EmailStr = Field(description="Электронная почта")
    password: str = Field(min_length=1, max_length=50, description="Пароль, от 1 до 50 знаков")  # noqa
    fio: str = Field(description="ФИО")
    phone: str = Field(description="Номер телефона")
    workshop_ids: Optional[List[int]] = Field(
        description="Список id цехов", default=None
    )
    role: str = Field(description="Роль")

    @field_validator('password')
    def validate_password(cls, v: str) -> str:
        if not password_pattern.match(v):
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail='Пароль должен содержать минимум 1 символ.')
        return v

    @field_validator('fio')
    def validate_fio(cls, v: str) -> str:
        if not re.match(r"^[A-Za-zА-Яа-я\s]*$", v):
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail='ФИО должно содержать только буквы и пробелы.')
        return v

    @field_validator('phone')
    def validate_phone(cls, v: str) -> str:
        if not re.match(r"^(\+7|8)\d{10}$", v):
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail='Номер телефона должен начинаться с +7 или 8 и имень '
                       'длинну 11 цифр.')
        return v

    @field_validator('role')
    def validate_role(cls, v: str, info: ValidationInfo) -> str:
        if v not in cfg.UserRoles:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail='Недопустимая роль.'
            )

        workshop_ids = info.data.get('workshop_ids')

        # Если роль не менеджер цеха
        if v != cfg.UserRoles.WORKSHOPMANAGER:
            if workshop_ids and workshop_ids != []:  # упростил проверку
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                    detail='Цех может быть только у Менеджера цеха.'
                )
        # Если роль менеджер цеха
        else:
            if not workshop_ids or workshop_ids == []:  # упростил проверку
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                    detail='У Менеджера цеха должен быть цех.'
                )

        return v


class UserUpdate(UserRegister):
    email: Union[EmailStr, None] = Field(description="Почта", default=None)
    password: Union[str, None] = Field(min_length=1, max_length=50, description="Пароль, от 5 до 50 знаков", default=None)  # noqa
    fio: Union[str, None] = Field(description="ФИО", default=None)
    phone: Union[str, None] = Field(description="Номер телефона", default=None)
    role: Union[str, None] = Field(description="Роль", default=None)


class UserAuth(BaseModel):
    email: EmailStr = Field(description="Электронная почта")
    password: str = Field(min_length=1, max_length=50, description="Пароль, от 1 до 50 знаков")  # noqa


class CreateCodeResetPass(BaseModel):
    email: EmailStr = Field(description="Электронная почта")


class CheckCodeResetPass(CreateCodeResetPass):
    code: int = Field(description="Код авторизации")


class ResetPass(UserAuth):

    @field_validator('password')
    def validate_password(cls, v: str) -> str:
        if not password_pattern.match(v):
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail='ФИО должно содержать только буквы и пробелы')
        return v


# ----------RESPONSE----------
class MsgResponse(BaseModel):
    message: str


class RoleResponse(BaseModel):
    en_name: str


class RolesResponse(BaseModel):
    roles: List[RoleResponse]


class DbUserResponse(BaseModel):
    id: int
    email: EmailStr
    phone: str
    fio: str
    role: str


class UserResponse(DbUserResponse):
    workshops: Optional[List[WorkshopSchema]] = []


class DbProductResponse(BaseModel):
    id: int
    name: str
    code: str
    measure: str


class UsersResponse(BaseModel):
    values: List[UserResponse]
    total: int
    page: int
    pages: int
    page_size: int


class LoginResponse(BaseModel):
    id: int
    access_token: str = None
