"""그래프 공통 스타일 (한글 폰트 + 저장 위치)"""

from datetime import datetime
from pathlib import Path

import matplotlib

matplotlib.use("Agg")  # 창 없이 파일로만 저장
import matplotlib.pyplot as plt  # noqa: E402

REPO_ROOT = Path(__file__).resolve().parent.parent
SCREENSHOT_DIR = REPO_ROOT / "Docs" / "screenshots"
OUTPUT_DIR = Path(__file__).resolve().parent / "output"

COLOR_A = "#2a6fdb"   # 1회차
COLOR_B = "#f08a24"   # 2회차
COLOR_GRID = "#d9d9d9"


def _korean_font() -> str:
    from matplotlib import font_manager
    installed = {f.name for f in font_manager.fontManager.ttflist}
    for name in ("Malgun Gothic", "AppleGothic", "NanumGothic"):
        if name in installed:
            return name
    return "DejaVu Sans"


def setup():
    plt.rcParams.update({
        "font.family": _korean_font(),
        "axes.unicode_minus": False,
        "mathtext.fontset": "dejavusans",   # 로그축 10^-3 같은 지수 표기는 DejaVu로 (한글 폰트엔 위첨자 마이너스가 없음)
        "axes.grid": True,
        "grid.color": COLOR_GRID,
        "grid.linewidth": 0.6,
        "axes.spines.top": False,
        "axes.spines.right": False,
        "figure.dpi": 110,
    })


def save(fig, name: str) -> Path:
    SCREENSHOT_DIR.mkdir(parents=True, exist_ok=True)
    path = SCREENSHOT_DIR / f"{datetime.now():%Y%m%d}_{name}.png"
    fig.savefig(path, bbox_inches="tight")
    plt.close(fig)
    return path
