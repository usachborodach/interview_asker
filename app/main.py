import logging

from flask import Blueprint, render_template, jsonify, abort

from .extensions import limiter
from .deck import advance
from .questions import (
    MAIN_SECTION,
    items_hash,
    list_sections,
    section_exists,
    get_section_items,
    get_section_version,
    get_section_hash,
    get_main_items,
    get_main_version,
    count_main_questions,
)
from .ml_questions import (
    count_ml_questions,
    get_ml_version,
    load as ml_load,
)

logger = logging.getLogger(__name__)
main_bp = Blueprint('main', __name__)

# ML-справочник — «виртуальный» раздел с собственным источником вопросов
ML_SECTION = 'Drewz1312-ml'


def _section_source(section: str) -> tuple[list[dict], str, str]:
    """(вопросы, версия, ключ колоды) для раздела QANDA_DIR или ML-справочника."""
    if section == ML_SECTION:
        return ml_load(), get_ml_version(), 'ml'
    return (get_section_items(section), get_section_version(section),
            f'qanda:{section}')


def _sections_nav() -> list[dict]:
    """Разделы для переключателя в навбаре: имя + ссылка."""
    names = sorted(set(list_sections()) | {MAIN_SECTION, ML_SECTION})
    items = []
    for name in names:
        if name == MAIN_SECTION:
            url = '/'
        elif name == ML_SECTION:
            url = f'/{ML_SECTION}'
        else:
            url = f'/{name}'
        items.append({'name': name, 'url': url})
    return items


def _deck_response(result: dict):
    """Ответ эндпоинтов колоды: вопрос + позиция, чтобы фронт прятал «назад»."""
    item = result['item']
    payload = {
        'success': True,
        'question': item['question'],
        'answer': item['answer'],
        'position': result['position'],
    }
    for k in ('id', 'category'):
        if k in item:
            payload[k] = item[k]
    return jsonify(payload)


@main_bp.route('/api/random')
@limiter.limit("60 per minute")
def random_question():
    try:
        result = advance(get_main_items(), get_main_version(),
                         'qanda:main', +1)
    except Exception:
        logger.exception("Error on /api/random")
        return jsonify({
            'success': False,
            'message': 'Не удалось прочитать вопросы',
        }), 503
    if result is None:
        return jsonify({'success': False, 'message': 'Список вопросов пуст'}), 404
    return _deck_response(result)


@main_bp.route('/api/back')
@limiter.limit("60 per minute")
def back_question():
    try:
        result = advance(get_main_items(), get_main_version(),
                         'qanda:main', -1)
    except Exception:
        logger.exception("Error on /api/back")
        return jsonify({
            'success': False,
            'message': 'Не удалось прочитать вопросы',
        }), 503
    if result is None:
        return jsonify({'success': False, 'message': 'Список вопросов пуст'}), 404
    return _deck_response(result)


@main_bp.route('/api/<section>/random')
@limiter.limit("60 per minute")
def section_random(section):
    try:
        items, version, key = _section_source(section)
        result = advance(items, version, key, +1)
    except Exception:
        logger.exception("Error on /api/%s/random", section)
        return jsonify({
            'success': False,
            'message': 'Не удалось прочитать вопросы',
        }), 503
    if result is None:
        return jsonify({'success': False, 'message': 'Список вопросов пуст'}), 404
    return _deck_response(result)


@main_bp.route('/api/<section>/back')
@limiter.limit("60 per minute")
def section_back(section):
    try:
        items, version, key = _section_source(section)
        result = advance(items, version, key, -1)
    except Exception:
        logger.exception("Error on /api/%s/back", section)
        return jsonify({
            'success': False,
            'message': 'Не удалось прочитать вопросы',
        }), 503
    if result is None:
        return jsonify({'success': False, 'message': 'Список вопросов пуст'}), 404
    return _deck_response(result)


@main_bp.route('/')
def index():
    try:
        total = count_main_questions()
    except Exception:
        logger.exception("Error loading main questions")
        total = 0
    return render_template('index.html', total=total, section=None,
                           sections=_sections_nav(), active=MAIN_SECTION)


@main_bp.route('/<section>')
def section_index(section):
    if not section_exists(section):
        abort(404)
    items = get_section_items(section)
    return render_template('index.html', total=len(items), section=section,
                           sections=_sections_nav(), active=section)


# ---------- полные выгрузки вопросов ----------

@main_bp.route('/api/full-section')
@limiter.limit("30 per minute")
def full_section_main():
    try:
        items = get_main_items()
    except Exception:
        logger.exception("Error on /api/full-section")
        return jsonify({
            'success': False,
            'message': 'Не удалось прочитать вопросы',
        }), 503
    return jsonify(items)


@main_bp.route('/api/full-section/<section>')
@limiter.limit("30 per minute")
def full_section(section):
    if section != ML_SECTION and not section_exists(section):
        abort(404)
    items, _, _ = _section_source(section)
    return jsonify(items)


@main_bp.route('/api/sections')
@limiter.limit("60 per minute")
def sections_list():
    try:
        sections = [{'name': s,
                     'total': len(get_section_items(s)),
                     'hash': get_section_hash(s)}
                    for s in list_sections()]
        sections.append({'name': ML_SECTION,
                         'total': count_ml_questions(),
                         'hash': items_hash(ml_load())})
        sections.sort(key=lambda s: s['name'])
    except Exception:
        logger.exception("Error on /api/sections")
        return jsonify({
            'success': False,
            'message': 'Не удалось прочитать разделы',
        }), 503
    return jsonify({'success': True, 'sections': sections})


# ---------- ML/RAG handbook ----------

@main_bp.route('/Drewz1312-ml')
def ml_index():
    try:
        total = count_ml_questions()
    except Exception:
        logger.exception("Error loading ML handbook")
        total = 0
    return render_template('ml_index.html', total=total,
                           sections=_sections_nav(), active=ML_SECTION)


@main_bp.route('/api/ml/random')
@limiter.limit("60 per minute")
def ml_random_question():
    try:
        result = advance(ml_load(), get_ml_version(), 'ml', +1)
    except Exception:
        logger.exception("Error on /api/ml/random")
        return jsonify({
            'success': False,
            'message': 'Не удалось прочитать справочник',
        }), 503
    if result is None:
        return jsonify({
            'success': False,
            'message': 'Справочник пуст',
        }), 404
    return _deck_response(result)


@main_bp.route('/api/ml/back')
@limiter.limit("60 per minute")
def ml_back_question():
    try:
        result = advance(ml_load(), get_ml_version(), 'ml', -1)
    except Exception:
        logger.exception("Error on /api/ml/back")
        return jsonify({
            'success': False,
            'message': 'Не удалось прочитать справочник',
        }), 503
    if result is None:
        return jsonify({
            'success': False,
            'message': 'Справочник пуст',
        }), 404
    return _deck_response(result)