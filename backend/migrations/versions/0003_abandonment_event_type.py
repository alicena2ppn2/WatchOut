"""유기 유형 코드를 VLM 출력 규격(vlm/README.md)에 맞춰 dumping → abandonment로 변경

Revision ID: 0003
Revises: 0002
Create Date: 2026-11-05
"""
from typing import Sequence, Union

from alembic import op

revision: str = "0003"
down_revision: Union[str, Sequence[str], None] = "0002"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _types(abandon: str, *, abnormal_only: bool) -> str:
    values = ["unpaid_exit", "vandalism", "long_stay", "smoking", abandon]
    if not abnormal_only:
        values += ["normal", "unclear"]
    return "event_type IN (" + ", ".join(f"'{v}'" for v in values) + ")"


def _fk(on: bool) -> None:
    # SQLite batch 변경 중 부모 테이블 재생성으로 자식 행이 CASCADE 삭제되지 않게 잠시 끈다.
    if op.get_bind().dialect.name == "sqlite":
        op.execute(f"PRAGMA foreign_keys={'ON' if on else 'OFF'}")


def _switch(old: str, new: str) -> None:
    _fk(False)
    with op.batch_alter_table("events") as b:
        b.drop_constraint("ck_events_event_type", type_="check")
    op.execute(f"UPDATE events SET event_type = '{new}' WHERE event_type = '{old}'")
    with op.batch_alter_table("events") as b:
        b.create_check_constraint("ck_events_event_type", _types(new, abnormal_only=False))
    with op.batch_alter_table("ground_truth_labels") as b:
        b.drop_constraint("ck_gt_labels_event_type", type_="check")
    op.execute(f"UPDATE ground_truth_labels SET event_type = '{new}' WHERE event_type = '{old}'")
    with op.batch_alter_table("ground_truth_labels") as b:
        b.create_check_constraint("ck_gt_labels_event_type", _types(new, abnormal_only=True))
    _fk(True)


def upgrade() -> None:
    _switch("dumping", "abandonment")


def downgrade() -> None:
    _switch("abandonment", "dumping")
