from pathlib import Path

from sqlalchemy import event, inspect, text
from sqlalchemy.engine import Engine, make_url
from sqlmodel import SQLModel, create_engine


def create_database_engine(database_url: str) -> Engine:
    url = make_url(database_url)
    connect_args = {"check_same_thread": False} if url.get_backend_name() == "sqlite" else {}

    if url.get_backend_name() == "sqlite" and url.database not in (None, "", ":memory:"):
        database_path = Path(url.database)
        if not database_path.is_absolute():
            database_path = Path.cwd() / database_path
        database_path.parent.mkdir(parents=True, exist_ok=True)

    engine = create_engine(database_url, connect_args=connect_args)
    if url.get_backend_name() == "sqlite":
        def enable_foreign_keys(connection, _record) -> None:
            cursor = connection.cursor()
            cursor.execute("PRAGMA foreign_keys=ON")
            cursor.close()

        event.listen(engine, "connect", enable_foreign_keys)
    return engine


def initialize_database(engine: Engine) -> None:
    if engine.dialect.name == "sqlite" and inspect(engine).has_table("sourcingevent"):
        existing_columns = {
            column["name"] for column in inspect(engine).get_columns("sourcingevent")
        }
        migrations = {
            "seed_key": "VARCHAR(100)",
            "objective": "VARCHAR(2000) NOT NULL DEFAULT ''",
            "category": "VARCHAR(100) NOT NULL DEFAULT 'corrugated_packaging'",
            "base_currency": "VARCHAR(3) NOT NULL DEFAULT 'INR'",
            "delivery_location": "VARCHAR(300) NOT NULL DEFAULT ''",
            "delivery_date": "DATE",
            "response_deadline": "DATETIME",
            "commercial_basis": "VARCHAR(100) NOT NULL DEFAULT 'pre_tax_material_cost'",
            "historical_annual_spend": "NUMERIC(20, 2)",
            "historical_spend_period": "VARCHAR(16)",
            "updated_at": "DATETIME",
        }
        with engine.begin() as connection:
            for name, definition in migrations.items():
                if name not in existing_columns:
                    connection.execute(
                        text(f'ALTER TABLE sourcingevent ADD COLUMN "{name}" {definition}')
                    )
            connection.execute(
                text("UPDATE sourcingevent SET updated_at = created_at WHERE updated_at IS NULL")
            )
        if inspect(engine).has_table("rfx_version"):
            version_columns = {
                column["name"] for column in inspect(engine).get_columns("rfx_version")
            }
            if "field_provenance_json" not in version_columns:
                with engine.begin() as connection:
                    connection.execute(
                        text(
                            "ALTER TABLE rfx_version ADD COLUMN "
                            "field_provenance_json VARCHAR(20000) NOT NULL DEFAULT '{}'"
                        )
                    )
    if engine.dialect.name == "sqlite" and inspect(engine).has_table("rfx_line"):
        quantity_column = next(
            column
            for column in inspect(engine).get_columns("rfx_line")
            if column["name"] == "requested_quantity"
        )
        if not quantity_column["nullable"]:
            raw_connection = engine.raw_connection()
            connection = raw_connection.driver_connection
            try:
                cursor = connection.cursor()
                cursor.execute("PRAGMA foreign_keys=OFF")
                cursor.execute("PRAGMA legacy_alter_table=ON")
                cursor.execute("BEGIN")
                cursor.execute(
                    "CREATE TABLE rfx_line_new ("
                    "id CHAR(32) NOT NULL PRIMARY KEY, "
                    "version_id CHAR(32) NOT NULL, "
                    "line_code VARCHAR(32) NOT NULL, "
                    "description VARCHAR(500) NOT NULL, "
                    "specifications_json VARCHAR(5000) NOT NULL, "
                    "requested_quantity NUMERIC(18, 4), "
                    "requested_uom VARCHAR(40) NOT NULL, "
                    "conversion_weight_kg NUMERIC(18, 6), "
                    "delivery_requirement VARCHAR(500) NOT NULL, "
                    "CONSTRAINT uq_rfx_line_code UNIQUE (version_id, line_code), "
                    "CONSTRAINT ck_rfx_line_positive_quantity CHECK "
                    "(requested_quantity IS NULL OR requested_quantity > 0), "
                    "FOREIGN KEY(version_id) REFERENCES rfx_version (id))"
                )
                cursor.execute(
                    "INSERT INTO rfx_line_new (id, version_id, line_code, description, "
                    "specifications_json, requested_quantity, requested_uom, "
                    "conversion_weight_kg, delivery_requirement) "
                    "SELECT id, version_id, line_code, description, specifications_json, "
                    "requested_quantity, requested_uom, conversion_weight_kg, "
                    "delivery_requirement FROM rfx_line"
                )
                cursor.execute("DROP TABLE rfx_line")
                cursor.execute("ALTER TABLE rfx_line_new RENAME TO rfx_line")
                cursor.execute(
                    "CREATE INDEX ix_rfx_line_line_code ON rfx_line (line_code)"
                )
                cursor.execute(
                    "CREATE INDEX ix_rfx_line_version_id ON rfx_line (version_id)"
                )
                connection.commit()
                cursor.execute("PRAGMA legacy_alter_table=OFF")
                cursor.execute("PRAGMA foreign_keys=ON")
            except Exception:
                connection.rollback()
                raise
            finally:
                cursor.execute("PRAGMA legacy_alter_table=OFF")
                cursor.execute("PRAGMA foreign_keys=ON")
                cursor.close()
                raw_connection.close()
    if engine.dialect.name == "sqlite" and inspect(engine).has_table("rfx_conversation_message"):
        columns = inspect(engine).get_columns("rfx_conversation_message")
        if not any(column["name"] == "turn_feedback_json" for column in columns):
            with engine.begin() as connection:
                connection.execute(text("ALTER TABLE rfx_conversation_message ADD COLUMN turn_feedback_json TEXT"))
    SQLModel.metadata.create_all(engine)
    if engine.dialect.name == "sqlite":
        with engine.begin() as connection:
            connection.exec_driver_sql("BEGIN IMMEDIATE")
            columns = {column["name"] for column in inspect(connection).get_columns("rfx_version")}
            for name, length in (("snapshot_title", 160), ("snapshot_objective", 2000),
                                 ("snapshot_category", 100), ("revision_reason", 1000)):
                if name not in columns:
                    connection.exec_driver_sql(f"ALTER TABLE rfx_version ADD COLUMN {name} VARCHAR({length})")
            for name, definition in {
                "buyer_private_notes": "TEXT NOT NULL DEFAULT ''",
                "procurement_basis_json": "TEXT",
                "unresolved_requirements_json": "TEXT NOT NULL DEFAULT '[]'",
            }.items():
                if name not in columns:
                    connection.exec_driver_sql(f"ALTER TABLE rfx_version ADD COLUMN {name} {definition}")
            invitation_columns = {column["name"] for column in inspect(connection).get_columns("invitation")}
            if "dispatch_attempts" not in invitation_columns:
                connection.exec_driver_sql("ALTER TABLE invitation ADD COLUMN dispatch_attempts INTEGER NOT NULL DEFAULT 0")
            if "dispatch_error" not in invitation_columns:
                connection.exec_driver_sql("ALTER TABLE invitation ADD COLUMN dispatch_error VARCHAR(500)")
            extraction_columns = {column["name"] for column in inspect(connection).get_columns("extraction_source_run")}
            for name, kind in (("progressed_at", "DATETIME"), ("completed_batches", "INTEGER"), ("total_batches", "INTEGER")):
                if name not in extraction_columns:
                    connection.exec_driver_sql(f"ALTER TABLE extraction_source_run ADD COLUMN {name} {kind}")
            if {"published_at", "event_id"} <= columns:
                connection.exec_driver_sql(
                    "UPDATE rfx_version SET "
                    "snapshot_title = (SELECT title FROM sourcingevent WHERE id = rfx_version.event_id), "
                    "snapshot_objective = (SELECT objective FROM sourcingevent WHERE id = rfx_version.event_id), "
                    "snapshot_category = (SELECT category FROM sourcingevent WHERE id = rfx_version.event_id) "
                    "WHERE published_at IS NOT NULL AND snapshot_title IS NULL"
                )
    if engine.dialect.name == "sqlite" and inspect(engine).has_table("rfx_buyer_turn"):
        with engine.begin() as connection:
            connection.exec_driver_sql("BEGIN IMMEDIATE")
            columns = inspect(connection).get_columns("rfx_buyer_turn")
            if not any(column["name"] == "attachment_id" for column in columns):
                connection.exec_driver_sql(
                    "ALTER TABLE rfx_buyer_turn ADD COLUMN "
                    "attachment_id CHAR(32) REFERENCES rfx_composer_attachment(id)"
                )
            if not any(column["name"] == "processing_owner" for column in columns):
                connection.exec_driver_sql("ALTER TABLE rfx_buyer_turn ADD COLUMN processing_owner VARCHAR(96)")
