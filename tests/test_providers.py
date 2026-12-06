import pytest

from app.integrations.providers import detect_provider


@pytest.mark.parametrize(
    ("url", "expected"),
    [
        ("https://www.youtube.com/watch?v=abc", "youtube"),
        ("https://youtu.be/abc", "youtube"),
        ("http://m.youtube.com/watch?v=abc", "youtube"),
        ("https://vimeo.com/123456", "vimeo"),
        ("  https://YOUTUBE.com/watch?v=abc  ", "youtube"),
    ],
)
def test_supported_urls(url: str, expected: str) -> None:
    provider = detect_provider(url)
    assert provider is not None
    assert provider.name == expected


@pytest.mark.parametrize(
    "url",
    [
        "https://evil.example/video",
        "https://youtube.com.evil.example/watch?v=abc",
        "https://notyoutube.com/watch?v=abc",
        "https://youtube.com@evil.example/watch",
        "https://user:pass@youtube.com/watch?v=abc",
        "https://youtube.com:8443/watch?v=abc",
        "ftp://youtube.com/watch?v=abc",
        "file:///etc/passwd",
        "javascript:alert(1)",
        "http://127.0.0.1/admin",
        "not a url",
        "",
    ],
)
def test_rejected_urls(url: str) -> None:
    assert detect_provider(url) is None
