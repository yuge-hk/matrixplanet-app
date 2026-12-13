"""Tiny HTTP helper with HTTP/SOCKS5 proxy support (stdlib + optional PySocks)."""
from __future__ import annotations

import http.client
import json
import ssl
import urllib.parse
import urllib.request
from typing import Optional

from .base import QuoteError


def _proxy_parts(proxy: str):
    if "://" not in proxy:
        proxy = "http://" + proxy
    u = urllib.parse.urlsplit(proxy)
    return u.scheme.lower(), u.hostname, u.port, u.username, u.password


def get(url: str, proxy: str = "", timeout: float = 8.0,
        headers: Optional[dict] = None) -> bytes:
    headers = headers or {}
    if proxy and _proxy_parts(proxy)[0].startswith("socks"):
        return _socks_get(url, proxy, timeout, headers)
    handlers = []
    if proxy:
        handlers.append(urllib.request.ProxyHandler({"http": proxy, "https": proxy}))
    opener = urllib.request.build_opener(*handlers)
    req = urllib.request.Request(url, headers=headers)
    try:
        with opener.open(req, timeout=timeout) as r:
            return r.read()
    except Exception as exc:
        raise QuoteError(str(exc)) from exc


def _socks_get(url: str, proxy: str, timeout: float, headers: dict) -> bytes:
    try:
        import socks  # PySocks
    except ImportError:
        raise QuoteError("SOCKS5 代理需要 PySocks：pip install PySocks")

    scheme, phost, pport, puser, ppass = _proxy_parts(proxy)
    kind = socks.SOCKS5 if scheme.startswith("socks5") else socks.SOCKS4
    u = urllib.parse.urlsplit(url)
    path = u.path + (("?" + u.query) if u.query else "")

    class _Tunnel(http.client.HTTPSConnection):
        def connect(self):
            raw = socks.socksocket()
            raw.set_proxy(kind, phost, pport or 1080, username=puser, password=ppass)
            raw.settimeout(timeout)
            raw.connect((self.host, self.port))
            self.sock = self._context.wrap_socket(raw, server_hostname=self.host)

    tunnel = _Tunnel(u.hostname, timeout=timeout)
    try:
        tunnel.request("GET", path, headers=headers)
        resp = tunnel.getresponse()
        if resp.status >= 400:
            raise QuoteError(f"HTTP {resp.status}")
        return resp.read()
    except QuoteError:
        raise
    except Exception as exc:
        raise QuoteError(str(exc)) from exc
    finally:
        tunnel.close()
