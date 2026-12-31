"""Attribute des Sensors Aktuelle Zone: eingestellte SOC-Schwellen."""
from __future__ import annotations

import asyncio

from tests import harness as h
from tests.test_status_texts import _coord

C = h.const


def test_schwellen_folgen_den_settings():
    _, coord = _coord("de")
    zone = h.sensor_mod.ZoneSensor(coord)
    assert zone.extra_state_attributes == {
        "zone1_limit": C.SETTINGS_DEFAULTS[C.S_ZONE1_LIMIT],
        "zone3_limit": C.SETTINGS_DEFAULTS[C.S_ZONE3_LIMIT],
    }
    gemeldet = []
    coord.register_entity_listener(lambda: gemeldet.append(zone.extra_state_attributes))
    asyncio.run(coord.async_update_settings({C.S_ZONE1_LIMIT: 60, C.S_ZONE3_LIMIT: 15}))
    assert gemeldet[-1] == {"zone1_limit": 60, "zone3_limit": 15}
