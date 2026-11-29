"""math subject: group subject/course/mastery streak, math students without a home, lesson ↔ course lesson,
answers, per-topic progress and the current problem of each math task

Revision ID: 0008
Revises: 0007
"""
from alembic import op

revision = "0008"
down_revision = "0007"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""ALTER TABLE groups ADD COLUMN subject TEXT NOT NULL DEFAULT 'it' CHECK (subject IN ('it', 'math')),
                  ADD COLUMN course TEXT,
                  ADD COLUMN mastery_streak INT NOT NULL DEFAULT 10 CHECK (mastery_streak BETWEEN 3 AND 50)""")
    op.execute("ALTER TABLE group_students ALTER COLUMN home_slot DROP NOT NULL")
    op.execute("ALTER TABLE lessons ADD COLUMN course_lesson INT")
    op.execute("""CREATE TABLE math_answers (
        id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
        student_id UUID NOT NULL REFERENCES accounts(id) ON DELETE CASCADE,
        task_id UUID NOT NULL REFERENCES tasks(id) ON DELETE CASCADE,
        problem_id TEXT NOT NULL, topic TEXT NOT NULL, raw TEXT NOT NULL,
        status TEXT NOT NULL CHECK (status IN ('right', 'wrong', 'unclear', 'form')),
        counted BOOLEAN NOT NULL DEFAULT false,
        created_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp())""")
    op.execute("CREATE INDEX math_answers_student ON math_answers (student_id, created_at)")
    op.execute("CREATE INDEX math_answers_task ON math_answers (task_id, created_at)")
    op.execute("""CREATE TABLE math_progress (
        student_id UUID NOT NULL REFERENCES accounts(id) ON DELETE CASCADE,
        course TEXT NOT NULL, topic TEXT NOT NULL,
        attempts INT NOT NULL DEFAULT 0, right_count INT NOT NULL DEFAULT 0, streak INT NOT NULL DEFAULT 0,
        mastered_at TIMESTAMPTZ,
        PRIMARY KEY (student_id, course, topic))""")
    op.execute("""CREATE TABLE math_current (
        task_id UUID PRIMARY KEY REFERENCES tasks(id) ON DELETE CASCADE,
        problem_id TEXT NOT NULL,
        answered BOOLEAN NOT NULL DEFAULT false,
        final_streak INT NOT NULL DEFAULT 0,
        scratch TEXT NOT NULL DEFAULT '')""")


def downgrade() -> None:
    op.execute("DROP TABLE math_current")
    op.execute("DROP TABLE math_progress")
    op.execute("DROP TABLE math_answers")
    op.execute("ALTER TABLE lessons DROP COLUMN course_lesson")
    op.execute("ALTER TABLE group_students ALTER COLUMN home_slot SET NOT NULL")
    op.execute("ALTER TABLE groups DROP COLUMN mastery_streak, DROP COLUMN course, DROP COLUMN subject")
