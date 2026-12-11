"""Búsqueda automática: sincroniza las fuentes cada cierto tiempo mientras la app está abierta."""

import logging
import threading

from app.config import get_settings
from app.db import SessionLocal
from app.services.fit import ensure_all
from app.services.ingest import sync_sources

log = logging.getLogger("postula.scheduler")


class AutoSync:
    """Hilo en segundo plano que llama a `sync_sources` cada `auto_sync_hours` horas."""

    def __init__(self, hours: float, first_delay: float = 60.0) -> None:
        self.interval = hours * 3600
        self.first_delay = first_delay
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None

    def start(self) -> None:
        if self.interval <= 0 or self._thread is not None:
            return
        self._thread = threading.Thread(target=self._run, name="auto-sync", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        if self._thread is not None:
            self._thread.join(timeout=5)

    def run_once(self) -> None:
        with SessionLocal() as db:
            results = sync_sources(db)
            ensure_all(db)
        created = sum(r.created for r in results)
        log.info("Búsqueda automática: %s vacantes nuevas", created)

    def _run(self) -> None:
        delay = self.first_delay
        while not self._stop.wait(delay):
            try:
                self.run_once()
            except Exception:  # noqa: BLE001 - un fallo no debe detener las siguientes búsquedas
                log.exception("Falló la búsqueda automática")
            delay = self.interval


def from_settings() -> AutoSync:
    return AutoSync(get_settings().auto_sync_hours)
