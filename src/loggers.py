import logging
import sys
import traceback
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from fastapi import Request

from src.config import endp_logging_info, get_logging_info

from starlette.middleware.base import BaseHTTPMiddleware


def init_request_logger(log_path: Path) -> logging.Logger:
    handler = logging.FileHandler(log_path, encoding="utf-8")
    handler.setLevel(logging.INFO)
    handler.setFormatter(logging.Formatter("%(message)s"))

    logger = logging.getLogger("request_logger")
    if not any(
        isinstance(h, logging.FileHandler) and
        h.baseFilename == handler.baseFilename
        for h in logger.handlers
    ):
        logger.addHandler(handler)
    logger.setLevel(logging.INFO)
    return logger


def init_error_logger(error_log_path: Path) -> logging.Logger:
    handler = logging.FileHandler(error_log_path, encoding="utf-8")
    handler.setLevel(logging.ERROR)
    handler.setFormatter(logging.Formatter(
        "%(asctime)s %(levelname)s %(message)s")
    )

    logger = logging.getLogger("error_logger")
    if not any(
        isinstance(h, logging.FileHandler) and
        h.baseFilename == handler.baseFilename
        for h in logger.handlers
    ):
        logger.addHandler(handler)
    logger.setLevel(logging.ERROR)
    return logger


class RequestLoggingMiddleware(BaseHTTPMiddleware):
    def __init__( # noqa
        self, # noqa
        app, # noqa
        request_logger: logging.Logger = None, # noqa
        error_logger: logging.Logger = None # noqa
    ): # noqa
        super().__init__(app)
        self.request_logger = (request_logger or
                               logging.getLogger("request_logger"))
        self.error_logger = error_logger or logging.getLogger("error_logger")
        self.tz = ZoneInfo("Europe/Moscow")

    async def dispatch(self, request: Request, call_next): # noqa
        start_time = datetime.now(self.tz)

        body_bytes = await request.body()
        body = (
            body_bytes
            .decode("utf-8", errors="replace")
            .replace("\n", "\\n")
        )

        method = request.method
        url = str(request.url)

        try:
            response = await call_next(request)

        except Exception as e:
            tb_str = traceback.format_exc()

            user_obj = getattr(request.state, "user", None)
            user_identifier = (
                getattr(user_obj, "role", repr(user_obj))
                if user_obj else
                "anonymous"
            )

            time_received = start_time.isoformat()

            error_log_line = (
                f"ERROR,"
                f"{method},"
                f"{url},"
                f"{time_received},"
                f"{body},"
                f"{user_identifier},"
                f"{repr(e)}\n"
                f"{tb_str}"
            )
            self.error_logger.error(error_log_line)
            raise

        status_code = response.status_code
        time_received = start_time.isoformat()

        user_obj = getattr(request.state, "user", None)
        user_identifier = (
            getattr(user_obj, "role", repr(user_obj))
            if user_obj else
            "anonymous"
        )

        log_line = (
            f"{method},"
            f"{url},"
            f"{status_code},"
            f"{time_received},"
            f"{body},"
            f"{user_identifier}"
        )
        self.request_logger.info(log_line)

        return response


def setup_loggers(): # noqa
    endp_logging_filename_path = endp_logging_info()
    requests_log_path = Path(endp_logging_filename_path)
    request_logger = init_request_logger(requests_log_path)

    logging_filename, logging_file = get_logging_info()
    if logging_file:
        error_path = Path(logging_filename)
        error_path.parent.mkdir(parents=True, exist_ok=True)
        error_logger = init_error_logger(error_path)
    else:
        error_logger = logging.getLogger("error_logger")
        handler = logging.StreamHandler(sys.stdout)
        handler.setLevel(logging.ERROR)

        if not any(
            isinstance(h, logging.StreamHandler) and h.stream is sys.stdout
            for h in error_logger.handlers
        ):
            error_logger.addHandler(handler)

        error_logger.setLevel(logging.ERROR)

    return request_logger, error_logger
