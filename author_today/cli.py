"""CLI проекта (логика бывшего selenium_stats.py)."""

from __future__ import annotations

import argparse
import sys
import time
from datetime import date
from pathlib import Path

from selenium.common.exceptions import TimeoutException

from author_today.domain.value_types import VALUE_TYPE_ORDER, normalize_value_types
from author_today.errors import AuthorTodayError
from author_today.pipeline.sync_reads import sync_reads, sync_reads_by_period
from config.settings import Settings


def main() -> int:
    parser = argparse.ArgumentParser(description="Статистика прочтений author.today")
    parser.add_argument(
        "url",
        nargs="?",
        help="URL страницы; если не указан — используется URL по умолчанию из config",
    )
    parser.add_argument("--book-id", type=int, help="ID книги на author.today")
    parser.add_argument(
        "--work-id",
        type=int,
        help="(устар.) то же, что --book-id",
    )
    parser.add_argument("--start", type=str, help="Начало периода YYYY-MM-DD")
    parser.add_argument("--end", type=str, help="Конец периода YYYY-MM-DD")
    parser.add_argument(
        "--wait-login",
        type=int,
        metavar="SEC",
        help="Пауза для ручного входа (перекрывает AT_WAIT_LOGIN)",
    )
    parser.add_argument("--timeout", type=int, help="Таймаут ожидания таблицы")
    parser.add_argument(
        "--headless",
        action=argparse.BooleanOptionalAction,
        default=None,
        help="Headless Chrome (по умолчанию из AT_HEADLESS, обычно включён). "
        "--no-headless — показать окно.",
    )
    parser.add_argument("--user-data-dir", help="Профиль Chrome")
    parser.add_argument("-o", "--output", type=Path, help="Сохранить CSV")
    parser.add_argument("--json", type=Path, help="Сохранить JSON")
    parser.add_argument("--no-raw", action="store_true", help="Не сохранять снимок в data/raw")
    parser.add_argument("--no-mssql", action="store_true", help="Не сохранять в MS SQL")
    parser.add_argument(
        "--value-type",
        action="append",
        choices=["hit", "time", "avgTime"],
        dest="value_types",
        metavar="TYPE",
        help=(
            "Метрика valueType в URL (hit / time / avgTime). "
            "Можно указать несколько раз. По умолчанию AT_VALUE_TYPE."
        ),
    )
    parser.add_argument(
        "--all-metrics",
        action="store_true",
        help="Загрузить hit, time и avgTime за период (отдельный проход на каждую).",
    )
    args = parser.parse_args()

    settings = Settings.from_env()
    if settings.has_auto_login():
        print("Авторизация: автоматически (AT_EMAIL / AT_PASSWORD из .env)")
    elif settings.wait_login_seconds:
        print(f"Авторизация: ручная пауза {settings.wait_login_seconds} с")
    else:
        print("Авторизация: без .env — укажите --wait-login или AT_EMAIL/AT_PASSWORD")

    if settings.has_mssql():
        print("MS SQL: сохранение включено")
    elif not args.no_mssql:
        print("MS SQL: не настроен (см. .env.example)")

    save_mssql = not args.no_mssql
    save_raw = not args.no_raw

    cli_book_id = args.book_id if args.book_id is not None else args.work_id
    if args.work_id is not None and args.book_id is None:
        print(
            "Предупреждение: --work-id устарел, используйте --book-id",
            file=sys.stderr,
        )
    if cli_book_id is not None:
        settings.book_id = cli_book_id
    if args.wait_login is not None:
        settings.wait_login_seconds = args.wait_login
    if args.timeout is not None:
        settings.page_timeout = args.timeout
    if args.headless is not None:
        settings.headless = args.headless
    if args.user_data_dir:
        settings.chrome_user_data_dir = args.user_data_dir

    print(f"Браузер: {'headless' if settings.headless else 'с окном Chrome'}")

    if args.all_metrics:
        metrics = VALUE_TYPE_ORDER
    elif args.value_types:
        metrics = normalize_value_types(args.value_types)
    else:
        metrics = normalize_value_types((settings.value_type,))

    try:
        if args.url:
            if len(metrics) > 1:
                print(
                    "Предупреждение: при явном URL используется valueType из ссылки; "
                    "--value-type / --all-metrics игнорируются для этого режима.",
                    file=sys.stderr,
                )
            table = sync_reads(
                args.url,
                settings,
                save_raw=save_raw,
                save_mssql=save_mssql,
            )
            if args.output:
                from author_today.storage.export import save_csv

                save_csv(table, args.output)
            if args.json:
                from author_today.storage.export import save_json

                save_json(
                    table,
                    args.json,
                    book_id=settings.book_id,
                    period_start=settings.default_period_start,
                    period_end=settings.default_period_end,
                )
        else:
            period_start = (
                date.fromisoformat(args.start)
                if args.start
                else settings.default_period_start
            )
            period_end = (
                date.fromisoformat(args.end)
                if args.end
                else settings.default_period_end
            )
            if save_mssql:
                from author_today.services.fetch_guard import assert_no_overlapping_reads

                assert_no_overlapping_reads(
                    settings,
                    settings.book_id,
                    period_start,
                    period_end,
                    metrics,
                )
            for metric in metrics:
                settings.value_type = metric
                print(f"Метрика valueType={metric}")
                sync_reads_by_period(
                    settings,
                    period_start,
                    period_end,
                    output_csv=args.output if len(metrics) == 1 else None,
                    output_json=args.json if len(metrics) == 1 else None,
                    save_raw=save_raw,
                    save_mssql=save_mssql,
                )
            if len(metrics) > 1 and (args.output or args.json):
                print(
                    "Предупреждение: -o/--json при нескольких метриках не пишутся "
                    "(в БД сохранены все метрики).",
                    file=sys.stderr,
                )
        return 0
    except AuthorTodayError as e:
        print(f"Ошибка: {e}", file=sys.stderr)
        if not settings.headless:
            print("Браузер: пауза 30 с для проверки...", file=sys.stderr)
            time.sleep(30)
        return 1
    except (TimeoutException, RuntimeError, NotImplementedError) as e:
        print(f"Ошибка: {e}", file=sys.stderr)
        if not settings.headless:
            print("Браузер: пауза 30 с для проверки...", file=sys.stderr)
            time.sleep(30)
        return 1


if __name__ == "__main__":
    from author_today.cli_reminders import run_with_manual_smoke_reminder

    sys.exit(run_with_manual_smoke_reminder(main))
