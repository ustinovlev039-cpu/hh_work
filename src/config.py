import os
import re
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv


BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")


@dataclass(frozen=True)
class DatabaseConfig:
    """Настройки подключения к PostgreSQL."""

    host: str
    port: int
    name: str
    user: str
    password: str


@dataclass(frozen=True)
class CompanyConfig:
    """Проверенная карточка работодателя на hh.ru."""

    name: str
    employer_id: int
    official_url: str | None = None
    api_names: tuple[str, ...] = ()

    @staticmethod
    def _normalize(value: str) -> str:
        """Нормализует имя для устойчивого сравнения."""
        return re.sub(r"[^a-zа-яё0-9]", "", value.casefold())

    def matches_api_name(self, api_name: str) -> bool:
        """Проверяет имя работодателя по разрешённым вариантам."""
        expected_names = self.api_names or (self.name,)
        normalized = self._normalize(api_name)
        return any(self._normalize(name) == normalized for name in expected_names)


DB_CONFIG = DatabaseConfig(
    host=os.getenv("DB_HOST", "localhost"),
    port=int(os.getenv("DB_PORT", "5432")),
    name=os.getenv("DB_NAME", "hh_vacancies_db"),
    user=os.getenv("DB_USER", "postgres"),
    password=os.getenv("DB_PASSWORD", ""),
)

HH_API_BASE_URL = "https://api.hh.ru"
REQUEST_TIMEOUT = 20
REQUEST_DELAY = 0.2
VACANCIES_PER_EMPLOYER = 20

HH_USER_AGENT = os.getenv(
    "HH_USER_AGENT",
    "hh-work/1.0 (github.com/ustinovlev039-cpu/hh_work)",
)

REQUEST_HEADERS = {
    "User-Agent": HH_USER_AGENT,
    "Accept": "application/json",
}

COMPANIES = [
    CompanyConfig("Яндекс", 1740, "https://yandex.ru/jobs", ("Яндекс",)),
    CompanyConfig("Сбер", 3529, "https://rabota.sber.ru", ("СБЕР",)),
    CompanyConfig("BI.ZONE", 2367681, "https://bi.zone", ("BI.ZONE",)),
    CompanyConfig("Т-Банк", 78638, "https://www.tbank.ru/career", ("Т-Банк",)),
    CompanyConfig(
        "Kaspersky",
        1057,
        "https://www.kaspersky.ru/about/careers",
        ("Лаборатория Касперского", "Kaspersky"),
    ),
    CompanyConfig("2ГИС", 64174, "https://career.2gis.ru", ("2ГИС",)),
    CompanyConfig("Солар", 1793216, "https://rt-solar.ru", ("Солар",)),
    CompanyConfig("Бастион", 5601500, "https://bastion-tech.ru", ("Бастион",)),
    CompanyConfig(
        "Positive Technologies",
        26624,
        "https://ptsecurity.com",
        ("Positive Technologies",),
    ),
    CompanyConfig(
        "Angara Security",
        1911403,
        "https://www.angara.ru",
        ("Angara Security",),
    ),
]
