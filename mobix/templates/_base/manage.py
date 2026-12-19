#!/usr/bin/env python
"""Mobix's command-line utility for administrative tasks (like Django's manage.py)."""
import os
import sys


def main():
    """Run administrative tasks."""
    os.environ.setdefault("MOBIX_SETTINGS_MODULE", "{{project_name}}.settings")
    try:
        from mobix.cli import execute_from_command_line
    except ImportError as exc:
        raise ImportError(
            "Couldn't import Mobix. Are you sure it's installed and "
            "available on your PYTHONPATH environment variable? Did you "
            "forget to activate a virtual environment? (pip install mobix)"
        ) from exc
    execute_from_command_line(sys.argv)


if __name__ == "__main__":
    main()
