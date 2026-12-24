"""분리판 ENCoSMotor.exe 의 PyInstaller 진입점: 뷰어 탭 없이, [뷰어로 열기] 는 옆의 ENCoSViewer.exe 를 실행."""

import sys

from encos_gui.app import main

if __name__ == "__main__":
    sys.exit(main(viewer="external"))
