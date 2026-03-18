from io import BytesIO
from typing import Any

from openpyxl import load_workbook

import pandas as pd

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Table, TableStyle

from src.config import measure_map


def build_techcard_excel(data: dict = None) -> BytesIO:
    """
    Создает Excel файл по техкарте.

    Args:
        data: список словарей с данными продуктов

    Returns:
        BytesIO: объект с Excel-файлом
    """
    output = BytesIO()

    with pd.ExcelWriter(output, engine='xlsxwriter') as writer:
        workbook = writer.book
        worksheet = workbook.add_worksheet('Калькуляция')

        # Определяем форматы
        header_format = workbook.add_format({
            'bold': True,
            'border': 1,
            'align': 'center',
            'valign': 'vcenter',
            'text_wrap': True
        })

        number_format = workbook.add_format({
            'bold': True,
            'border': 1,
            'align': 'center',
            'valign': 'vcenter'
        })

        cell_format = workbook.add_format({
            'border': 1,
            'valign': 'vcenter'
        })

        center_format = workbook.add_format({
            'border': 1,
            'align': 'center',
            'valign': 'vcenter'
        })

        # Устанавливаем ширину столбцов
        worksheet.set_column('A:A', 8)  # № п/п
        worksheet.set_column('B:B', 30)  # наименование
        worksheet.set_column('C:C', 12)  # код
        worksheet.set_column('D:D', 15)  # цех приготовления
        worksheet.set_column('E:E', 10)  # Норма, кг
        worksheet.set_column('F:F', 10)  # Ед. изм.
        worksheet.set_column('G:G', 10)  # Цена
        worksheet.set_column('H:H', 10)  # Сумма

        # Объединяем ячейки и добавляем заголовки
        worksheet.merge_range(
            'A1:D1',
            'Порядковый номер калькуляции, даты утверждения',
            header_format
        )
        worksheet.merge_range('E1:E3', 'Норма, кг', header_format)
        worksheet.merge_range('F1:F3', 'Ед. изм.', header_format)
        worksheet.merge_range('G1:G3', 'Цена, руб. коп.', header_format)
        worksheet.merge_range('H1:H3', 'Сумма, руб. коп.', header_format)

        worksheet.merge_range('A2:A3', '№ п/п', header_format)
        worksheet.merge_range('B2:D2', 'Продукты', header_format)

        worksheet.write('B3', 'наименование', header_format)
        worksheet.write('C3', 'код', header_format)
        worksheet.write('D3', 'цех приготовления', header_format)

        # Добавляем числовую нумерацию
        worksheet.write('A4', 1, number_format)
        worksheet.write('B4', 2, number_format)
        worksheet.write('C4', 3, number_format)
        worksheet.write('D4', 4, number_format)
        worksheet.write('E4', 5, number_format)
        worksheet.write('F4', 6, number_format)
        worksheet.write('G4', 7, number_format)
        worksheet.write('H4', 8, number_format)

        # Заполняем данными, если они есть
        if data:
            fill_worksheet_with_data(
                worksheet,
                data,
                cell_format,
                center_format
            )

    output.seek(0)
    return output


def xlsx_to_pdf(xlsx_bytes: bytes) -> BytesIO:
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    from src.config import get_path_pdf_techcard
    try:
        pdfmetrics.getFont('DejaVuSans')
    except KeyError:
        path = get_path_pdf_techcard()
        pdfmetrics.registerFont(TTFont(
            'DejaVuSans',
            f'{path}/DejaVuSans.ttf'
        ))
        pdfmetrics.registerFont(TTFont(
            'DejaVuSans-Bold',
            f'{path}/DejaVuSans-Bold.ttf'
        ))

    wb = load_workbook(filename=BytesIO(xlsx_bytes), data_only=True)
    ws = wb.active

    raw = []
    for row in ws.iter_rows(values_only=True):
        raw.append([cell if cell is not None else "" for cell in row])
    merges = list(ws.merged_cells.ranges)

    out = BytesIO()
    page_size = landscape(A4)
    margin = 10 * mm
    doc = SimpleDocTemplate(
        out,
        pagesize=page_size,
        leftMargin=margin,
        rightMargin=margin,
        topMargin=margin,
        bottomMargin=margin,
    )

    elements = []
    styles = getSampleStyleSheet()
    styles['Normal'].fontName = 'DejaVuSans'
    styles['Heading1'].fontName = 'DejaVuSans-Bold'

    # ParagraphStyle для заголовков и ячеек
    hdr_style = ParagraphStyle(
        'hdr', parent=styles['Heading1'],
        fontName='DejaVuSans-Bold', fontSize=10, leading=12, alignment=1
    )
    cell_style = ParagraphStyle(
        'cell', parent=styles['Normal'],
        fontName='DejaVuSans', fontSize=9, leading=11, wordWrap='LTR'
    )

    wrapped = []
    for i, row in enumerate(raw):
        new = []
        for v in row:
            txt = str(v)
            style = hdr_style if i < 2 else cell_style
            new.append(Paragraph(txt, style))
        wrapped.append(new)

    cols = len(wrapped[0]) if wrapped else 1
    total_width = page_size[0] - 2 * margin
    weights = [1] * cols
    if cols > 1:
        weights[1] = 3
    s = sum(weights)
    col_widths = [(w / s) * total_width for w in weights]

    tbl = Table(wrapped, repeatRows=2, colWidths=col_widths)
    style_cmds = [
        ('GRID', (0, 0), (-1, -1), 0.5, colors.black),
        ('BACKGROUND', (0, 0), (-1, 1), colors.lightgrey),
        ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
        ('ALIGN', (0, 0), (-1, 1), 'CENTER'),
    ]
    for m in merges:
        r0, c0, r1, c1 = m.min_row - 1, m.min_col - 1, m.max_row - 1, m.max_col - 1 # noqa
        style_cmds.insert(0, ('SPAN', (c0, r0), (c1, r1)))

    tbl.setStyle(TableStyle(style_cmds))

    elements.append(tbl)
    doc.build(elements)

    out.seek(0)
    return out


def fill_worksheet_with_data(
        worksheet: Any,
        data: Any,
        cell_format: Any,
        center_format: Any,
        row: int = 4
) -> Any:
    for item in data:
        row += 1

        # Записываем данные в строку
        worksheet.write(row, 0, item["number"], center_format)
        worksheet.write(row, 1, item["name"], cell_format)
        worksheet.write(row, 2, item["code"], center_format)
        worksheet.write(row, 3, item.get("workshop", ""), cell_format)
        worksheet.write(row, 4, item["norm"], center_format)
        worksheet.write(row, 5, measure_map.get(item["unit"]), center_format)

        # Цена и сумма могут быть None
        if item.get("price") is not None:
            worksheet.write(row, 6, item["price"], center_format)  # Цена
        else:
            worksheet.write(row, 6, "", center_format)

        if item.get("sum") is not None:
            worksheet.write(row, 7, item["sum"], center_format)  # Сумма
        else:
            worksheet.write(row, 7, "", center_format)

        # Если у продукта есть подпродукты, рекурсивно заполняем их
        if "children" in item and item["children"]:
            row = fill_worksheet_with_data(
                worksheet,
                item["children"],
                cell_format,
                center_format,
                row
            )

    return row
