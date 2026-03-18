from io import BytesIO

import pandas as pd

from src.config import sectors


def excel_stats(
    data: list[dict],
    all_types: dict[str, list[str]],
    all_deviation_domains: list,
    inspections_sector: dict
) -> BytesIO:
    df = pd.DataFrame(data)

    if not df.empty:
        pivot = df.pivot_table(
            index="sector",
            columns=["domain", "type"],
            aggfunc="size",
            fill_value=0,
            sort=False
        )

        tuples = [
            (dom, tp)
            for dom in all_deviation_domains
            for tp in all_types.get(dom, [])
        ]
        column_index = pd.MultiIndex.from_tuples(
            tuples, names=["Область отклонения", "Тип"]
        )
        pivot = pivot.reindex(columns=column_index, fill_value=0)

        pivot.rename(
            columns={"deviation": "Отклонение", "remark": "Замечание"},
            level="Тип",
            inplace=True
        )

        try:
            sum_otkl = pivot.xs("Отклонение", level="Тип", axis=1).sum(axis=1)
        except KeyError:
            sum_otkl = pd.Series(0, index=pivot.index)
        try:
            sum_zam = pivot.xs("Замечание", level="Тип", axis=1).sum(axis=1)
        except KeyError:
            sum_zam = pd.Series(0, index=pivot.index)

        coeff_otkl = sum_otkl / pd.Series(inspections_sector)
        coeff_zam = sum_zam / pd.Series(inspections_sector)

        pivot[("Итого", "Коэф. откл.")] = coeff_otkl
        pivot[("Итого", "Коэф. зам.")] = coeff_zam
        pivot[("Итого", "Кол-во проверок")] = pd.Series(inspections_sector)

        pivot = pivot.sort_index(ascending=True)
        pivot.columns.set_names(["", ""], inplace=True)
    else:
        tuples = [
            (dom, tp)
            for dom in all_deviation_domains
            for tp in all_types.get(dom, [])
        ] + [
            ("Итого", "Коэф. откл."),
            ("Итого", "Коэф. зам."),
            ("Итого", "Кол-во проверок"),
        ]
        column_index = pd.MultiIndex.from_tuples(
            tuples, names=["Область отклонения", "Тип"]
        )
        pivot = pd.DataFrame(columns=column_index)

    sector_nums = pivot.index
    sector_names = pivot.index.map(sectors.get)
    pivot.index = pd.MultiIndex.from_arrays(
        [sector_nums, sector_names],
        names=["Сектор", "Название сектора"]
    )

    output = BytesIO()
    with pd.ExcelWriter(output, engine="xlsxwriter") as writer:
        pivot.to_excel(
            writer,
            sheet_name="Инспекционные проверки",
            startrow=1,
            startcol=0,
            index=True
        )

        workbook = writer.book
        worksheet = writer.sheets["Инспекционные проверки"]

        fmt_red = workbook.add_format({'bg_color': '#FFC7CE'})
        fmt_yellow = workbook.add_format({'bg_color': '#FFEB9C'})
        fmt_green = workbook.add_format({'bg_color': '#C6EFCE'})

        startrow = 1
        n_col_header = pivot.columns.nlevels + 1
        first_data_row = startrow + n_col_header
        last_data_row = first_data_row + len(pivot) - 1

        data_col_offset = pivot.index.nlevels

        idx_otkl = list(pivot.columns).index(("Итого", "Коэф. откл."))
        idx_zam = list(pivot.columns).index(("Итого", "Коэф. зам."))

        col_otkl = data_col_offset + idx_otkl
        col_zam = data_col_offset + idx_zam

        rules = [
            (fmt_red, '>', 10),
            (fmt_yellow, '>', 5),
            (fmt_green, '<=', 5),
        ]
        for fmt, crit, val in rules:
            worksheet.conditional_format(
                first_data_row, col_otkl, last_data_row, col_otkl,
                {'type': 'cell', 'criteria': crit, 'value': val, 'format': fmt}
            )
            worksheet.conditional_format(
                first_data_row, col_zam, last_data_row, col_zam,
                {'type': 'cell', 'criteria': crit, 'value': val, 'format': fmt}
            )
        num_cols = pivot.shape[1]
        index_levels = pivot.index.nlevels
        for i in range(num_cols):
            real_col = data_col_offset + i
            header_vals = f"{pivot.columns[i][0]} {pivot.columns[i][1]}"
            col_vals = pivot.iloc[:, i].astype(str).tolist()
            max_len = max(len(header_vals), *(len(v) for v in col_vals))
            worksheet.set_column(real_col, real_col, max_len + 2)

        for j in range(index_levels):
            idx_vals = [str(idx[j]) for idx in pivot.index]
            header_idx = pivot.index.names[j]
            max_len = max(len(str(header_idx)), *(len(v) for v in idx_vals))
            worksheet.set_column(j, j, max_len + 2)

    output.seek(0)
    return output
