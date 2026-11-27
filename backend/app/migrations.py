from sqlalchemy import Engine, inspect

from .database import Base

# 固定的增量字段定义，仅用于升级本项目旧版 SQLite。
ADDED_COLUMNS = {
    "tickets": {
        "resolution": "TEXT NOT NULL DEFAULT ''",
    },
    "knowledge_documents": {
        "version": "VARCHAR(50) NOT NULL DEFAULT '1.0'",
        "enabled": "BOOLEAN NOT NULL DEFAULT 1",
        "effective_from": "DATE",
    },
    "chat_turns": {
        "has_conflict": "BOOLEAN NOT NULL DEFAULT 0",
    },
}


def initialize_database(engine: Engine) -> None:
    with engine.begin() as connection:
        inspector = inspect(connection)
        tables = set(inspector.get_table_names())
        for table, definitions in ADDED_COLUMNS.items():
            if table not in tables:
                continue
            existing = {column["name"] for column in inspector.get_columns(table)}
            for name, definition in definitions.items():
                if name not in existing:
                    # 标识符和定义来自上方固定常量。
                    connection.exec_driver_sql(
                        f'ALTER TABLE "{table}" ADD COLUMN "{name}" {definition}'
                    )
        Base.metadata.create_all(connection)
