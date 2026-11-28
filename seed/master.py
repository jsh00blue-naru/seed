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
