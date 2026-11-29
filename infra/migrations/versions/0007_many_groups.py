"""many groups: the teacher's active group (latest active_at) and each student's own home slot (the /home volume),
unique across all groups; existing students keep their volume (home_slot = seat)

Revision ID: 0007
Revises: 0006
"""
from alembic import op

revision = "0007"
down_revision = "0006"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("ALTER TABLE groups ADD COLUMN active_at TIMESTAMPTZ")
    op.execute("UPDATE groups SET active_at = created_at")
    op.execute("ALTER TABLE group_students ADD COLUMN home_slot INT")
    op.execute("UPDATE group_students SET home_slot = seat")
    op.execute("ALTER TABLE group_students ALTER COLUMN home_slot SET NOT NULL")
    op.execute("CREATE UNIQUE INDEX group_students_home_slot ON group_students (home_slot)")


def downgrade() -> None:
    op.execute("DROP INDEX group_students_home_slot")
    op.execute("ALTER TABLE group_students DROP COLUMN home_slot")
    op.execute("ALTER TABLE groups DROP COLUMN active_at")
