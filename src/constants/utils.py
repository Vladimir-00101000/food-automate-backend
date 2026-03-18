from enum import Enum
from typing import Any, Dict

from src.config import Config


def extract_enum_values(enum_class: Enum) -> Dict[str, Any]:
    return {item.name: item.value for item in enum_class}


def extract_constants() -> Dict[str, Any]:
    constants = {}
    for attr in dir(Config):
        if not attr.startswith("_") and attr not in ["__module__", "__doc__"]:
            value = getattr(Config, attr)
            if isinstance(value, type) and issubclass(value, Enum):
                constants[attr] = extract_enum_values(value)
            else:
                constants[attr] = value
    return constants
