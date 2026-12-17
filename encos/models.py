"""ENCoS 모터 모델 정의.

힘-위치 혼합(PVT) 프로토콜 범위는 매뉴얼 V1.19 Table 9-1
("EC Series Force-Position Hybrid Control Protocol Scope 2026.2.27") 기준.

주의: 이 값은 공장 출하 기본값이며, 모터마다 설정이 바뀌어 있을 수 있다
(예: 2025-01-15 이전 출하품은 KD 범위가 0~5 일 수 있음).
연결 후 `Motor.sync_limits()` 로 모터에 실제 설정된 범위를 읽어 쓰는 것을 권장한다.
"""

from __future__ import annotations

from dataclasses import dataclass, replace


@dataclass(frozen=True)
class PVTLimits:
    """힘-위치 혼합 프로토콜의 스케일링 범위 (Type1 피드백 디코딩에도 사용)."""

    kp_min: float = 0.0
    kp_max: float = 500.0
    kd_min: float = 0.0
    kd_max: float = 5.0
    pos_min: float = -12.5  # rad
    pos_max: float = 12.5  # rad
    spd_min: float = -18.0  # rad/s
    spd_max: float = 18.0  # rad/s
    tor_min: float = -30.0  # Nm
    tor_max: float = 30.0  # Nm
    cur_min: float = -30.0  # A
    cur_max: float = 30.0  # A

    def with_(self, **kw) -> "PVTLimits":
        return replace(self, **kw)

    def diff(self, other: "PVTLimits", tol: float = 1e-6) -> list[str]:
        """두 범위의 차이를 사람이 읽을 수 있는 문자열 목록으로 반환."""
        out = []
        for name in self.__dataclass_fields__:
            a, b = getattr(self, name), getattr(other, name)
            if abs(a - b) > tol:
                out.append(f"{name}: {a:g} -> {b:g}")
        return out


@dataclass(frozen=True)
class MotorModel:
    name: str
    limits: PVTLimits
    kt: float  # 토크 상수 Nm/A (출력축 기준)
    series: str = ""
    rated_torque_nm: float | None = None
    peak_torque_nm: float | None = None
    max_speed_rpm: float | None = None  # 출력축 최대 속도
    rotor_inertia: float | None = None  # kg*mm^2 (Table 9-1)
    has_brake: bool = False


def _pl(kd_max: float, tor: float, cur: float) -> PVTLimits:
    return PVTLimits(kd_max=kd_max, tor_min=-tor, tor_max=tor, cur_min=-cur, cur_max=cur)


# --- Table 9-1 -------------------------------------------------------------
# (name, series, kd_max, tor, cur, kt, inertia)
_TABLE_9_1 = [
    ("EC-A2806-P2-36", "Planetary", 5, 12, 10, 1.35, 4.26),
    ("EC-A4310-P2-36", "Planetary", 5, 30, 30, 1.4, 19),
    ("EC-A4315-P2-36", "Planetary", 5, 70, 30, 2.8, 25),
    ("EC-A6408-P2-25", "Planetary", 5, 60, 60, 2.35, 62),
    ("EC-A6416-P2-25", "Planetary", 5, 120, 60, 2.74, 104),
    ("EC-A8112-P1-18", "Planetary", 5, 90, 60, 2.1, 149),
    ("EC-A8116-P1-18", "Planetary", 5, 150, 70, 2.35, 189),
    ("EC-A10020-P1-12/6", "Planetary", 50, 150, 70, 2.5, 485),
    ("EC-A13720-P1-11.4", "Planetary", 50, 400, 220, 2.5, 1514),
    ("EC-A13715-P1-12.67", "Planetary", 50, 320, 220, 2.5, 1237),
    ("EC-A4310-P2-36H", "Planetary Hollow", 5, 30, 30, 1.4, 18),
    ("EC-A6408-P2-16H", "Planetary Hollow", 5, 45, 30, 2.15, 62.581),
    ("EC-A6408-P2-30.25H", "Planetary Hollow", 5, 60, 60, 2.45, 63),
    ("EC-A6416-P2-30.25H", "Planetary Hollow", 5, 120, 60, 2.65, 102.678),
    ("EC-A8112-P1-18H", "Planetary Hollow", 5, 90, 60, 2.1, 98),
    ("EC-A8116-P1-18H", "Planetary Hollow", 5, 130, 70, 2.35, 197),
    ("EC-A10020-P2-24", "Planetary Hollow", 50, 300, 140, 2.6, 477),
    ("EC-A3814-H14-107", "Harmonic", 5, 60, 20, 4.2, 3),
    ("EC-A5013-H17-100", "Harmonic", 5, 90, 30, 5.9, 10),
    ("EC-A6013-H20-100", "Harmonic", 5, 130, 35, 5.6, 24),
]

MODELS: dict[str, MotorModel] = {}
for _name, _series, _kd, _tor, _cur, _kt, _inertia in _TABLE_9_1:
    MODELS[_name] = MotorModel(
        name=_name,
        series=_series,
        limits=_pl(_kd, _tor, _cur),
        kt=_kt,
        peak_torque_nm=float(_tor),
        rotor_inertia=_inertia,
    )

# 대상 모터: 판매처 사양(정격 48V, 정격 110Nm, 피크 320Nm, 최대 ~135rpm, 듀얼 엔코더, 브레이크 없음)
EC_A13715_P1_12_67 = replace(
    MODELS["EC-A13715-P1-12.67"],
    rated_torque_nm=110.0,
    peak_torque_nm=320.0,
    max_speed_rpm=135.0,
    has_brake=False,
)
MODELS[EC_A13715_P1_12_67.name] = EC_A13715_P1_12_67

DEFAULT_MODEL = EC_A13715_P1_12_67


def get_model(name: str) -> MotorModel:
    return MODELS[name]
