"""terminal sessions journal: when the browser terminal connected and who closed it (browser with its code, the shell,
the server) — to see why students were thrown out of the terminal

Revision ID: 0009
Revises: 0008
"""
from alembic import op

revision = "0009"
down_revision = "0008"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""CREATE TABLE terminal_sessions (id BIGSERIAL PRIMARY KEY,
                      account_id UUID NOT NULL REFERENCES accounts(id) ON DELETE CASCADE,
                      opened_at TIMESTAMPTZ NOT NULL DEFAULT now(), closed_at TIMESTAMPTZ,
                      reason TEXT, code INTEGER, detail TEXT)""")
    op.execute("CREATE INDEX terminal_sessions_account ON terminal_sessions (account_id, id)")


def downgrade() -> None:
    op.execute("DROP TABLE terminal_sessions")
