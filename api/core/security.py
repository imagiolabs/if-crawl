"""SSRF-safe URL validation. Fail closed: an unresolvable host is rejected."""
from __future__ import annotations

import ipaddress
import socket
from urllib.parse import urlsplit, urlunsplit

from fastapi import HTTPException


BLOCKED_NETWORKS = tuple(
    ipaddress.ip_network(cidr)
    for cidr in (
        "0.0.0.0/8", "10.0.0.0/8", "100.64.0.0/10", "127.0.0.0/8",
        "169.254.0.0/16", "172.16.0.0/12", "192.0.0.0/24", "192.0.2.0/24",
        "192.168.0.0/16", "198.18.0.0/15", "198.51.100.0/24", "203.0.113.0/24",
        "224.0.0.0/4", "240.0.0.0/4", "255.255.255.255/32",
        "::/128", "::1/128", "fc00::/7", "fe80::/10", "ff00::/8", "2001:db8::/32",
    )
)


def _blocked(ip: ipaddress.IPv4Address | ipaddress.IPv6Address) -> bool:
    return any(ip in network for network in BLOCKED_NETWORKS) or ip.is_reserved or ip.is_multicast


def _port_for(scheme: str, explicit: int | None) -> int:
    if explicit is not None:
        return explicit
    return 443 if scheme == "https" else 80


def public_url(value: str, *, allow_private: bool = False, allow_ports: bool = False) -> str:
    """Return a normalised public HTTP(S) URL or raise HTTPException(400)."""
    try:
        parts = urlsplit(value)
    except ValueError:
        raise HTTPException(status_code=400, detail="invalid URL")
    if parts.scheme not in ("http", "https") or not parts.hostname:
        raise HTTPException(status_code=400, detail="URL must be absolute HTTP(S)")
    if parts.username is not None or parts.password is not None:
        raise HTTPException(status_code=400, detail="URL credentials are not allowed")
    host = parts.hostname.lower().rstrip(".")
    if len(host) > 253 or not host:
        raise HTTPException(status_code=400, detail="invalid hostname")
    port = _port_for(parts.scheme, parts.port)
    if not allow_ports and port not in (80, 443):
        raise HTTPException(status_code=400, detail="nonstandard ports are disabled")

    try:
        literal = ipaddress.ip_address(host.strip("[]"))
    except ValueError:
        literal = None

    if literal is not None:
        addresses = [literal]
    else:
        try:
            infos = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
        except socket.gaierror:
            raise HTTPException(status_code=400, detail="DNS resolution failed")
        addresses = []
        for info in infos:
            try:
                addresses.append(ipaddress.ip_address(info[4][0].split("%", 1)[0]))
            except ValueError:
                raise HTTPException(status_code=400, detail="invalid DNS answer")
        if not addresses:
            raise HTTPException(status_code=400, detail="DNS resolution failed")

    if not allow_private and any(_blocked(ip) for ip in addresses):
        raise HTTPException(status_code=400, detail="private or reserved target blocked")

    normalised_host = f"[{literal}]" if literal and literal.version == 6 else host
    netloc = normalised_host if parts.port is None else f"{normalised_host}:{parts.port}"
    return urlunsplit((parts.scheme, netloc, parts.path or "/", parts.query, ""))
