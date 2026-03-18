from datetime import datetime
from io import BytesIO

from openpyxl import Workbook, load_workbook
from openpyxl.utils import get_column_letter

import pandas as pd

from src.dao.models import Plan


def build_excel_report(
        tasks_to_report: dict[
            str, float | list[dict[str, float | dict[str, int | str | None]]]],
        orders_to_report: dict[str, float | list[dict[str, float | str]]],
        plan_number: str
) -> BytesIO:
    output = BytesIO()
    with pd.ExcelWriter(output, engine='xlsxwriter') as writer:
        # Get workbook object
        workbook = writer.book

        # Define formats
        date_format = workbook.add_format(
            {'num_format': 'm/d/yyyy'})  # Changed to match desired format
        header_format = workbook.add_format(
            {'bold': True, 'bg_color': '#000000', 'font_color': '#FFFFFF'})
        table_format = workbook.add_format({'border': 1})

        # ---- First sheet: "Tasks" ----
        # Create simple header data
        tasks_header_data = [
            ["Дата", datetime.now()],
            ["Номер плана", plan_number]
        ]

        # Create DataFrame for header
        tasks_header_df = pd.DataFrame(tasks_header_data)
        tasks_header_df.to_excel(writer, sheet_name="Задачи", header=False,
                                 index=False)

        # Skip rows for spacing
        start_row = 4

        # Create column headers
        tasks_columns = [
            "Цех", "Количество задач", "Выполнено", "Задач в работе",
            "Процент выполнения", "Избыточный расход", "Плановый расход",
            "Фактический расход", "Кол-во непринятых партий",
            "Факт инвентаризации"
        ]
        tasks_data = []

        # Add task data rows
        for info in tasks_to_report['values']:
            if info['workshop'].name in [
                "Яйцебитня", "Цех хлебобулочных изделий"
            ]:
                continue

            tasks_data.append([
                info['workshop'].name,
                info['count_total'],
                info['count_finished'],
                info['count_work'],
                info['completion_percentage'] / 100,
                info['excess_expense'] / 100,
                info['planned_expense'] / 100,
                info['actual_expense'],
                info['rejected_batches'],
                info['negative_supplies']
            ])

        # Add totals row
        tasks_data.append([
            "Всего",
            sum(row[1] for row in tasks_data),
            sum(row[2] for row in tasks_data),
            sum(row[3] for row in tasks_data),
            round(sum(row[4] for row in tasks_data) / len(tasks_data), 2),
            round(sum(row[5] for row in tasks_data) / len(tasks_data), 2),
            round(sum(row[6] for row in tasks_data) / len(tasks_data), 2),
            round(sum(row[7] for row in tasks_data) / len(tasks_data), 2),
            sum(row[8] for row in tasks_data)
        ])

        # Create DataFrame for tasks
        tasks_df = pd.DataFrame(tasks_data, columns=tasks_columns)

        # Write task data to the worksheet
        tasks_df.to_excel(
            writer,
            sheet_name="Задачи",
            startrow=start_row,
            header=True,
            index=False
        )

        # Get the worksheet object
        tasks_worksheet = writer.sheets["Задачи"]

        # Format header cells
        tasks_worksheet.write_datetime(0, 1, datetime.now(), date_format)

        # Format the column headers
        for col_num, value in enumerate(tasks_columns):
            tasks_worksheet.write(start_row, col_num, value, header_format)

        # Format data cells
        for row_num, row_data in enumerate(tasks_data):
            worksheet_row = start_row + row_num + 1  # +1 for header row

            # Write workshop name (first column)
            tasks_worksheet.write(worksheet_row, 0, row_data[0], table_format)

            # Write task counts (second and third columns)
            tasks_worksheet.write(worksheet_row, 1, row_data[1], table_format)
            tasks_worksheet.write(worksheet_row, 2, row_data[2], table_format)

            # Write percentage (fourth column)
            tasks_worksheet.write(worksheet_row, 3, row_data[3])

        # Set column widths
        tasks_worksheet.set_column(0, 0, 25)  # Workshop name
        tasks_worksheet.set_column(1, 2, 15)  # Task counts
        tasks_worksheet.set_column(3, 3, 15)  # Percentage

        # ---- Second sheet: "Orders" ----
        # Create simple header data
        orders_header_data = [
            ["Дата", datetime.now()],
            ["Номер плана", plan_number]
        ]

        # Create DataFrame for header
        orders_header_df = pd.DataFrame(orders_header_data)
        orders_header_df.to_excel(writer, sheet_name="Заказы", header=False,
                                  index=False)

        # Skip rows for spacing
        start_row = 4

        # Create column headers
        orders_columns = [
            "Наименование", "Надо сделать", "Ожидается", "Сделано",
            "Плановая сумма, руб.", "Процент выполнения"]
        orders_data = []

        # Add order data rows
        for info in orders_to_report['rows']:

            orders_data.append([
                info['techcard_name'],
                info['count_total'],
                info['count_expected'],
                info['count_made'],
                info['price_total'],
                info['completion_percentage'] / 100
            ])

        # Add totals row
        orders_data.append([
            "Всего",
            orders_to_report['sum_count_total'],
            orders_to_report['sum_count_expected'],
            orders_to_report['sum_count_made'],
            orders_to_report['sum_price_total'],
            orders_to_report['sum_completion_percentage'] / 100
        ])

        # Create DataFrame for orders
        orders_df = pd.DataFrame(orders_data, columns=orders_columns)

        # Write order data to the worksheet
        orders_df.to_excel(
            writer,
            sheet_name="Заказы",
            startrow=start_row,
            header=True,
            index=False
        )

        # Get the worksheet object
        orders_worksheet = writer.sheets["Заказы"]

        # Format header cells
        orders_worksheet.write_datetime(0, 1, datetime.now(), date_format)

        # Format the column headers
        for col_num, value in enumerate(orders_columns):
            orders_worksheet.write(start_row, col_num, value, header_format)

        # Format data cells
        for row_num, row_data in enumerate(orders_data):
            worksheet_row = start_row + row_num + 1  # +1 for header row

            # Write product name (first column)
            orders_worksheet.write(worksheet_row, 0, row_data[0], table_format)

            # Write counts (second and third columns)
            orders_worksheet.write(worksheet_row, 1, row_data[1], table_format)
            orders_worksheet.write(worksheet_row, 2, row_data[2], table_format)

            # Write percentage (fourth column)
            orders_worksheet.write(worksheet_row, 3, row_data[3])

        # Set column widths
        orders_worksheet.set_column(0, 0, 25)  # Product name
        orders_worksheet.set_column(1, 2, 15)  # Counts
        orders_worksheet.set_column(3, 3, 15)  # Percentage

    output.seek(0)
    return output


def excel_plan_report(
        data: list[list],
        partition: bool,
        plans: list[Plan],
        workshop_partition: bool
) -> BytesIO:
    output = BytesIO()
    with pd.ExcelWriter(output, engine='openpyxl') as writer:
        columns = [
            "plan_id",
            "Цех",
            "Продукт",
            "Плановое количество",
            "Фактическое количество",
            "Цех назначения",
            "Мера"
        ]
        df_main = pd.DataFrame(data, columns=columns)

        # Словарь для хранения DataFrame по листам
        sheet_dfs: dict[str, pd.DataFrame] = {}

        df_stat = (
            df_main
            .drop(columns=["plan_id"])
            .groupby(
                ['Цех', 'Продукт', 'Цех назначения', 'Мера'],
                as_index=False
            )
            .agg({
                'Плановое количество': 'sum',
                'Фактическое количество': 'sum'
            })
            .sort_values(by=['Цех', 'Продукт'])
        )
        df_stat.to_excel(
            writer,
            sheet_name="Статистика расхода сырья",
            index=False
        )
        sheet_dfs["Статистика расхода сырья"] = df_stat

        if partition:
            plans.sort(key=lambda x: x.execution_date)
            for plan in plans:
                df_plan = (
                    df_main[df_main["plan_id"] == plan.id]
                    .drop(columns=["plan_id"])
                    .sort_values(by=['Цех', 'Продукт'])
                )
                if not df_plan.empty:
                    name = f"План {plan.code}"[:31]
                    df_plan.to_excel(writer, sheet_name=name, index=False)
                    sheet_dfs[name] = df_plan

        if workshop_partition:
            for dest in df_main["Цех назначения"].dropna().unique():
                df_wh = (
                    df_main[df_main["Цех назначения"] == dest]
                    .drop(columns=["plan_id"])
                    .sort_values(by=['Цех', 'Продукт'])
                )
                name = str(dest)[:31]
                df_wh.to_excel(writer, sheet_name=name, index=False)
                sheet_dfs[name] = df_wh

        for sheet_name, ws in writer.sheets.items():
            df = sheet_dfs.get(sheet_name)
            if df is None:
                continue
            num_cols = df.shape[1]
            for col_idx in range(1, num_cols + 1):
                col_letter = get_column_letter(col_idx)
                max_length = max(
                    len(str(cell.value)) if cell.value is not None else 0
                    for cell in ws[col_letter]
                )
                ws.column_dimensions[col_letter].width = max_length + 2

    output.seek(0)
    return output


def plans_workshops_report_excel(workshops_report: list) -> BytesIO:
    buf1 = BytesIO()
    with pd.ExcelWriter(buf1, engine='xlsxwriter') as writer:
        df = pd.DataFrame(workshops_report)[[
            'workshop_name',
            'tasks_percent',
            'tasks_total',
            'tasks_done',
            'product_units_percent',
            'product_units_planned',
            'product_units_done'
        ]].rename(columns={
            'workshop_name': 'Цех',
            'tasks_percent': 'Процент выполнения по задачам',
            'tasks_total': 'Всего задач',
            'tasks_done': 'Задач выполнено',
            'product_units_percent': 'Процент выполнения по единицам продукции', # noqa
            'product_units_planned': 'Запланировано ед. — Всего единиц продукции по плану', # noqa
            'product_units_done': 'Произведено ед. — единиц продукции по плану произведен' # noqa
        })
        df.to_excel(writer, sheet_name='Цеха. Статистика', index=False)
    buf1.seek(0)

    wb = load_workbook(buf1)
    for ws in wb.worksheets:
        header_lengths = {
            cell.value: len(str(cell.value)) for cell in ws[1]
            if cell.value is not None
        }
        content_max = {}
        for row in ws.iter_rows(min_row=2, max_row=ws.max_row):
            for cell in row:
                header = ws.cell(row=1, column=cell.column).value
                length = len(str(cell.value)) if cell.value is not None else 0
                content_max[header] = max(content_max.get(header, 0), length)
        for idx, cell in enumerate(ws[1], start=1):
            header = cell.value
            max_len = max(
                header_lengths.get(header, 0), content_max.get(header, 0)
            )
            width = int(max_len * 1.3) + 2
            col_letter = get_column_letter(idx)
            ws.column_dimensions[col_letter].width = width

    buf2 = BytesIO()
    wb.save(buf2)
    buf2.seek(0)
    return buf2


def plans_orders_report_excel(
        main_page: list,
        partition_page: list
) -> BytesIO:
    output = BytesIO()
    with pd.ExcelWriter(output, engine='xlsxwriter') as writer:
        body_items_mp = main_page[:-1]
        summary_mp = main_page[-1]
        summary_mp_df = pd.DataFrame([{
            'Всего наименований': len(body_items_mp),
            'Суммарно нужно сделать (шт)': summary_mp['sum_count_total'],
            'Суммарно сделано (шт)': summary_mp['sum_count_made'],
            'Суммарно осталось сделать (шт)': summary_mp['sum_count_expected'],
            'Суммарная плановая себестоимость (руб)': summary_mp['sum_price_total'], # noqa
            'Суммарный процент выполнения (%)': summary_mp['sum_completion_percentage'] # noqa
        }])
        body_mp_df = pd.DataFrame(body_items_mp).rename(columns={
            'plan_name': 'Название плана',
            'techcard_name': 'Наименование',
            'count_total': 'Нужно сделать',
            'count_made': 'Сделано',
            'count_expected': 'Осталось сделать',
            'price_total': 'Плановая себестоимость',
            'completion_percentage': 'Процент выполнения'
        })

        sheet_name = 'Заказы'
        summary_mp_df.to_excel(
            writer, sheet_name=sheet_name, index=False, startrow=0, startcol=1
        )
        body_mp_df.to_excel(
            writer, sheet_name=sheet_name, index=False, startrow=2, startcol=0
        )

        sheet = writer.sheets[sheet_name]

        for idx, col in enumerate(summary_mp_df.columns):
            max_length = max(
                summary_mp_df[col].astype(str).map(len).max(),
                len(col)
            ) + 2
            sheet.set_column(idx + 1, idx + 1, max_length)

        for idx, col in enumerate(body_mp_df.columns):
            max_length = max(
                body_mp_df[col].astype(str).map(len).max(),
                len(col)) + 2
            sheet.set_column(idx, idx, max_length)

        for plan in partition_page:
            name = plan["plan_name"]
            data = plan["data"]
            body = data["rows"]

            summary_pp_df = pd.DataFrame([{
                'Суммарно осталось сделать (шт)': data['sum_count_expected'],
                'Суммарно нужно сделать (шт)': data['sum_count_total'],
                'Суммарно сделано (шт)': data['sum_count_made'],
                'Суммарная плановая себестоимость (руб)': data['sum_price_total'], # noqa
                'Суммарный процент выполнения (%)': data['sum_completion_percentage'], # noqa
                'Всего наименований': len(body)
            }])
            body_pp_df = pd.DataFrame(body).rename(columns={
                'techcard_name': 'Наименование',
                'count_total': 'Нужно сделать',
                'count_made': 'Сделано',
                'count_expected': 'Осталось сделать',
                'price_total': 'Плановая себестоимость',
                'completion_percentage': 'Процент выполнения'
            })

            summary_pp_df.to_excel(
                writer, sheet_name=name, index=False, startrow=0, startcol=0
            )
            body_pp_df.to_excel(
                writer, sheet_name=name, index=False, startrow=2, startcol=0
            )

            sheet_pp = writer.sheets[name]

            for idx, col in enumerate(summary_pp_df.columns):
                max_length = max(
                    summary_pp_df[col].astype(str).map(len).max(),
                    len(col)
                ) + 2
                sheet_pp.set_column(idx, idx, max_length)

            for idx, col in enumerate(body_pp_df.columns):
                max_length = max(
                    body_pp_df[col].astype(str).map(len).max(),
                    len(col)
                ) + 2
                sheet_pp.set_column(idx, idx, max_length)

    output.seek(0)
    return output


def merge_excel_streams(
    buf_workshops: BytesIO,
    buf_orders: BytesIO,
    buf_dist: BytesIO
) -> BytesIO:

    wb_ws = load_workbook(filename=BytesIO(buf_workshops.getvalue()))
    wb_ord = load_workbook(filename=BytesIO(buf_orders.getvalue()))
    wb_dist = load_workbook(filename=BytesIO(buf_dist.getvalue()))

    combined = Workbook()
    combined.remove(combined.active)

    def _copy_sheets(from_wb: Workbook): # noqa
        for sheet in from_wb.worksheets:
            new = combined.create_sheet(title=sheet.title)
            for row in sheet.iter_rows():
                for cell in row:
                    new[cell.coordinate].value = cell.value
    _copy_sheets(wb_ws)
    _copy_sheets(wb_ord)
    _copy_sheets(wb_dist)

    out = BytesIO()
    combined.save(out)
    out.seek(0)
    return out
