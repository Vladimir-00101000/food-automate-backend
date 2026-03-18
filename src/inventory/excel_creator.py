from io import BytesIO

import pandas as pd

from src.dao.models import Inventory


def create_excel_inventories(
        inventories: list[dict],
        inventory: Inventory
) -> BytesIO:
    inventories_data = []
    for inv_history in inventories:
        inventory_dict = {
            "Наименование продукции": inv_history['product_name'],
            "Цех": inv_history['workshop_name'],
            "Количество": inv_history['count']
        }
        inventories_data.append(inventory_dict)

    df = pd.DataFrame(inventories_data)
    output = BytesIO()
    with pd.ExcelWriter(output, engine='xlsxwriter') as writer:
        df.to_excel(
            writer,
            index=False,
            sheet_name="История инвентаризации",
            startrow=2
        )

        workbook = writer.book
        worksheet = writer.sheets["История инвентаризации"]

        date_str = inventory.date.strftime('%d.%m.%Y')
        header_text = f"{date_str}  ОТЧЕТ ПО ИНВЕНТАРИЗАЦИИ"

        header_format = workbook.add_format({
            'bold': True,
            'font_size': 14,
            'align': 'left'
        })

        worksheet.write(0, 0, header_text, header_format)

        for i, col in enumerate(df.columns):
            # Получаем максимальную длину строки в каждом столбце
            # (включая заголовок)
            col_values = df[col].astype(str)
            max_width = max(col_values.map(len).max(), len(col))
            # Устанавливаем ширину столбца
            worksheet.set_column(i, i, max_width + 2)

    output.seek(0)
    return output
