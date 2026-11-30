"""Support python -m airboard, including Windows multiprocessing spawn."""

import multiprocessing

if __name__ == "__main__":
    multiprocessing.freeze_support()

    from airboard.main import main

    raise SystemExit(main())
