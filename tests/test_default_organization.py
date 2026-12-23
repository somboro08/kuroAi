from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import Session

from app.models.auth import Organization, User
from app.models.base import Base
from app.models.wallet import Wallet
from app.services.wallet import resolve_organization


def test_wallet_access_provisions_one_default_organization_and_wallet():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        user = User(fullname="Test KuroAI", email="test@example.test", password_hash="unused")
        db.add(user)
        db.commit()

        first = resolve_organization(db, user)
        second = resolve_organization(db, user)

        assert first.id == second.id
        assert db.scalar(select(func.count()).select_from(Organization)) == 1
        wallet = db.scalar(select(Wallet).where(Wallet.organization_id == first.id))
        assert wallet is not None
        assert str(wallet.balance_fcfa) == "0.00"
