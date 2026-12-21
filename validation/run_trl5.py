"""Compatibility wrapper. Prefer `python -m validation.run_maturity5`."""

from validation.run_maturity5 import main

if __name__ == "__main__":
    raise SystemExit(main())
