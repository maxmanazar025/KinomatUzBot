"""Bepul hostingda (Render) 24/7 ishlash uchun.

Render'ning bepul Web Service'i 15 daqiqa so'rov kelmasa uxlab qoladi va faqat
PORT dagi HTTP serverga kelgan so'rov uni uyg'otadi. Shuning uchun:
  • PORT berilgan bo'lsa — kichik HTTP server ochiladi ("/" va "/health");
  • KEEPALIVE_URL (yoki Render bergan RENDER_EXTERNAL_URL) bo'lsa — bot har 5 daqiqada
    shu manzilga o'zi so'rov yuborib turadi, shunda servis uxlamaydi.
"""
from __future__ import annotations

import asyncio
import logging
import os

from aiohttp import ClientSession, ClientTimeout, web

log = logging.getLogger(__name__)
PING_INTERVAL = 5 * 60


async def start_http_server() -> web.AppRunner | None:
    port = os.getenv("PORT", "").strip()
    if not port:
        return None

    async def ok(_: web.Request) -> web.Response:
        return web.Response(text="Kinomat bot ishlayapti ✅")

    app = web.Application()
    app.router.add_get("/", ok)
    app.router.add_get("/health", ok)
    runner = web.AppRunner(app, access_log=None)
    await runner.setup()
    await web.TCPSite(runner, "0.0.0.0", int(port)).start()
    log.info("HTTP server: 0.0.0.0:%s", port)
    return runner


async def self_ping() -> None:
    url = (os.getenv("KEEPALIVE_URL") or os.getenv("RENDER_EXTERNAL_URL") or "").strip()
    if not url:
        return
    url = url.rstrip("/") + "/health"
    log.info("Har %d daqiqada uyg'otish: %s", PING_INTERVAL // 60, url)
    async with ClientSession(timeout=ClientTimeout(total=30)) as session:
        while True:
            await asyncio.sleep(PING_INTERVAL)
            try:
                async with session.get(url) as resp:
                    if resp.status != 200:
                        log.warning("Uyg'otish so'rovi: HTTP %s", resp.status)
            except Exception as e:  # noqa: BLE001 — tarmoq xatosi botni to'xtatmasin
                log.warning("Uyg'otish so'rovi muvaffaqiyatsiz: %s", e)
