from datetime import datetime
from io import BytesIO

import pandas as pd

from src.dao.schemas import PagePaginate


def create_excel_tasks(tasks: PagePaginate) -> BytesIO:
    tasks_data = []
    for task in tasks.values:
        task.preparing_response()
        task_dict = {
            "ID": str(task.id),
            "Продукт": task.product.name if task.product else "",
            "Цех назначения": task.workshop_recipient.name
            if task.workshop_recipient else "",
            "План": task.plan_id if task.plan_id is not None else "",
            "Всего": task.count_total,
            "Отправлено": task.count_shipped,
            "Принято": task.count_accepted,
            "В работе": task.count_work,
            "Статус": task.status,
            "Распределительный центр": task.distribution
            if task.distribution is not None else "",
            "Дата отгрузки": datetime.strftime(
                task.shipment_date, "%d.%m.%Y %H:%M")
            if task.shipment_date is not None else "",
            "Цех приготовления": task.workshop_cooking_id
        }
        tasks_data.append(task_dict)

    df = pd.DataFrame(tasks_data)
    output = BytesIO()
    with pd.ExcelWriter(output, engine='xlsxwriter') as writer:
        df.to_excel(writer, index=False, sheet_name="Задачи")

        # Получаем объекты workbook и worksheet
        workbook = writer.book
        worksheet = writer.sheets["Задачи"]

        # Определяем форматы
        date_format = workbook.add_format({'num_format': 'dd.mm.yyyy'})
        number_format = workbook.add_format({'num_format': '#,##0.00'})

        # Настраиваем ширину столбцов и форматы
        for i, col in enumerate(df.columns):
            # Получаем максимальную длину строки в каждом столбце
            # (включая заголовок)
            col_values = df[col].astype(str)
            max_width = max(col_values.map(len).max(), len(col))
            # Устанавливаем ширину столбца
            worksheet.set_column(i, i, max_width + 2)

            # Применяем специальные форматы
            if col == "Дата отгрузки":
                worksheet.set_column(i, i, max_width + 2, date_format)
            elif col in ["Всего", "Отправлено", "Принято", "В работе"]:
                worksheet.set_column(i, i, max_width + 2, number_format)

    output.seek(0)
    return output
