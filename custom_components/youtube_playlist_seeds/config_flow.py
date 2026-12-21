"""OAuth2 config flow."""
from __future__ import annotations
import logging
from collections.abc import Mapping
from typing import Any
from homeassistant.helpers import config_entry_oauth2_flow
from .const import DOMAIN, SCOPE

class OAuth2FlowHandler(config_entry_oauth2_flow.AbstractOAuth2FlowHandler, domain=DOMAIN):
    DOMAIN = DOMAIN
    @property
    def logger(self) -> logging.Logger:
        return logging.getLogger(__name__)
    @property
    def extra_authorize_data(self) -> dict[str, Any]:
        return {"scope": SCOPE, "access_type": "offline", "prompt": "consent"}
    async def async_oauth_create_entry(self, data: dict) -> Any:
        return self.async_create_entry(title="YouTube Playlist Seeds", data=data)
    async def async_step_reauth(self, entry_data: Mapping[str, Any]) -> Any:
        return await self.async_step_user()
