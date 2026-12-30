"""Identity of the subscription used to fetch one harvest manifest."""

from hashlib import sha256


def feed_fingerprint(protocol: str, feed_url: str) -> str:
    return sha256(f"{protocol}\n{feed_url}".encode()).hexdigest()
