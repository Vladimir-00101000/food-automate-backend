import math


def round_up_2_decimals(number: float) -> float:
    """Округляет число вверх до 2 знаков после запятой

    Args:
        number (float): Входное число

    Returns:
        float: Округленное число
    """
    multiplied = number * 100
    ceiling = math.ceil(multiplied)
    result = ceiling / 100
    return result
