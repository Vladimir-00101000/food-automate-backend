import os

import pytest

from fastapi.testclient import TestClient

from sqlalchemy import text

os.environ["ENV_FILE"] = "tests/.env"
from src.config import get_db_url
os.environ["DATABASE_URL"] = get_db_url()

from src.dao.database import async_session_maker, engine


@pytest.fixture(scope="function")
async def clean_db():
    async with async_session_maker() as session:
        result = await session.execute(text(
            """
            SELECT tablename FROM pg_tables 
            WHERE schemaname = current_schema()
            """
        ))
        tables = [row[0] for row in result]

        for table in tables:
            await session.execute(
                text(f'TRUNCATE TABLE "{table}" RESTART IDENTITY CASCADE'))

        await session.commit()


@pytest.fixture(scope="function")
async def admin(clean_db):
    from src.users.dao import UsersDAO
    from src.authorization import auth
    password = auth.get_password_hash("Aaa123!")
    data = {
        "fio": "admin",
        "email": "aaa@aaa.ru",
        "phone": "+71234567890",
        "password": password,
        "role": "admin"
    }
    admin = await UsersDAO.create(**data)
    yield admin


@pytest.fixture(scope='function')
def client(admin):
    from app import app
    client = TestClient(app)
    yield client


@pytest.fixture(scope='function')
def headers(client):
    auth_data = {
        "email": "aaa@aaa.ru",  # admin
        "password": "Aaa123!"
    }
    response = client.post('/api/auth/login', json=auth_data)
    token = response.json()['access_token']
    headers = {
        'Authorization': f'Bearer {token}'
    }
    yield headers
