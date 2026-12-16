"""In-app notifications and the record of what the scheduled jobs did (System Design
§3.4, Database Design §3.1).

A notification belongs to one user, who marks it read; when email is set up, the job
that made it also mails it and notes when. Asset expiry notices remember which asset
was announced for which expiry date and stage, so an asset is announced once when it
enters the alert window and once when it expires, not every day.
"""

from datetime import date, datetime
from enum import StrEnum

from sqlalchemy import Date, ForeignKey, Index, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.core.types import NOW, TABLE_OPTS, BigPK, BigUnsigned, SmallUnsigned, Timestamp, str_enum


class NotificationType(StrEnum):
    ASSET_EXPIRING = "ASSET_EXPIRING"
    ASSET_EXPIRED = "ASSET_EXPIRED"


class Notification(Base):
    __tablename__ = "notifications"
    __table_args__ = (Index("ix_notifications_user_unread", "user_id", "read_at"), TABLE_OPTS)

    id: Mapped[BigPK]
    user_id: Mapped[int] = mapped_column(BigUnsigned, ForeignKey("users.id", ondelete="CASCADE"))
    type: Mapped[str] = mapped_column(String(40))
    title: Mapped[str] = mapped_column(String(200))
    body: Mapped[str | None] = mapped_column(String(1000))
    link: Mapped[str | None] = mapped_column(String(255))
    read_at: Mapped[datetime | None] = mapped_column(Timestamp)
    emailed_at: Mapped[datetime | None] = mapped_column(Timestamp)
    created_at: Mapped[datetime] = mapped_column(Timestamp, server_default=NOW)


class ExpiryStage(StrEnum):
    EXPIRING = "EXPIRING"  # within the church's alert days
    EXPIRED = "EXPIRED"


class AssetExpiryNotice(Base):
    __tablename__ = "asset_expiry_notices"
    __table_args__ = (
        UniqueConstraint("asset_id", "expiry_date", "stage", name="uq_asset_expiry_notices"),
        TABLE_OPTS,
    )

    id: Mapped[BigPK]
    asset_id: Mapped[int] = mapped_column(BigUnsigned, ForeignKey("assets.id"))
    expiry_date: Mapped[date] = mapped_column(Date)
    stage: Mapped[ExpiryStage] = mapped_column(str_enum(ExpiryStage))
    recipients: Mapped[int] = mapped_column(SmallUnsigned)
    notified_at: Mapped[datetime] = mapped_column(Timestamp, server_default=NOW)


class JobStatus(StrEnum):
    RUNNING = "RUNNING"
    OK = "OK"
    FAILED = "FAILED"


class JobRun(Base):
    __tablename__ = "job_runs"
    # One run per job and church day: the scheduler claims the day by inserting the row,
    # so a second scheduler started by mistake finds it taken and skips the job.
    __table_args__ = (UniqueConstraint("job", "run_date", name="uq_job_runs_daily"), TABLE_OPTS)

    id: Mapped[BigPK]
    job: Mapped[str] = mapped_column(String(40))
    run_date: Mapped[date] = mapped_column(Date)  # the church day it ran for
    status: Mapped[JobStatus] = mapped_column(str_enum(JobStatus))
    detail: Mapped[str | None] = mapped_column(String(1000))
    started_at: Mapped[datetime] = mapped_column(Timestamp, server_default=NOW)
    finished_at: Mapped[datetime | None] = mapped_column(Timestamp)
