"""several courses per school group (math8 + phys8): groups.courses, the course of each course lesson

Revision ID: 0010
Revises: 0009
"""
from alembic import op

revision = "0010"
down_revision = "0009"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("ALTER TABLE groups ADD COLUMN courses TEXT[] NOT NULL DEFAULT '{}'")
    # школьные группы учат и математику, и физику (договорились: те же ученики)
    op.execute("UPDATE groups SET courses = ARRAY['math8', 'phys8'] WHERE subject = 'math'")
    op.execute("ALTER TABLE lessons ADD COLUMN course TEXT")
    op.execute("""UPDATE lessons l SET course = COALESCE(g.course, 'math8') FROM groups g
                  WHERE l.group_id = g.id AND l.course_lesson IS NOT NULL""")


def downgrade() -> None:
    op.execute("ALTER TABLE lessons DROP COLUMN course")
    op.execute("ALTER TABLE groups DROP COLUMN courses")
