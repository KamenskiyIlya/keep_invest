from sqlalchemy import Sequence

from ..db import Base

operation_order_seq = Sequence('operation_order_seq', metadata=Base.metadata)
