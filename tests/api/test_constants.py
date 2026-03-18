from src.config import Config as cfg
from src.constants.dao import ConstantDAO
from src.constants.schemas import ConstantRequest
from src.constants.utils import extract_constants
from tests.utils import AuthDataFactory, UserDataFactory, WorkshopDataFactory


async def test_get_constants(client, headers):
    api_response = client.get("/api/constants", headers=headers)
    assert api_response.status_code == 200, f'Запрос не прошел\n{api_response.text}'
    func_response = extract_constants()
    assert api_response.json()['constants'] == func_response

