"""Entidade base: agrupa todas as entidades sob um único dispositivo."""

from __future__ import annotations

from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN, MANUFACTURER
from .coordinator import SonoffDiyCoordinator


class SonoffDiyEntity(CoordinatorEntity[SonoffDiyCoordinator]):
    _attr_has_entity_name = True

    def __init__(self, coordinator: SonoffDiyCoordinator, chave: str) -> None:
        super().__init__(coordinator)
        device_id = coordinator.config_entry.unique_id or coordinator.client.device_id
        estado = coordinator.data
        self._attr_unique_id = f"{device_id}_{chave}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, device_id)},
            manufacturer=MANUFACTURER,
            model=estado.model,
            name=f"Sonoff {device_id}",
            sw_version=estado.firmware,
            configuration_url=f"http://{coordinator.client.host}:{coordinator.client.port}/zeroconf/info",
        )
