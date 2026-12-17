"""GUI 실행 스크립트 (PyInstaller 진입점 겸용).  python run_gui.py [--sim]"""

import sys

from encos_gui.app import main

if __name__ == "__main__":
    sys.exit(main())
