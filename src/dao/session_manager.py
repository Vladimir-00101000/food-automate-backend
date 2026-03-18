import logging
from functools import wraps
from typing import Annotated, Any, AsyncGenerator

from fastapi import Depends, HTTPException, status

from sqlalchemy.ext.asyncio import AsyncSession

from src.dao.database import async_session_maker
from src.dao.db_error_handler import DatabaseErrorHandler


logger = logging.getLogger("error_logger")


async def get_db_session() -> AsyncGenerator:
    """Dependency for getting a database session with automatic commit."""
    async with async_session_maker() as session:
        try:
            async with session.begin():
                yield session
        except Exception as e:
            await session.rollback()
            if isinstance(e, HTTPException):
                raise e
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Произошла ошибка при обработке запроса",
            )
        finally:
            await session.close()


SessionDep = Annotated[AsyncSession, Depends(get_db_session)]


class SessionManager:
    """Менеджер сессий для работы с БД"""

    @staticmethod
    def with_session(auto_commit: bool = False):  # noqa
        def decorator(func):  # noqa
            @wraps(func)  # noqa
            async def wrapper(
                cls: Any,
                *args: Any,
                session: AsyncSession = None,
                **kwargs: Any
            ):  # noqa
                try:
                    if session is not None:
                        result = await func(
                            cls, *args, session=session, **kwargs
                        )
                        return result

                    async with async_session_maker() as session:
                        if auto_commit:
                            async with session.begin():
                                result = await func(
                                    cls, *args, session=session, **kwargs
                                )
                                return result
                        else:
                            result = await func(
                                cls, *args, session=session, **kwargs
                            )
                            return result
                except Exception as e:
                    logger.error(
                        e,
                        exc_info=True
                    )
                    DatabaseErrorHandler.handle_error(e, cls)

            return wrapper

        return decorator
