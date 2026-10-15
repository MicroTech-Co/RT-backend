#!/usr/bin/env python
"""Django's command-line utility for administrative tasks."""
import os
import subprocess
import sys
from pathlib import Path

VENV_PYTHON = Path(__file__).resolve().parent / 'venv' / 'Scripts' / 'python.exe'


def ensure_venv():
    """Re-run this script with the project's venv Python if it isn't active."""
    if VENV_PYTHON.exists() and Path(sys.prefix).resolve() != VENV_PYTHON.parent.parent.resolve():
        try:
            result = subprocess.run([str(VENV_PYTHON), *sys.argv])
        except KeyboardInterrupt:
            result = subprocess.CompletedProcess(sys.argv, 0)
        sys.exit(result.returncode)


def main():
    """Run administrative tasks."""
    ensure_venv()
    os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'config.settings')
    try:
        from django.core.management import execute_from_command_line
    except ImportError as exc:
        raise ImportError(
            "Couldn't import Django. Are you sure it's installed and "
            "available on your PYTHONPATH environment variable? Did you "
            "forget to activate a virtual environment?"
        ) from exc
    execute_from_command_line(sys.argv)


if __name__ == '__main__':
    main()
