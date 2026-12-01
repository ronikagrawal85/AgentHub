"""Central ORM model import registry used by Alembic discovery.

Business modules will import their owned models here when those modules are
implemented. Importing this module from Alembic ensures every registered model
is attached to ``Base.metadata`` before autogeneration runs.
"""

from app.auth import models as auth_models  # noqa: F401
from app.memberships import models as membership_models  # noqa: F401
from app.users import models as user_models  # noqa: F401
from app.workspaces import models as workspace_models  # noqa: F401
