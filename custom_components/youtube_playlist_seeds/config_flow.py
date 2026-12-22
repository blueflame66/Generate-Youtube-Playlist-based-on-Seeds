"""OAuth2 config flow."""
from __future__ import annotations
import logging
from collections.abc import Mapping
from typing import Any
from homeassistant.helpers import config_entry_oauth2_flow
import voluptuous as vol
from homeassistant import config_entries
from homeassistant.core import callback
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
    @staticmethod
    @callback
    def async_get_options_flow(config_entry):
        return OptionsFlowHandler()


class OptionsFlowHandler(config_entries.OptionsFlow):
    async def async_step_init(self, user_input=None):
        if user_input is not None:
            return self.async_create_entry(title="", data=user_input)
        return self.async_show_form(
            step_id="init",
            data_schema=vol.Schema({
                vol.Optional("show_sidebar",
                             default=self.config_entry.options.get("show_sidebar", True)): bool,
            }))
