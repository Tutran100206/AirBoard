"""Support python -m airboard, including Windows multiprocessing spawn."""

from airboard.main import main

if __name__ == "__main__":
    raise SystemExit(main())
