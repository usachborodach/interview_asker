import os
from pathlib import Path

os.environ.setdefault('SECRET_KEY', 'test')

import pytest


BASE_ACID = """\
# Аббревиатура ACID, как расшифровывается?
- atomicity
- consistency
"""

BASE_INODE = """\
# Что такое inode?
- Inode — структура метаданных файла.
"""

# Файл без заголовка — вопросом должно стать имя файла
K8S_KEEPALIVED = """\
Keepalived — это ПО для высокой доступности и балансировки.
"""

K8S_POD = """\
# Что такое pod?
- Pod — минимальная единица планирования.

```bash
# комментарий в коде не должен считаться вопросом
kubectl get pods
```
"""

ML_HANDBOOK = """\
# 🚀 Ultimate Handbook

Intro text (должен быть проигнорирован).

---

### [RAG] 1. Что такое RAG?
RAG — Retrieval-Augmented Generation.

### [Python] 2. Что такое GIL?
GIL — Global Interpreter Lock.

---

### [ML] 3. Что такое Bias-Variance?
Компромисс между смещением и дисперсией.
"""


def _write_qanda(tmp_path: Path) -> str:
    base = tmp_path / 'base'
    k8s = tmp_path / 'kubernetes'
    base.mkdir()
    k8s.mkdir()
    (base / 'acid.md').write_text(BASE_ACID, encoding='utf-8')
    (base / 'inode.md').write_text(BASE_INODE, encoding='utf-8')
    (k8s / 'keepalived.md').write_text(K8S_KEEPALIVED, encoding='utf-8')
    (k8s / 'pod.md').write_text(K8S_POD, encoding='utf-8')
    return str(tmp_path)


@pytest.fixture
def app(tmp_path):
    from app import create_app
    a = create_app()
    a.config['QANDA_DIR'] = _write_qanda(tmp_path)
    a.config['ML_HANDBOOK_PATH'] = str(tmp_path / 'handbook.md')
    (tmp_path / 'handbook.md').write_text(ML_HANDBOOK, encoding='utf-8')
    return a


@pytest.fixture
def client(app):
    return app.test_client()


# ---------- основная колода (main = раздел MAIN_SECTION) ----------

def test_index_renders(client):
    resp = client.get('/')
    assert resp.status_code == 200
    assert b'interview_asker' in resp.data
    assert b'\xd0\x92\xd1\x81\xd0\xb5\xd0\xb3\xd0\xbe' in resp.data  # "Всего"


def test_qanda_returns_only_main_section(client):
    resp = client.get('/qanda')
    assert resp.status_code == 200
    data = resp.get_json()
    assert isinstance(data, list)
    assert len(data) == 2
    qs = {item['question'] for item in data}
    assert {'Что такое pod?', 'keepalived'} == qs
    for item in data:
        assert set(item.keys()) == {'question', 'answer', 'id', 'category'}
        assert item['category'] == 'kubernetes'


def test_random_main_returns_question_and_answer(client):
    for _ in range(10):
        resp = client.get('/api/random')
        assert resp.status_code == 200
        data = resp.get_json()
        assert data['success'] is True
        assert data['question']
        assert data['answer']


def test_file_without_header_uses_stem():
    from app.questions import _parse_content

    item = _parse_content("Keepalived — это ПО.\n", 'keepalived')
    assert item['question'] == 'keepalived'
    assert item['answer'] == 'Keepalived — это ПО.'


def test_code_block_header_is_not_a_question():
    from app.questions import _parse_content

    item = _parse_content(K8S_POD, 'pod')
    assert item['question'] == 'Что такое pod?'
    assert 'kubectl get pods' in item['answer']


# ---------- колода ----------

def test_deck_no_repeats_until_wrapped(client):
    # В основной колоде (kubernetes) 2 вопроса: за круг должны выдать оба
    seen = {client.get('/api/random').get_json()['question'] for _ in range(2)}
    assert len(seen) == 2
    # третий — уже новый круг перемешанной колоды
    third = client.get('/api/random').get_json()
    assert third['position'] == 0


def test_deck_back_returns_previous_question(client):
    first = client.get('/api/random').get_json()
    assert first['position'] == 0
    second = client.get('/api/random').get_json()
    assert second['position'] == 1
    assert second['question'] != first['question']

    back = client.get('/api/back').get_json()
    assert back['question'] == first['question']
    assert back['position'] == 0

    # «назад» на первом вопросе остаётся на нём же
    back2 = client.get('/api/back').get_json()
    assert back2['question'] == first['question']
    assert back2['position'] == 0


def test_deck_rebuilt_when_file_changes(client, tmp_path):
    first = client.get('/api/random').get_json()
    assert first['position'] == 0
    client.get('/api/random')  # углубляемся в колоду

    # Новый файл в основном разделе — колода пересобирается, прогресс сбрасывается
    (tmp_path / 'kubernetes' / 'tcp.md').write_text(
        "# Что такое TCP?\n- Transport Control Protocol.\n", encoding='utf-8',
    )
    resp = client.get('/api/random').get_json()
    assert resp['position'] == 0


def test_deck_back_returns_answer_and_extras(client):
    client.get('/api/random')
    back = client.get('/api/back')
    assert back.status_code == 200
    data = back.get_json()
    assert data['success'] is True
    assert data['question']
    assert data['answer']


def test_missing_section_back_returns_404(client):
    resp = client.get('/api/nonexistent/back')
    assert resp.status_code == 404
    assert resp.get_json()['success'] is False


# ---------- qanda sections ----------

def test_section_index_renders(client):
    resp = client.get('/base')
    assert resp.status_code == 200
    assert b'/ base' in resp.data


def test_missing_section_returns_404(client):
    resp = client.get('/nonexistent')
    assert resp.status_code == 404


def test_qanda_section(client):
    resp = client.get('/qanda/base')
    assert resp.status_code == 200
    data = resp.get_json()
    assert len(data) == 2
    assert {item['id'] for item in data} == {'acid', 'inode'}
    assert all(item['category'] == 'base' for item in data)


def test_random_section(client):
    for _ in range(10):
        resp = client.get('/api/base/random')
        assert resp.status_code == 200
        data = resp.get_json()
        assert data['success'] is True
        assert data['category'] == 'base'


def test_random_missing_section_returns_404(client):
    resp = client.get('/api/nonexistent/random')
    assert resp.status_code == 404
    assert resp.get_json()['success'] is False


def test_qanda_missing_section_returns_404(client):
    resp = client.get('/qanda/nonexistent')
    assert resp.status_code == 404


def test_qanda_ml_section(client):
    resp = client.get('/qanda/Drewz1312-ml')
    assert resp.status_code == 200
    data = resp.get_json()
    assert len(data) == 3
    assert {item['category'] for item in data} == {'RAG', 'Python', 'ML'}


def test_sections_list(client):
    resp = client.get('/api/sections')
    assert resp.status_code == 200
    data = resp.get_json()
    assert data['success'] is True
    assert len(data['sections']) == 3
    by_name = {s['name']: s for s in data['sections']}
    assert by_name['base']['total'] == 2
    assert by_name['kubernetes']['total'] == 2
    assert by_name['Drewz1312-ml']['total'] == 3
    for s in data['sections']:
        assert len(s['hash']) == 64
        assert all(c in '0123456789abcdef' for c in s['hash'])
    # хэши разных разделов различаются
    assert len({s['hash'] for s in data['sections']}) == 3


def test_sections_hash_is_stable_and_tracks_changes(client, tmp_path):
    def hashes():
        return {s['name']: s['hash']
                for s in client.get('/api/sections').get_json()['sections']}

    first = hashes()
    assert hashes() == first  # стабильно между запросами

    # правка файла раздела меняет только его хэш
    (tmp_path / 'base' / 'new.md').write_text(
        "# Новый вопрос\n- ответ\n", encoding='utf-8',
    )
    second = hashes()
    assert second['base'] != first['base']
    assert second['kubernetes'] == first['kubernetes']
    assert second['Drewz1312-ml'] == first['Drewz1312-ml']


def test_ml_available_as_api_section(client):
    resp = client.get('/api/Drewz1312-ml/random')
    assert resp.status_code == 200
    data = resp.get_json()
    assert data['success'] is True
    assert data['category'] in ('RAG', 'Python', 'ML')

    # одна колода с /api/ml/random: «назад» возвращает предыдущий вопрос
    first = data['question']
    second = client.get('/api/ml/random').get_json()
    assert second['question'] != first
    back = client.get('/api/Drewz1312-ml/back').get_json()
    assert back['question'] == first
    assert back['position'] == 0


def test_section_name_is_sanitized(client):
    # попытка выйти за пределы директории — должна отбиться 404
    resp = client.get('/qanda/..%2Fetc%2Fpasswd')
    assert resp.status_code == 404


# ---------- переключатель разделов ----------

def _nav_buttons(resp) -> str:
    html = resp.data.decode('utf-8')
    start = html.index('aria-label="Разделы"')
    end = html.index('</div>', start)
    return html[start:end]


def test_sections_nav_on_index(client):
    # на главной выбран kubernetes, остальные — обычные ссылки
    nav = _nav_buttons(client.get('/'))
    assert 'href="/base"' in nav
    assert 'href="/Drewz1312-ml"' in nav
    assert nav.count('btn-outline-primary') == 1
    assert 'btn-outline-primary">\n        kubernetes' in nav


def test_sections_nav_active_on_section(client):
    nav = _nav_buttons(client.get('/base'))
    assert nav.count('btn-outline-primary') == 1
    assert 'btn-outline-primary">\n        base' in nav


def test_sections_nav_on_ml_page(client):
    nav = _nav_buttons(client.get('/Drewz1312-ml'))
    assert nav.count('btn-outline-primary') == 1
    assert 'btn-outline-primary">\n        Drewz1312-ml' in nav


# ---------- ML handbook ----------

def test_ml_parser_ignores_preamble_and_strips_separators():
    from app.ml_questions import _parse

    items = _parse(ML_HANDBOOK)
    assert len(items) == 3
    assert items[0]['category'] == 'RAG'
    assert items[0]['question'] == 'Что такое RAG?'
    assert 'Retrieval-Augmented' in items[0]['answer']
    assert items[2]['category'] == 'ML'
    assert not items[2]['answer'].rstrip().endswith('---')


def test_ml_index_renders(client):
    resp = client.get('/Drewz1312-ml')
    assert resp.status_code == 200
    assert b'ML/RAG' in resp.data


def test_ml_random_endpoint(client):
    categories = set()
    for _ in range(20):
        resp = client.get('/api/ml/random')
        assert resp.status_code == 200
        data = resp.get_json()
        assert data['success'] is True
        assert data['question']
        assert data['answer']
        assert data['category'] in ('RAG', 'Python', 'ML')
        categories.add(data['category'])
    assert len(categories) >= 2


def test_ml_deck_back_returns_previous(client):
    first = client.get('/api/ml/random').get_json()
    assert first['position'] == 0
    second = client.get('/api/ml/random').get_json()
    assert second['question'] != first['question']

    back = client.get('/api/ml/back').get_json()
    assert back['question'] == first['question']
    assert back['category'] == first['category']
    assert back['position'] == 0
