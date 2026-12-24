"""GUI 영어 번역 사전 등록 (import 하면 encos.i18n 에 등록됨).

- left.py : 왼쪽 칸 (상태, 제어, 안전, 연결 바, 이벤트 로그)
- tabs.py : 조회/설정, 통신 진단 탭
- main.py : 메인 창, 그래프, 데이터 기록, 컨트롤러, 앱
- viewer.py : CSV 뷰어 (데이터 보기 탭, ENCoSViewer)
"""

from encos.i18n import register

from . import left, main, tabs, viewer

for _m in (left, tabs, main, viewer):
    register("en", _m.EN)
