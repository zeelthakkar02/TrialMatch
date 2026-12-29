"""Import every model here, so Alembic can see it when it compares code with the database."""

from app.db.models.run import FINISHED, Run, RunStatus
from app.db.models.run_event import RunEvent
from app.db.models.trial import Trial
from app.db.models.user import User
from app.db.models.user_session import UserSession

__all__ = ["FINISHED", "Run", "RunEvent", "RunStatus", "Trial", "User", "UserSession"]
