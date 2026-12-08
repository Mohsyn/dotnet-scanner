"""Entry point: python run_app.py (also the PyInstaller target)."""

from dotnet_scanner.main import main

if __name__ == "__main__":
    raise SystemExit(main())
