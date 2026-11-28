import uuid

from sqlalchemy import select

from app.models import Setting
from app.services.plex import (
    CLIENT_IDENTIFIER_KEY,
    PLEX_PRODUCT_NAME,
    PRODUCT_NAME_KEY,
    PlexService,
)


def _get_identity(db):
    return PlexService(db).get_client_identity()


async def _read_setting(db, key):
    result = await db.execute(select(Setting).where(Setting.key == key))
    return result.scalar_one_or_none()


def test_first_access_creates_identifier_and_product(run_db):
    identity = run_db(_get_identity)

    assert identity.client_identifier
    uuid.UUID(identity.client_identifier)
    assert identity.product_name == "MetaDatarr"
    assert identity.product_name == PLEX_PRODUCT_NAME

    async def assert_rows(db):
        identifier = await _read_setting(db, CLIENT_IDENTIFIER_KEY)
        product = await _read_setting(db, PRODUCT_NAME_KEY)
        return identifier, product

    identifier, product = run_db(assert_rows)
    assert identifier is not None
    assert identifier.value == identity.client_identifier
    assert product is not None
    assert product.value == identity.product_name


def test_second_access_reuses_identical_values(run_db):
    first = run_db(_get_identity)
    second = run_db(_get_identity)

    assert second.client_identifier == first.client_identifier
    assert second.product_name == first.product_name


def test_startup_seed_persists_and_never_regenerates(client, run_db):
    first = run_db(_get_identity)
    second = run_db(_get_identity)

    assert second.client_identifier == first.client_identifier
    assert second.product_name == first.product_name


def test_existing_values_are_preserved(run_db):
    async def seed(db):
        db.add_all(
            [
                Setting(key=CLIENT_IDENTIFIER_KEY, value="known-client-id"),
                Setting(key=PRODUCT_NAME_KEY, value="KnownProduct"),
            ]
        )
        await db.commit()

    run_db(seed)

    identity = run_db(_get_identity)

    assert identity.client_identifier == "known-client-id"
    assert identity.product_name == "KnownProduct"