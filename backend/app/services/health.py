import logging

from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

logger = logging.getLogger("uvicorn.error")


def is_database_available(db: Session) -> bool:
    """Виконує найпростіший запит, щоб переконатися, що база відповідає."""
    try:
        db.execute(text("SELECT 1"))
        return True
    except SQLAlchemyError as error:
        # подробиці пишемо в термінал сервера, а не віддаємо клієнту
        logger.error("Немає з'єднання з базою даних: %s", error)
        return False
