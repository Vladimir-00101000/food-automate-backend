from src.users.dao import UsersDAO


async def test_auth(client):
    data = {
        "email": "aaa@aaa.ru"
    }
    response_api = client.post("api/auth/code/send", json=data)
    assert response_api.status_code == 200, f'Запрос не прошел\n{response_api.text}'
    assert response_api.json()['message'] == 'Код отправлен на почту.', 'Некорректное тело ответа'

    # test_login
    data = {
        "email": "aaa@aaa.ru",
        "password": "Aaa123!"
    }
    response = client.post('/api/auth/login', json=data)
    assert response.status_code == 200, f'Запрос не прошел\n{response.text}'
    assert response.json()['access_token'] is not None
    assert isinstance(response.json()['access_token'], str)

    # test_code_check
    response_db = (await UsersDAO.paginate(email='aaa@aaa.ru')).values[0]
    assert response_db is not None, 'Пользователя не существует'
    assert response_db.auth_info is not None, 'Не был запрошен код для сброса пароля'
    data = {
        "email": "aaa@aaa.ru",
        "code": response_db.auth_info
    }
    response_api = client.post("api/auth/code/check", json=data)
    assert response_api.status_code == 200, f'Запрос не прошел\n{response_api.text}'
    assert response_api.json()['message'] == 'Код подтвержден.', 'Некорректное тело ответа'
    new_response_db = (await UsersDAO.paginate(email='aaa@aaa.ru')).values[0]
    assert new_response_db.auth_info == 1, 'Код не прошел проверку и не был удален из БД'

    #test_password_reset
    response_db = (await UsersDAO.paginate(email='aaa@aaa.ru')).values[0]
    data = {
        "email": "aaa@aaa.ru",
        "password": "Aaa123!"
    }
    response_api = client.post("api/auth/password/reset", json=data)
    assert response_api.status_code == 200, f'Запрос не прошел\n{response_api.text}'
    new_response_db = (await UsersDAO.paginate(email='aaa@aaa.ru')).values[0]
    assert response_api.json()['message'] == 'Пароль изменен.', 'Некорректное тело ответа'
    assert response_db.password != new_response_db.password, 'Пароль не поменялся'
