from __future__ import annotations

import json
from pathlib import Path
from typing import Any


class JSONFileReader:
    """Читает JSON-файлы и преобразует ошибки в понятные сообщения."""

    def read(self, path: Path) -> Any:
        """Возвращает содержимое JSON-файла как Python-объект."""
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except FileNotFoundError as error:
            raise RuntimeError(
                f"Файл резервных данных не найден: {path}"
            ) from error
        except (OSError, json.JSONDecodeError) as error:
            raise RuntimeError(f"Не удалось прочитать {path}: {error}") from error
