"""Терминальный интерфейс анализа."""
import argparse
import sys

from .analysis import InputError, report


def main():
    parser = argparse.ArgumentParser(description="Анализ Excel-книги НКТ без обучения модели")
    parser.add_argument("file", nargs="?", default="Материалы /NKT case.xlsx", help="путь к Excel-файлу")
    args = parser.parse_args()
    try:
        print(report(args.file))
    except (InputError, OSError) as exc:
        print(f"Ошибка входных данных: {exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
