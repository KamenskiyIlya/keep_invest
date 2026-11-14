from app.operations.ordering import OperationOrderKey, allocate_order_key
from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import Session


def test_order_keys_are_shared_and_rollback_with_operation() -> None:
    engine = create_engine('sqlite:///:memory:')
    OperationOrderKey.__table__.create(engine)

    with Session(engine) as session:
        assert allocate_order_key(session) == 1
        assert allocate_order_key(session) == 2
        session.commit()

    with Session(engine) as session:
        assert allocate_order_key(session) == 3
        session.commit()

    with Session(engine) as session:
        assert allocate_order_key(session) == 4
        session.rollback()

    with Session(engine) as session:
        assert session.scalar(select(func.count()).select_from(OperationOrderKey)) == 3
        assert allocate_order_key(session) == 4
        session.commit()

    engine.dispose()
