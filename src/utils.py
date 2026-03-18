import os
import shutil
import smtplib
import uuid
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from math import ceil
from typing import Any, Dict, List

from fastapi import HTTPException, UploadFile, status

import pandas as pd

from src.config import settings
from src.techcards.dao import TechcardDAO


def send_email(to: str, subject: str, message: str) -> None:
    try:
        msg = MIMEMultipart()
        msg["From"] = settings.EMAIL_SENDER
        msg["To"] = to
        msg["Subject"] = subject
        msg.attach(MIMEText(message, "plain"))

        with smtplib.SMTP(settings.SMTP_SERVER, settings.SMTP_PORT) as server:
            server.starttls()
            server.login(settings.EMAIL_SENDER, settings.EMAIL_PASSWORD)
            server.sendmail(settings.EMAIL_SENDER, to, msg.as_string())
    except Exception:
        return


def upload_file(file: UploadFile) -> str:
    """Upload and save a techcard file to a temporary location.

    Args:
        file (UploadFile): FastAPI UploadFile object containing the techcard
            file to be uploaded. Expected to be an Excel or CSV file.

    Returns:
        str: Path to the saved temporary file, including the generated unique
        filename.
    """
    try:
        unique_filename = str(uuid.uuid4()) + "_" + file.filename
        file_path = os.path.join('.', unique_filename)

        with open(file_path, "wb") as buffer:
            shutil.copyfileobj(file.file, buffer)
    except Exception:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail='Ошибка при загрузке файла'
        )
    return file_path


def round_up_three_characters(number: float) -> float:
    return ceil(number * 1000) / 1000


async def update_techcards_from_excel(file_path: str) -> None:
    """Массовое обновление поля additional_count для техкарт из excel.

    Использование одного запроса к БД для массового обновления данных на основе
    информации, полученной из Excel-файла.
    """
    # Читаем файл Excel
    df = pd.read_excel(file_path)

    # Предполагаем, что в файле есть колонки для названия техкарты и
    # дополнительного количества
    name_column = df.columns[1]  # Первая колонка - название техкарты
    count_column = df.columns[2]  # Вторая колонка - дополнительное количество

    print(f"Обрабатываем файл. Колонки: {name_column}, {count_column}")

    # Получаем все техкарты из базы данных
    all_techcards = await TechcardDAO.paginate()
    techcards = {tc.name: tc for tc in all_techcards.values}

    # Формируем список словарей для массового обновления
    updates: List[Dict[str, Any]] = []
    not_found = []

    # Проходим по строкам файла и собираем данные для обновления
    for _, row in df.iterrows():
        techcard_name = row[name_column]
        additional_count = row[count_column]

        # Проверяем, что значения не пустые
        if pd.notna(techcard_name) and pd.notna(additional_count):
            techcard = techcards.get(techcard_name)

            if techcard:
                # Добавляем данные для обновления
                updates.append({
                    'id': techcard.id,
                    'additional_count': int(additional_count)
                })
            else:
                not_found.append(techcard_name)

    # Если есть данные для обновления, выполняем массовое обновление
    if updates:
        await TechcardDAO.update_many(values_list=updates)
        print(f"Обновлено {len(updates)} техкарт одним запросом")

    # Выводим информацию о ненайденных техкартах
    if not_found:
        print(f"Не найдено {len(not_found)} техкарт:")
        for name in not_found[:10]:  # Выводим только первые 10, если их много
            print(f"  - {name}")
        if len(not_found) > 10:
            print(f"  ... и еще {len(not_found) - 10}")

    print(
        f"Обновление завершено: {len(updates)} техкарт обновлено, "
        f"{len(not_found)} не найдено")


async def main() -> None:
    """Основная функция для запуска скрипта"""
    file_path = "Таблица брокераж.xlsx"
    print(f"Начинаем обновление техкарт из файла: {file_path}")
    await update_techcards_from_excel(file_path)
