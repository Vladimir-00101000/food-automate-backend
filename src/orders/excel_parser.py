import re
from datetime import datetime
from math import isnan
from typing import Any, Dict, List

from fastapi import HTTPException, status

import pandas as pd

from src.config import Config as cfg
from src.orders.utils import get_date_from_file


class BaseParser:

    def parse_init(
            self, file_path: str, starting_numbering_position: int
    ) -> List:
        df = pd.read_excel(file_path, header=None)
        data = df.values.tolist()
        data = [[None if pd.isna(x) else x for x in row] for row in data]
        data = [{'line_number': i, 'values': line}
                for i, line in enumerate(data, starting_numbering_position)]
        return data

    def check_value(self, value: Any, field_name: str) -> dict:
        result = {'value': None, 'error': False, 'message': None}

        if value is None:
            result['error'] = True
            result['message'] = f'Не заполнено поле {field_name}'
        else:
            result['value'] = value

        return result

    def check_measure(self, value: Any) -> dict:
        result = self.check_value(value, 'единица измерения')
        if value is not None and value not in ['шт', 'кг', 'л']:
            result['error'] = True
            result['message'] = 'Неправильная единица измерения'
        return result

    def check_count(self, value: Any) -> dict:
        result = self.check_value(value, 'количество товара')
        if value is not None and not isinstance(value, (int, float)):
            result['error'] = True
            result['message'] = 'Неправильное количество товара'
        return result


class VkusVillParser(BaseParser):
    starting_numbering_position = 1

    def parse(self, file_path: str) -> List[Dict]:
        data = super().parse_init(file_path, self.starting_numbering_position)

        distribution_center = None
        result = []
        for line in data:
            values = line['values']
            if values[0] is None:
                continue
            if isinstance(values[0], str) and 'вешки' in values[0].lower():
                distribution_center = cfg.DistributionCenters.VKUSVILL.value[0]
            if distribution_center == cfg.DistributionCenters.VKUSVILL.value[
                0] and isinstance(
                values[0], str
            ) and 'транзитный' in values[0].lower():
                distribution_center = cfg.DistributionCenters.VKUSVILL.value[3]
            if isinstance(
                    values[0], str) and 'домодедово' in values[0].lower():
                distribution_center = cfg.DistributionCenters.VKUSVILL.value[1]
            if isinstance(values[0], str) and 'ворота' in values[0].lower():
                distribution_center = cfg.DistributionCenters.VKUSVILL.value[4]
            if distribution_center == cfg.DistributionCenters.VKUSVILL.value[
                1] and isinstance(
                values[0], str
            ) and 'транзитный' in values[0].lower():
                distribution_center = cfg.DistributionCenters.VKUSVILL.value[4]
            if isinstance(
                    values[0], str) and 'санкт-петербург' in values[0].lower():
                distribution_center = cfg.DistributionCenters.VKUSVILL.value[2]
            if (isinstance(values[0], str) and 'общий заказ товара' in
                    values[0].lower()):
                created_date = get_date_from_file(values[0].split()[-1])
                result.append(
                    {'created_date': created_date, 'orders_info': []})
            if isinstance(values[0], str) and 'на склад' in values[0].lower():
                shipment_date = get_date_from_file(values[1])
                result[-1]['orders_info'].append(
                    {'shipment_date': shipment_date, 'orders': []}
                )
            if isinstance(values[0], str) and 'на дату' in values[0].lower():
                shipment_date = get_date_from_file(values[1])
                result[-1]['orders_info'].append(
                    {'shipment_date': shipment_date, 'orders': []}
                )
            if not (isinstance(values[0], (int, float)) and not isinstance(
                    values[0], bool) and not isnan(values[0])) and not (
                isinstance(values[0], str) and values[0].isdigit()
            ):
                continue

            if len(values) < 5:
                order = {
                    "name": {'value': None, 'error': True,
                             'message': 'Неправильное количество столбцов'},
                    "count": {'value': None, 'error': True,
                              'message': 'Неправильное количество столбцов'},
                    "measure": {'value': None, 'error': True,
                                'message': 'Неправильное количество столбцов'},
                    "excel_line": line['line_number']
                }
            else:
                order = {
                    "name": self.check_value(
                        values[1].split('(ИДЕОЛОГИЯ ЕДЫ ООО)'
                                        )[0].strip() if isinstance(
                            values[1], str
                        ) else None, 'наименования'),
                    "count": self.check_count(values[4]),
                    "measure": self.check_measure(values[3]),
                    "excel_line": line['line_number'],
                    "distribution_center": distribution_center
                }
            if not result[-1]['orders_info']:
                continue
            result[-1]['orders_info'][-1]['orders'].append(order)
        return result


class PerekrestokParser(BaseParser):
    starting_numbering_position = 1

    def parse(self, file_path: str, distribution_center: str) -> List[Dict]:
        data = super().parse_init(file_path, self.starting_numbering_position)

        if len(data) < 18:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail='Неправильный формат Excel файла\n'
                       'Количество строк в Excel файле меньше 18'
            )

        values = data[0]['values']
        dates = re.findall(r'\d{2}\.\d{2}\.\d{2}', values[0])
        created_date = datetime.strptime(dates[0], '%d.%m.%y')
        values = data[3]['values']
        shipment_date = datetime.strptime(values[3], '%d.%m.%Y %H:%M')
        result = [{
            'created_date': created_date,
            'orders_info': [
                {
                    'shipment_date': shipment_date,
                    'orders': []
                }
            ]
        }]
        for line in data[18:-1]:
            values = line['values']
            if len(values) < 8:
                order = {
                    "name": {'value': None, 'error': True,
                             'message': 'Неправильное количество столбцов'},
                    "count": {'value': None, 'error': True,
                              'message': 'Неправильное количество столбцов'},
                    "measure": {'value': None, 'error': True,
                                'message': 'Неправильное количество столбцов'},
                    "excel_line": line['line_number']
                }
            else:
                order = {
                    "name": self.check_value(
                        values[2].strip() if isinstance(
                            values[2], str
                        ) else None, 'наименования'),
                    "count": self.check_count(values[6]),
                    "measure": self.check_measure(values[7]),
                    "excel_line": line['line_number'],
                    "distribution_center": distribution_center
                }
            result[0]['orders_info'][0]['orders'].append(order)
        return result


class SamokatParser(BaseParser):
    starting_numbering_position = 1

    def parse(self, file_path: str, distribution_center: str) -> List[Dict]:
        data = super().parse_init(file_path, self.starting_numbering_position)

        if len(data) < 3:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail='Неправильный формат Excel файла\n'
                       'Количество строк в Excel файле меньше 3'
            )

        values = data[0]['values']
        dates = re.findall(r'\d{2}\.\d{2}\.\d{2}', values[0])
        created_date = datetime.strptime(dates[0], '%d.%m.%y')
        shipment_date = datetime.strptime(dates[1], '%d.%m.%y')
        result = [{
            'created_date': created_date,
            'orders_info': [
                {
                    'shipment_date': shipment_date,
                    'orders': []
                }
            ]
        }]
        for line in data[3:]:
            values = line['values']
            if len(values) < 11:
                order = {
                    "name": {'value': None, 'error': True,
                             'message': 'Неправильное количество столбцов'},
                    "count": {'value': None, 'error': True,
                              'message': 'Неправильное количество столбцов'},
                    "measure": {'value': None, 'error': True,
                                'message': 'Неправильное количество столбцов'},
                    "excel_line": line['line_number']
                }
            else:
                order = {
                    "name": self.check_value(
                        values[0].strip() if isinstance(
                            values[0], str
                        ) else None, 'наименования'),
                    "count": self.check_count(values[10]),
                    "measure": {'value': 'шт', 'error': False,
                                'message': None},
                    "excel_line": line['line_number'],
                    "distribution_center": distribution_center
                }
            result[0]['orders_info'][0]['orders'].append(order)
        return result


def get_info_from_file(
        file_path: str,
        parser_id: str,
        distribution_center: str
) -> list:
    parsers = {
        'vkusvill': VkusVillParser(),
        'perekrestok': PerekrestokParser(),
        'samokat': SamokatParser()
    }
    parser = parsers.get(parser_id)
    if not parser:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail='Недопустимый идентификатор заказчика'
        )
    if parser_id != 'vkusvill':
        return parser.parse(file_path, distribution_center)
    return parser.parse(file_path)
