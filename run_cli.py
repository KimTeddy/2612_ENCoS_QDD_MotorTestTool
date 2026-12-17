"""CLI 실행 스크립트 (PyInstaller 진입점 겸용).  python run_cli.py --help"""

import sys

from tools.cli import main

if __name__ == "__main__":
    sys.exit(main())
