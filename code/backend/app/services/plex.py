import uuid
from dataclasses import dataclass
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Setting

PLEX_PRODUCT_NAME = "MetaDatarr"
CLIENT_IDENTIFIER_KEY = "plex_client_identifier"
PRODUCT_NAME_KEY = "plex_product_name"


@dataclass(frozen=True)
class PlexIdentity:
    client_identifier: str
    product_name: str


class PlexService:
    def __init__(self, db: AsyncSession):
        self.db = db

    async def get_client_identity(self) -> PlexIdentity:
        """Resolve the install-scoped Plex client identity, creating it once."""
        identifier_result = await self.db.execute(
            select(Setting).where(Setting.key == CLIENT_IDENTIFIER_KEY)
        )
        identifier_setting = identifier_result.scalar_one_or_none()

        product_result = await self.db.execute(
            select(Setting).where(Setting.key == PRODUCT_NAME_KEY)
        )
        product_setting = product_result.scalar_one_or_none()

        client_identifier = identifier_setting.value if identifier_setting else str(uuid.uuid4())
        product_name = product_setting.value if product_setting else PLEX_PRODUCT_NAME

        if not identifier_setting:
            self.db.add(Setting(key=CLIENT_IDENTIFIER_KEY, value=client_identifier))
        if not product_setting:
            self.db.add(Setting(key=PRODUCT_NAME_KEY, value=product_name))

        await self.db.commit()

        return PlexIdentity(
            client_identifier=client_identifier,
            product_name=product_name,
        )