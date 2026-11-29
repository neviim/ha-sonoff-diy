"""Constantes da integração Sonoff DIY."""

from datetime import timedelta

DOMAIN = "sonoff_diy"
MANUFACTURER = "SONOFF"

CONF_DEVICE_ID = "device_id"

DEFAULT_PORT = 8081
SCAN_INTERVAL = timedelta(seconds=5)   # botão físico aparece em até 5 s (2 aparelhos: carga desprezível)
CONFIRMACAO_APOS = 1.0                   # segundos até reler o aparelho depois de um comando
