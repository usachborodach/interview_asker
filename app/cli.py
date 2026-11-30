import click
from flask import Flask

from .questions import (
    count_main_questions,
    list_sections,
    get_section_items,
    get_random_main_question,
    get_random_section_question,
)


def register_cli(app: Flask) -> None:
    @app.cli.command('list-sections')
    def list_sections_cli():
        """Перечислить разделы (поддиректории QANDA_DIR) с числом вопросов."""
        for s in list_sections():
            click.echo(f"  {s}: {len(get_section_items(s))} вопросов")

    @app.cli.command('count-questions')
    @click.argument('section', default='')
    def count_questions_cli(section: str):
        """Сколько вопросов в разделе SECTION (пусто — все разделы)."""
        if section:
            click.echo(f"{section}: {len(get_section_items(section))} вопросов")
        else:
            click.echo(f"всего: {count_main_questions()} вопросов")

    @app.cli.command('show-random')
    @click.argument('section', default='')
    def show_random(section: str):
        """Случайный вопрос из SECTION (по умолчанию — из всех разделов)."""
        if section:
            item = get_random_section_question(section)
        else:
            item = get_random_main_question()
        if item is None:
            click.echo("Вопросы не найдены")
            return
        click.echo(f"Q: {item['question']}")
        click.echo(f"A: {item['answer'][:500]}")