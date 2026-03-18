from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status

from src.authorization import UserDependency, auth
from src.config import Config as cfg
from src.dao.models import User
from src.dao.schemas import PagePaginate
from src.dao.session_manager import SessionDep
from src.users.dao import UsersDAO
from src.users.schemas import (
    CheckCodeResetPass, CreateCodeResetPass, LoginResponse, MsgResponse,
    ResetPass, RolesResponse, UserAuth, UserRegister, UserResponse, UserUpdate,
    UsersResponse
)
from src.users.utils import (
    create_random_code, prepare_user_data, send_user_credentials
)


# ----------USER----------
user_router = APIRouter(prefix='/api/users', tags=['Users'])


@user_router.post("/", response_model=UserResponse)
async def create_user(
    session: SessionDep,
    user_data: UserRegister,
    _=Depends(UserDependency([cfg.UserRoles.ADMIN])) # noqa
) -> User:
    user_dict = prepare_user_data(user_data)
    user = await UsersDAO.create_user(
        session=session,
        user_data=user_data,
        user_dict=user_dict
    )
    await send_user_credentials(
        session=session,
        state='create',
        email=user_data.email,
        password=user_data.password
    )

    return user


@user_router.put("/{user_id}", response_model=UserResponse)
async def update_user(
    session: SessionDep,
    user_id: int,
    user_data: UserUpdate,
    _=UserDependency([cfg.UserRoles.ADMIN]) # noqa
) -> User:
    user_dict = prepare_user_data(user_data)
    user = await UsersDAO.update_user(
        session=session,
        user_id=user_id,
        user_data=user_data,
        user_dict=user_dict
    )

    await send_user_credentials(
        session=session,
        state='update', user_id=user_id, email=user_data.email,
        password=user_data.password
    )

    return user


@user_router.get("/", response_model=UsersResponse)
async def get_users(
    session: SessionDep,
    page: int = Query(1, ge=1, description="Номер страницы"),
    page_size: int = Query(
        -1, ge=-1, le=100, description="Количество элементов на странице"
    ),
    query: Optional[str] = Query(None, description="Поиск по ФИО"),
    role: Optional[str] = Query(None, description="Фильтр по роли"),
    workshop_id: Optional[int] = Query(
        None, description="Фильтр по цеху"
    ),
    alphabet_sort: Optional[bool] = Query(
        True, description="""
            Если True, то сортировка в алфавитном порядке,
            если False, то сортировка в обратном алфавитном порядке
        """
    ),
    _=UserDependency([ # noqa
        cfg.UserRoles.ADMIN,
        cfg.UserRoles.PRODUCTIONMANAGER,
        cfg.UserRoles.QUALITYCONTROLMANAGER
    ])
) -> PagePaginate:
    return await UsersDAO.user_paginate(
        session=session,
        page=page,
        page_size=page_size,
        include_nullable=False,
        search_query=query,
        search_fields=['fio'],
        role=role,
        workshop_id=workshop_id,
        alphabet_sort=alphabet_sort
    )


@user_router.get("/{user_id}", response_model=UserResponse)
async def get_user(
    session: SessionDep,
    user_id: int,
    _=Depends(auth.is_admin_or_self) # noqa
) -> User:
    return await UsersDAO.get(session=session, id=user_id)


@user_router.delete("/{user_id}", response_model=UserResponse)
async def delete_user(
    session: SessionDep,
    user_id: int,
    _=UserDependency([cfg.UserRoles.ADMIN]) # noqa
) -> User:
    user = await UsersDAO.get(session=session, id=user_id)
    await UsersDAO.delete(session=session, id=user_id)
    return user


role_router = APIRouter(prefix='/api/roles', tags=['Users'])


@role_router.get("/", response_model=RolesResponse)
async def get_roles(
    _=UserDependency( # noqa
        [cfg.UserRoles.ADMIN, cfg.UserRoles.WORKSHOPMANAGER, cfg.UserRoles.PRODUCTIONMANAGER] # noqa
    ) # noqa
) -> dict:
    return {"roles": [{"en_name": role} for role in cfg.UserRoles]}


# ----------LOGIN----------
auth_router = APIRouter(prefix='/api/auth', tags=['Auth'])


@auth_router.options("/login")
async def options_login() -> dict:
    return {}


@auth_router.post("/login", response_model=LoginResponse)
async def auth_user(session: SessionDep, user_data: UserAuth) -> dict:
    user = await UsersDAO.get_user_by_email(
        session=session,
        email=user_data.email
    )
    auth.verify_password(
        plain_password=user_data.password, hashed_password=user.password
    )
    access_token = auth.create_access_token({"sub": str(user.id)})
    return {'id': user.id, 'access_token': access_token}


@auth_router.post("/password/reset", response_model=MsgResponse)
async def reset_pass(session: SessionDep, user_data: ResetPass) -> dict:
    user = await UsersDAO.get_user_by_email(
        session=session,
        email=user_data.email
    )
    if user.auth_info == 1:
        await UsersDAO.update(
            session=session,
            id=user.id,
            auth_info=None,
            password=auth.get_password_hash(user_data.password)
        )
        return {'message': 'Пароль изменен.'}

    raise HTTPException(
        status_code=status.HTTP_409_CONFLICT,
        detail='Код не подтвержден.')


# ----------System----------
sys_router = APIRouter(prefix='/api/auth/code', tags=['System', 'Auth'])


@sys_router.post("/send", response_model=MsgResponse)
async def code_send(
        session: SessionDep,
        user_data: CreateCodeResetPass
) -> dict:
    user = await UsersDAO.get_user_by_email(
        session=session,
        email=user_data.email
    )
    # генерируем случайный код сброса
    reset_code = create_random_code()
    await UsersDAO.update(
        session=session,
        id=user.id,
        auth_info=reset_code
    )
    await send_user_credentials(
        session=session,
        state='reset',
        email=user_data.email,
        reset_code=reset_code
    )

    return {'message': 'Код отправлен на почту.'}


@sys_router.post("/check", response_model=MsgResponse)
async def check_code(
        session: SessionDep,
        user_data: CheckCodeResetPass
) -> dict:
    user = await UsersDAO.get_user_by_email(
        session=session,
        email=user_data.email
    )
    if user.auth_info == user_data.code:
        await UsersDAO.update(
            session=session,
            id=user.id,
            auth_info=1
        )
        return {'message': 'Код подтвержден.'}
    raise HTTPException(
        status_code=status.HTTP_409_CONFLICT,
        detail='Код неверный.')
