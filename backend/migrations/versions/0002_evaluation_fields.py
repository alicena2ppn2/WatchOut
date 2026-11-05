"""평가용 필드: 독립 정답 라벨, 영상 분할·시나리오·출처, 사건 후보 출처, 실험 ID, 유기(dumping) 유형

Revision ID: 0002
Revises: 0001
Create Date: 2026-11-05
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0002"
down_revision: Union[str, Sequence[str], None] = "0001"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

OLD_TYPES = "event_type IN ('unpaid_exit', 'vandalism', 'long_stay', 'smoking', 'normal', 'unclear')"
NEW_TYPES = "event_type IN ('unpaid_exit', 'vandalism', 'long_stay', 'smoking', 'dumping', 'normal', 'unclear')"
ABNORMAL = "event_type IN ('unpaid_exit', 'vandalism', 'long_stay', 'smoking', 'dumping')"


def _fk(on: bool) -> None:
    # SQLite batch 변경은 테이블을 새로 만들어 복사한다. 외래키가 켜져 있으면 부모 테이블을
    # 지울 때 ON DELETE CASCADE로 자식 행이 삭제되므로, 변경하는 동안만 끈다.
    if op.get_bind().dialect.name == "sqlite":
        op.execute(f"PRAGMA foreign_keys={'ON' if on else 'OFF'}")


def upgrade() -> None:
    _fk(False)
    with op.batch_alter_table("videos") as b:
        b.add_column(sa.Column("dataset_video_id", sa.Text(), nullable=True))
        b.add_column(sa.Column("split", sa.Text(), nullable=True))
        b.add_column(sa.Column("source", sa.Text(), nullable=True))
        b.add_column(sa.Column("license_note", sa.Text(), nullable=True))
        b.add_column(sa.Column("scenario_tags_json", sa.Text(), nullable=False, server_default="[]"))
        b.add_column(sa.Column("label_status", sa.Text(), nullable=False, server_default="UNLABELED"))
        b.create_unique_constraint("uq_videos_dataset_video_id", ["dataset_video_id"])
        b.create_check_constraint("ck_videos_split", "split IS NULL OR split IN ('dev', 'test')")
        b.create_check_constraint("ck_videos_label_status", "label_status IN ('UNLABELED', 'LABELED')")

    with op.batch_alter_table("analysis_jobs") as b:
        b.add_column(sa.Column("experiment_id", sa.Text(), nullable=True))
        b.create_index("ix_analysis_jobs_experiment", ["experiment_id"], unique=False)

    with op.batch_alter_table("events") as b:
        b.add_column(sa.Column("candidate_source", sa.Text(), nullable=False, server_default="uniform"))
        b.add_column(sa.Column("candidate_start_sec", sa.Float(), nullable=True))
        b.add_column(sa.Column("candidate_end_sec", sa.Float(), nullable=True))
        b.drop_constraint("ck_events_event_type", type_="check")
        b.create_check_constraint("ck_events_event_type", NEW_TYPES)
        b.create_check_constraint("ck_events_candidate_source", "candidate_source IN ('uniform', 'xml', 'manual')")

    op.create_table(
        "ground_truth_labels",
        sa.Column("id", sa.Text(), nullable=False),
        sa.Column("video_id", sa.Text(), nullable=False),
        sa.Column("event_type", sa.Text(), nullable=False),
        sa.Column("start_sec", sa.Float(), nullable=False),
        sa.Column("end_sec", sa.Float(), nullable=False),
        sa.Column("annotator", sa.Text(), nullable=False),
        sa.Column("guideline_version", sa.Text(), nullable=False),
        sa.Column("note", sa.Text(), nullable=True),
        sa.Column("created_at", sa.Text(), nullable=False),
        sa.CheckConstraint(ABNORMAL, name="ck_gt_labels_event_type"),
        sa.CheckConstraint("start_sec >= 0 AND start_sec <= end_sec", name="ck_gt_labels_time_range"),
        sa.ForeignKeyConstraint(["video_id"], ["videos.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_gt_labels_video", "ground_truth_labels", ["video_id", "start_sec"])
    _fk(True)


def downgrade() -> None:
    _fk(False)
    op.drop_index("ix_gt_labels_video", table_name="ground_truth_labels")
    op.drop_table("ground_truth_labels")
    with op.batch_alter_table("events") as b:
        b.drop_constraint("ck_events_candidate_source", type_="check")
        b.drop_constraint("ck_events_event_type", type_="check")
        b.create_check_constraint("ck_events_event_type", OLD_TYPES)
        b.drop_column("candidate_end_sec")
        b.drop_column("candidate_start_sec")
        b.drop_column("candidate_source")
    with op.batch_alter_table("analysis_jobs") as b:
        b.drop_index("ix_analysis_jobs_experiment")
        b.drop_column("experiment_id")
    with op.batch_alter_table("videos") as b:
        b.drop_constraint("ck_videos_label_status", type_="check")
        b.drop_constraint("ck_videos_split", type_="check")
        b.drop_constraint("uq_videos_dataset_video_id", type_="unique")
        for c in ("label_status", "scenario_tags_json", "license_note", "source", "split", "dataset_video_id"):
            b.drop_column(c)
    _fk(True)
