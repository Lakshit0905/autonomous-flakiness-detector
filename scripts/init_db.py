"""Create database tables. Usage: python -m scripts.init_db"""
from __future__ import annotations

from app.db import init_db
from app.logging_config import configure_logging, get_logger


def main() -> None:
    configure_logging()
    init_db()
    get_logger(__name__).info("Database initialised")


if __name__ == "__main__":
    main()
