import logging
from logging.handlers import RotatingFileHandler
from pathlib import Path


LOG_PATH = Path('./logs/coda_to_outline.log')


def configure_logger(logger_name: str) -> logging.Logger:
    """Configure a consistent console + rotating-file logger and return it."""
    logger = logging.getLogger(logger_name)
    if logger.handlers:
        return logger

    LOG_PATH.parent.mkdir(parents=True, exist_ok=True)

    formatter = logging.Formatter('%(asctime)s - %(name)s - %(levelname)s - %(message)s')

    stream_handler = logging.StreamHandler()
    stream_handler.setFormatter(formatter)
    logger.addHandler(stream_handler)

    file_handler = RotatingFileHandler(LOG_PATH, maxBytes=2 * 1024 * 1024, backupCount=5)
    file_handler.setFormatter(formatter)
    logger.addHandler(file_handler)

    logger.setLevel(logging.INFO)
    return logger
