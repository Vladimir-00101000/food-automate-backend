from io import BytesIO

import pandas as pd

from src.dao.schemas import PagePaginate


def create_excel_supplies(supplies: PagePaginate) -> BytesIO:
    supplies_data = []
    for supply in supplies.values:
        supply_dict = {
            "ID": str(supply.id),
            "Продукт": supply.product.name,
            "Цех": supply.workshop.name,
            "Количество": supply.count_stock,
            "Распределительный центр": supply.distribution
            if supply.distribution else ""
        }
        supplies_data.append(supply_dict)

    df = pd.DataFrame(supplies_data)
    output = BytesIO()
    with pd.ExcelWriter(output, engine='xlsxwriter') as writer:
        df.to_excel(writer, index=False, sheet_name="Запасы")

        worksheet = writer.sheets["Запасы"]

        # Настраиваем ширину столбцов и форматы
        for i, col in enumerate(df.columns):
            # Получаем максимальную длину строки в каждом столбце
            # (включая заголовок)
            col_values = df[col].astype(str)
            max_width = max(col_values.map(len).max(), len(col))
            # Устанавливаем ширину столбца
            worksheet.set_column(i, i, max_width + 2)

    output.seek(0)
    return output
