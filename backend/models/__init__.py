from sqlalchemy import inspect, text

from .database import Base, engine, get_db
from .user import InternalUser
from .interaction import Customer, Interaction, ActionLog
from .attachment import Attachment


def _upgrade_status_column() -> None:
    """One-time fix for databases created before `interactions.status` became plain text.
    The old native enum stored member names (e.g. PENDING); convert them to the values the
    code uses (e.g. Pending). No-op once converted. Remove when migrations are added."""
    if engine.dialect.name != "postgresql" or not inspect(engine).has_table("interactions"):
        return
    with engine.begin() as conn:
        udt = conn.execute(text(
            "SELECT udt_name FROM information_schema.columns "
            "WHERE table_name = 'interactions' AND column_name = 'status'"
        )).scalar()
        if udt != "statusenum":
            return
        mapping = " ".join(
            f"WHEN '{member.name}' THEN '{member.value}'" for member in Interaction.StatusEnum
        )
        conn.execute(text(
            "ALTER TABLE interactions ALTER COLUMN status DROP DEFAULT, "
            f"ALTER COLUMN status TYPE VARCHAR USING (CASE status::text {mapping} ELSE status::text END)"
        ))
        conn.execute(text("DROP TYPE IF EXISTS statusenum"))


# Create all tables in the database on import for MVP
Base.metadata.create_all(bind=engine)
_upgrade_status_column()
