"""Дозволені провайдери відео та їхні oEmbed-ендпоінти.

Запит завжди йде на ЖОРСТКО ЗАДАНИЙ ендпоінт провайдера, а URL користувача передається лише
як параметр. Тому сервер ніколи не звертається за адресою, яку вказав клієнт (захист від SSRF).
"""

from dataclasses import dataclass
from urllib.parse import urlsplit


@dataclass(frozen=True)
class Provider:
    name: str
    hosts: frozenset[str]
    oembed_endpoint: str


PROVIDERS: tuple[Provider, ...] = (
    Provider(
        name="youtube",
        hosts=frozenset({"youtube.com", "www.youtube.com", "m.youtube.com", "youtu.be"}),
        oembed_endpoint="https://www.youtube.com/oembed",
    ),
    Provider(
        name="vimeo",
        hosts=frozenset({"vimeo.com", "www.vimeo.com"}),
        oembed_endpoint="https://vimeo.com/api/oembed.json",
    ),
)


def detect_provider(url: str) -> Provider | None:
    """Повертає провайдера, якщо URL — http(s) на дозволений хост без облікових даних."""
    try:
        parts = urlsplit(url.strip())
        hostname = parts.hostname
        port = parts.port
    except ValueError:
        return None
    if parts.scheme not in ("http", "https") or not hostname:
        return None
    if parts.username or parts.password or port not in (None, 80, 443):
        return None
    host = hostname.lower()
    for provider in PROVIDERS:
        if host in provider.hosts:
            return provider
    return None
