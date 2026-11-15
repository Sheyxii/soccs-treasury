"""Allow unspent categories to release their entire allocation."""
from alembic import op

revision = 'b74d2198a031'
down_revision = 'ede1d6a6c74d'
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table('budget_categories') as batch:
        batch.drop_constraint('positive_allocation', type_='check')
        batch.create_check_constraint('positive_allocation', 'allocated >= 0')


def downgrade():
    with op.batch_alter_table('budget_categories') as batch:
        batch.drop_constraint('positive_allocation', type_='check')
        batch.create_check_constraint('positive_allocation', 'allocated > 0')
