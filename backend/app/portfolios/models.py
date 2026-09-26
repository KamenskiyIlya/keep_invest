from sqlalchemy import CheckConstraint, String
from sqlalchemy.orm import Mapped, mapped_column

from ..db import Base


class Portfolio(Base):
    __tablename__ = 'portfolios'
    __table_args__ = (
        CheckConstraint(
            'length(trim(name)) > 0',
            name='ck_portfolios_name_not_blank',
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(100), nullable=False)
