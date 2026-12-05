import re
from urllib.parse import urljoin, urlsplit

import requests

from removebg.infrastructure.public_network import public_proxy


def parse_shopee_url(url: str):
    current = str(url or "").strip()
    seen = set()
    for _ in range(6):
        parsed = urlsplit(current)
        host = (parsed.hostname or "").lower()
        if (parsed.scheme != "https" or parsed.username or parsed.password or parsed.port not in (None, 443)
                or host not in {"shope.ee", "s.shopee.co.id", "shopee.co.id", "www.shopee.co.id"} or current in seen):
            break
        seen.add(current)
        if host in {"shopee.co.id", "www.shopee.co.id"}:
            match = re.search(r"(?:i\.|/product/)(\d+)[./](\d+)(?:/|$)", parsed.path)
            if match:
                return int(match[1]), int(match[2])
        with public_proxy() as proxy:
            response = requests.head(current, proxies=proxy.requests, allow_redirects=False, timeout=10)
        if not response.is_redirect:
            break
        current = urljoin(current, response.headers["Location"])
    return None, None
