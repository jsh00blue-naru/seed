"""메리츠 종목정보 파일(.mst) 읽기."""
from dataclasses import dataclass


@dataclass
class KrItem:
    code: str
    name: str
    kind: str  # ST 주식, EF ETF 등
    market: str  # KOSPI / KOSDAQ


def parse_kr(raw: bytes, market: str):
    """고정폭(cp949): 코드 0:9, ISIN 9:21, 이름 21:61, 구분 80:82."""
    out = []
    for line in raw.split(b"\n"):
        line = line.rstrip(b"\r")
        if len(line) < 82:
            continue
        out.append(KrItem(line[0:9].decode("ascii", "replace").strip(),
                          line[21:61].decode("cp949", "replace").strip(),
                          line[80:82].decode("ascii", "replace"), market))
    return out


@dataclass
class UsItem:
    exch: str  # OQ/NY/AX/...
    symbol: str
    name: str
    is_etf: bool
    leverage: str


def parse_overseas(raw: bytes):
    """` 구분: 거래소, 심볼, 한글명, 영문명, ETF여부, 벤더코드, 업종, 운용사, 레버리지."""
    out = []
    for line in raw.decode("cp949", "replace").splitlines():
        f = line.split("`")
        if len(f) < 5:
            continue
        out.append(UsItem(f[0], f[1], f[3], f[4] == "1", f[8] if len(f) > 8 else ""))
    return out


def kr_rows(raw: bytes):
    """국내 종목정보 한 줄을 알려진 칸 + 원본 줄 전체로. 뜻을 모르는 뒤쪽 칸도 원본 줄에 그대로 남는다."""
    out = []
    for line in raw.split(b"\n"):
        line = line.rstrip(b"\r")
        if len(line) < 82:
            continue
        g = lambda a, b: line[a:b].decode("cp949", "replace").strip()  # noqa: E731
        out.append({"종목코드": g(0, 9), "ISIN": g(9, 21), "종목명": g(21, 61), "업종코드1": g(62, 68),
                    "업종코드2": g(68, 74), "업종코드3": g(74, 80), "종류코드": g(80, 82),
                    "원본줄": line.decode("cp949", "replace")})
    return out


US_COLS = ["거래소", "심볼", "한글명", "영문명", "ETF여부", "거래소벤더코드", "업종", "운용사", "레버리지"]


def us_rows(raw: bytes):
    """해외 종목정보(` 구분) 모든 칸. 알려진 9칸 뒤에 더 있으면 추가칸N 으로."""
    out = []
    for line in raw.decode("cp949", "replace").splitlines():
        f = line.split("`")
        if len(f) < 5:
            continue
        rec = {}
        for i, v in enumerate(f):
            rec[US_COLS[i] if i < len(US_COLS) else f"추가칸{i + 1}"] = v.strip()
        out.append(rec)
    return out
