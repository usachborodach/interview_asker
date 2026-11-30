"""Вопросы из локальной директории markdown-файлов.

Структура QANDA_DIR: по поддиректории на раздел, в ней по файлу на вопрос:

    qanda/
      base/
        acid.md
        inode.md
      kubernetes/
        pod.md
        ...

Формат одного файла: первая строка — заголовок с вопросом, остальное — ответ:

    # Аббревиатура ACID, как расшифровывается?
    - ключевые свойства транзакции
    - ...

Если заголовка в файле нет, вопросом служит имя файла без расширения.
Раздел «main» (корневые `/`, `/api/random`, `/api/full-section`) — это MAIN_SECTION.
"""
import hashlib
import logging
import random
import re
from pathlib import Path

from flask import current_app

logger = logging.getLogger(__name__)

_SECTION_RE = re.compile(r'^[A-Za-z0-9_-]+$')

# Раздел, который питает корневые эндпоинты
MAIN_SECTION = 'kubernetes'
_HEADER_RE = re.compile(r'^#\s+(.+?)\s*$')

# Кеш на процесс: путь -> (mtime, size, item)
_cache: dict[str, tuple[float, int, dict]] = {}

# Кеш на процесс: раздел -> (version, hash)
_hash_cache: dict[str, tuple[str, str]] = {}


def _qanda_dir() -> Path:
    return Path(current_app.config['QANDA_DIR'])


def _section_dir(section: str) -> Path:
    return _qanda_dir() / section


def _valid_section(section: str) -> bool:
    return bool(section) and bool(_SECTION_RE.match(section))


def _question_from_stem(stem: str) -> str:
    return stem.replace('-', ' ').replace('_', ' ')


def _parse_content(content: str, stem: str) -> dict:
    """Один файл — один вопрос: заголовок `#` в первой строке, ответ — остальное."""
    lines = content.split('\n')
    question = _question_from_stem(stem)
    answer = content
    for i, line in enumerate(lines):
        stripped = line.strip()
        if not stripped:
            continue
        m = _HEADER_RE.match(stripped)
        if m:
            question = m.group(1)
            answer = '\n'.join(lines[i + 1:])
        break  # смотрим только первую непустую строку, «#» в коде — часть ответа
    return {'question': question, 'answer': answer.strip()}


def _load_file(path: Path, section: str) -> dict | None:
    try:
        st = path.stat()
    except OSError:
        logger.warning("Cannot stat %s", path)
        return None

    key = str(path)
    cached = _cache.get(key)
    if cached and cached[0] == st.st_mtime and cached[1] == st.st_size:
        return cached[2]

    try:
        content = path.read_text(encoding='utf-8')
    except (OSError, UnicodeDecodeError):
        logger.exception("Cannot read %s", path)
        return None

    item = _parse_content(content, path.stem)
    item['id'] = path.stem
    item['category'] = section
    _cache[key] = (st.st_mtime, st.st_size, item)
    return item


def _section_files(section: str) -> list[Path]:
    d = _section_dir(section)
    if not d.is_dir():
        return []
    return sorted(p for p in d.glob('*.md') if p.is_file())


def _section_items(section: str) -> list[dict]:
    items = []
    for path in _section_files(section):
        item = _load_file(path, section)
        if item is not None:
            items.append(item)
    return items


def items_hash(items: list[dict]) -> str:
    """Детерминированный SHA-256 от содержимого списка вопросов.

    Считается от нормализованных полей (id, category, question, answer),
    а не от сырых байт файлов — не зависит от перезаездов/переустановок.
    Клиенты (например, android-приложение) сравнивают хэш со сохранённым,
    чтобы понять, нужно ли обновлять раздел.
    """
    h = hashlib.sha256()
    for item in items:
        for key in ('id', 'category', 'question', 'answer'):
            h.update(str(item.get(key, '')).encode('utf-8'))
            h.update(b'\0')
        h.update(b'\0\0')
    return h.hexdigest()


def get_section_hash(section: str) -> str:
    """Хэш раздела; кеш до изменения любого файла раздела."""
    version = get_section_version(section)
    cached = _hash_cache.get(section)
    if cached and cached[0] == version:
        return cached[1]
    digest = items_hash(_section_items(section))
    _hash_cache[section] = (version, digest)
    return digest


def _version_of(files: list[Path]) -> str:
    """Версия набора файлов; меняется при любом изменении состава или содержимого."""
    if not files:
        return ''
    parts = []
    for p in files:
        try:
            st = p.stat()
        except OSError:
            continue
        parts.append(f'{p.name}:{st.st_mtime_ns}:{st.st_size}')
    return '|'.join(parts)


def list_sections() -> list[str]:
    d = _qanda_dir()
    if not d.exists():
        logger.warning("QANDA_DIR not found: %s", d)
        return []
    return sorted(p.name for p in d.iterdir()
                  if p.is_dir() and any(p.glob('*.md')))


def section_exists(section: str) -> bool:
    if not _valid_section(section):
        return False
    return bool(_section_files(section))


def get_section_items(section: str) -> list[dict]:
    if not _valid_section(section):
        return []
    return _section_items(section)


def get_main_items() -> list[dict]:
    """«Основная колода» корневых эндпоинтов."""
    return _section_items(MAIN_SECTION)


def get_section_version(section: str) -> str:
    """Версия раздела; меняется при изменении любого файла раздела."""
    return _version_of(_section_files(section))


def get_main_version() -> str:
    """Версия основной колоды."""
    return get_section_version(MAIN_SECTION)


def count_main_questions() -> int:
    return len(get_main_items())


def get_random_section_question(section: str) -> dict | None:
    items = get_section_items(section)
    if not items:
        return None
    return random.choice(items)


def get_random_main_question() -> dict | None:
    return get_random_section_question(MAIN_SECTION)
