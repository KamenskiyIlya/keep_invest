from sqlalchemy import Integer
from sqlalchemy.orm import Mapped, Session, mapped_column

from ..db import Base


class OperationOrderKey(Base):
    __tablename__ = 'operation_order_keys'

    id: Mapped[int] = mapped_column(Integer, primary_key=True)


def allocate_order_key(session: Session) -> int:
    key = OperationOrderKey()
    session.add(key)
    session.flush()
    return key.id
