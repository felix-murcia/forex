"""Destino del registro diario: un fichero JSONL al que solo se añaden líneas; las anteriores no se reescriben."""
import json
from datetime import date
from pathlib import Path
from typing import Optional


class RegistroJsonl:
    def __init__(self, ruta: Path):
        self._ruta = Path(ruta)

    def ultimo_dia(self) -> Optional[date]:
        if not self._ruta.exists():
            return None
        lineas = [l for l in self._ruta.read_text(encoding="utf-8").splitlines() if l.strip()]
        return date.fromisoformat(json.loads(lineas[-1])["dia"]) if lineas else None

    def anadir(self, linea: dict) -> None:
        with self._ruta.open("a", encoding="utf-8") as f:
            f.write(json.dumps(linea, ensure_ascii=False) + "\n")
