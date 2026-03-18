import random
from typing import Union

from pydantic import EmailStr

from sqlalchemy.ext.asyncio import AsyncSession

from src.authorization import auth
from src.dao.session_manager import SessionDep
from src.users.dao import UsersDAO
from src.users.schemas import UserRegister
from src.utils import send_email


def prepare_user_data(user_data: UserRegister) -> dict:
    """Подготовка данных пользователя"""
    if user_data.workshop_ids is None:
        user_data.workshop_ids = []
    user_dict = user_data.dict(exclude_unset=True)
    if user_data.password:
        user_dict['password'] = auth.get_password_hash(user_data.password)
    if hasattr(user_data, 'workshop_ids') and 'workshop_ids' in user_dict:
        user_dict.pop('workshop_ids')
    return user_dict


async def send_user_credentials(
        session: SessionDep | AsyncSession,
        state: str,
        email: Union[str, EmailStr] = None, user_id: int = None,
        password: str = None, reset_code: int = None
) -> None:
    """Отправка учетных данных пользователя"""
    message = None
    if state == 'create':
        message = f"Ваш логин: {email}\nВаш пароль: {password}"
    elif state == 'update':
        if email or password:
            user = await UsersDAO.get(session=session, id=user_id)
            if email and user.email == email and not password:
                return
            email = email or user.email
            message = f"Ваш логин: {email}\n"
            if password:
                message += f"Ваш пароль: {password}"
            else:
                message += "Ваш пароль: остался прежним"
    elif state == 'reset':
        message = f"Ваш логин: {email}\nВаш код: {reset_code}"
    if message:
        send_email(email, "Авторизация пользователя", message)


def create_random_code() -> int:
    return int("".join([str(random.randint(1, 9)) for _ in range(6)]))
