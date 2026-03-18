import os
from datetime import datetime
from typing import Annotated

from sqlalchemy import func
from sqlalchemy.ext.asyncio import (
    AsyncAttrs, async_sessionmaker, create_async_engine
)
from sqlalchemy.orm import DeclarativeBase, declared_attr, mapped_column
from sqlalchemy.pool import NullPool

from src.config import get_db_url


DATABASE_URL = os.getenv("DATABASE_URL", get_db_url())
engine = create_async_engine(DATABASE_URL, poolclass=NullPool)
async_session_maker = async_sessionmaker(engine, expire_on_commit=False)

int_pk = Annotated[int, mapped_column(primary_key=True)]
created_at = Annotated[datetime, mapped_column(server_default=func.now())]
modified_at = Annotated[
    datetime, mapped_column(server_default=func.now(), onupdate=func.now())
]
str_null_true = Annotated[str, mapped_column(nullable=True)]


class Base(AsyncAttrs, DeclarativeBase):
    _tablename: str = None
    __abstract__ = True

    @declared_attr.directive
    def __tablename__(cls) -> str:
        """Имя таблицы в бд"""
        return f"{cls.__name__.lower()}s"
