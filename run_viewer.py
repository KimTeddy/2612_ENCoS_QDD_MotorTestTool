"""CSV 뷰어 실행 스크립트 (분리판 ENCoSViewer.exe 의 PyInstaller 진입점 겸용).  python run_viewer.py [파일.csv]"""

import sys

from encos_gui.viewer_app import main

if __name__ == "__main__":
    sys.exit(main())
