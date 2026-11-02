from sqlalchemy import CheckConstraint, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from ..db import Base


class Asset(Base):
    __tablename__ = 'assets'
    __table_args__ = (
        CheckConstraint(
            'length(trim(ticker)) > 0', name='ck_assets_tiker_not_blank'
        ),
        CheckConstraint(
            'length(trim(name)) > 0',
            name='ck_assets_name_not_blank',
        ),
        CheckConstraint(
            "kind IN ('stock', 'fund', 'bond')",
            name='ck_assets_kind',
        ),
        UniqueConstraint('instrument_uid', name='uq_assets_instrument_uid'),
        CheckConstraint('lot > 0', name='ck_assets_lot_positive'),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    ticker: Mapped[str] = mapped_column(String(32))
    name: Mapped[str] = mapped_column(String(200))
    kind: Mapped[str] = mapped_column(String(10))
    instrument_uid: Mapped[str] = mapped_column(String(64))
    isin: Mapped[str | None] = mapped_column(String(12))
    class_code: Mapped[str | None] = mapped_column(String(32))
    currency: Mapped[str] = mapped_column(String(3))
    lot: Mapped[int] = mapped_column()
    bond = relationship('Bond', uselist=False, lazy='selectin')
