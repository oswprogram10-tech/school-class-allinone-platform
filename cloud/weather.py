"""교사 첫 화면 3D 들판의 날씨: 기상청 API허브 동네예보를 서버가 받아 캐시한다.

- 4.1 초단기실황조회 getUltraSrtNcst: 강수형태(PTY)·1시간 강수량(RN1)·습도(REH)·풍속(WSD)
- 4.2 초단기예보조회 getUltraSrtFcst: 하늘상태(SKY)·낙뢰(LGT)
  주소: https://apihub.kma.go.kr/api/typ02/openApi/VilageFcstInfoService_2.0/<기능>?...&authKey=...
- 인증키는 서버 비밀값 THINKGROW_KMA_AUTH_KEY 로만 받는다(저장소·브라우저에 두지 않음, 응답·로그에 넣지 않음).
- 위치: 교사가 화면에서 고른 격자(?nx=&ny=, 5km 격자 번호만 받고 정확한 위·경도는 받지 않음).
  고르지 않았으면 THINKGROW_WEATHER_LAT / THINKGROW_WEATHER_LON (없으면 서울시청). 위·경도 → 5km 격자 변환은
  기상청 동네예보 활용가이드에 공개된 람베르트 정각원추도법(LCC) 변환식.
- 같은 격자는 30분 캐시, 실패는 5분 동안 다시 묻지 않는다. 키가 없거나 실패하면 preset=None 을 돌려주고
  브라우저는 시각만 반영한다.
- 고르는 규칙은 docs/design/login-leaf-transition-plan.md 3-3 표.
"""
from __future__ import annotations

import json
import math
import os
import threading
import time
from datetime import datetime, timedelta, timezone
from urllib.error import URLError
from urllib.parse import parse_qs, urlencode, urlsplit
from urllib.request import Request, urlopen

KST = timezone(timedelta(hours=9))
API_BASE = "https://apihub.kma.go.kr/api/typ02/openApi/VilageFcstInfoService_2.0/"
DEFAULT_LAT, DEFAULT_LON = 37.5665, 126.9780  # 서울시청 → 격자 (60, 127)
CACHE_SECONDS = 30 * 60
FAILURE_SECONDS = 5 * 60
REQUEST_TIMEOUT = 4.0
RAINBOW_WINDOW = 2 * 60 * 60
STRONG_WIND = 9.0  # m/s
GRID_X, GRID_Y = (1, 149), (1, 253)  # 동네예보 격자 범위
MAX_CACHED_GRIDS = 512
PRESETS = ("sunny", "partly_cloudy", "overcast", "light_rain", "heavy_rain",
           "thunderstorm", "fog", "windy", "snow", "rainbow")


def latlon_to_grid(lat: float, lon: float) -> tuple[int, int]:
    """위·경도 → 동네예보 격자 번호(nx, ny). 기상청 공개 변환식."""
    re_, grid = 6371.00877, 5.0
    slat1, slat2, olon, olat, xo, yo = 30.0, 60.0, 126.0, 38.0, 43, 136
    rad = math.pi / 180.0
    re = re_ / grid
    s1, s2, ol, oa = slat1 * rad, slat2 * rad, olon * rad, olat * rad
    sn = math.log(math.cos(s1) / math.cos(s2)) / math.log(math.tan(math.pi * 0.25 + s2 * 0.5) / math.tan(math.pi * 0.25 + s1 * 0.5))
    sf = math.tan(math.pi * 0.25 + s1 * 0.5) ** sn * math.cos(s1) / sn
    ro = re * sf / math.tan(math.pi * 0.25 + oa * 0.5) ** sn
    ra = re * sf / math.tan(math.pi * 0.25 + lat * rad * 0.5) ** sn
    theta = lon * rad - ol
    if theta > math.pi:
        theta -= 2.0 * math.pi
    if theta < -math.pi:
        theta += 2.0 * math.pi
    theta *= sn
    return int(math.floor(ra * math.sin(theta) + xo + 0.5)), int(math.floor(ro - ra * math.cos(theta) + yo + 0.5))


def base_times(now: datetime) -> tuple[tuple[str, str], tuple[str, str]]:
    """(실황 base_date, base_time), (초단기예보 base_date, base_time). 발표 직후 자료가 늦게 올라오는 것을 감안해 여유를 둔다."""
    now = now.astimezone(KST)
    ncst = (now - timedelta(minutes=40)).replace(minute=0, second=0, microsecond=0)
    fcst = now - timedelta(minutes=45)
    fcst = fcst.replace(minute=30 if fcst.minute >= 30 else 0, second=0, microsecond=0)
    if fcst.minute == 0:
        fcst = (fcst - timedelta(hours=1)).replace(minute=30)
    return (ncst.strftime("%Y%m%d"), ncst.strftime("%H%M")), (fcst.strftime("%Y%m%d"), fcst.strftime("%H%M"))


def _number(value) -> float:
    try:
        return float(str(value).replace("mm", "").strip())
    except (TypeError, ValueError):
        return 0.0  # "강수없음", "1mm 미만" 등은 0 으로 본다 (1mm 미만은 약한 비 판정에 영향 없음)


def choose_preset(ncst: dict, fcst: dict, *, now: datetime, last_rain_at: float | None = None) -> str:
    """기상청 값 → 3D 장면 날씨 이름. ncst: 실황 {category: value}, fcst: 가장 가까운 초단기예보 {category: value}."""
    pty = int(_number(ncst.get("PTY", fcst.get("PTY", 0))))
    rn1 = _number(ncst.get("RN1", 0))
    reh = _number(ncst.get("REH", 0))
    sky = int(_number(fcst.get("SKY", 1))) or 1
    lgt = _number(fcst.get("LGT", 0))
    if lgt > 0:
        return "thunderstorm"
    if pty in (2, 3, 6, 7):
        return "snow"
    if pty in (1, 4, 5):
        return "heavy_rain" if rn1 >= 3 else "light_rain"
    if reh >= 95 and sky == 4:
        return "fog"
    local = now.astimezone(KST)
    daytime = 7 <= local.hour < 18
    if last_rain_at is not None and daytime and sky in (1, 3) and now.timestamp() - last_rain_at <= RAINBOW_WINDOW:
        return "rainbow"
    return {1: "sunny", 3: "partly_cloudy", 4: "overcast"}.get(sky, "partly_cloudy")


def _items(payload: dict) -> list[dict]:
    response = payload.get("response") or {}
    if str((response.get("header") or {}).get("resultCode", "")) != "00":
        raise ValueError("기상청 응답 오류")
    items = ((response.get("body") or {}).get("items") or {}).get("item") or []
    return items if isinstance(items, list) else [items]


def _default_fetch(url: str) -> dict:
    request = Request(url, headers={"Accept": "application/json", "User-Agent": "ThinkGrow-weather/1"})
    with urlopen(request, timeout=REQUEST_TIMEOUT) as response:  # noqa: S310 - 고정된 기상청 주소만 사용
        return json.loads(response.read().decode("utf-8"))


class WeatherService:
    def __init__(self, *, auth_key: str = "", lat: float = DEFAULT_LAT, lon: float = DEFAULT_LON,
                 fetch=None, clock=time.time):
        self.auth_key = (auth_key or "").strip()
        self.grid = latlon_to_grid(lat, lon)
        self.fetch = fetch or _default_fetch
        self.clock = clock
        self._lock = threading.Lock()
        self._cache: dict[tuple[int, int], tuple[float, dict]] = {}
        self._last_rain: dict[tuple[int, int], float] = {}

    @classmethod
    def from_env(cls, env=None) -> "WeatherService":
        env = os.environ if env is None else env

        def coord(name, default):
            try:
                return float(env.get(name, "") or default)
            except ValueError:
                return default
        return cls(auth_key=env.get("THINKGROW_KMA_AUTH_KEY", ""),
                   lat=coord("THINKGROW_WEATHER_LAT", DEFAULT_LAT), lon=coord("THINKGROW_WEATHER_LON", DEFAULT_LON))

    def _call(self, operation: str, base: tuple[str, str], grid: tuple[int, int]) -> list[dict]:
        nx, ny = grid
        query = urlencode({"pageNo": 1, "numOfRows": 1000, "dataType": "JSON", "base_date": base[0],
                           "base_time": base[1], "nx": nx, "ny": ny, "authKey": self.auth_key})
        return _items(self.fetch(API_BASE + operation + "?" + query))

    def current(self, grid: tuple[int, int] | None = None) -> dict:
        """{preset, wind_level, strong_wind, observed_at, source}. 실패해도 예외 대신 preset=None.
        grid: 교사가 고른 격자 (없으면 서버 기본 위치)."""
        if not self.auth_key:
            return {"preset": None, "source": "unavailable"}
        key = grid or self.grid
        now_ts = self.clock()
        with self._lock:
            cached = self._cache.get(key)
            if cached and now_ts < cached[0]:
                return dict(cached[1])
        now = datetime.fromtimestamp(now_ts, KST)
        try:
            ncst_base, fcst_base = base_times(now)
            ncst = {i.get("category"): i.get("obsrValue") for i in self._call("getUltraSrtNcst", ncst_base, key)}
            fcst_items = self._call("getUltraSrtFcst", fcst_base, key)
            first = min((f"{i.get('fcstDate')}{i.get('fcstTime')}" for i in fcst_items), default="")
            fcst = {i.get("category"): i.get("fcstValue") for i in fcst_items if f"{i.get('fcstDate')}{i.get('fcstTime')}" == first}
            pty = int(_number(ncst.get("PTY", 0)))
            with self._lock:
                if pty:
                    self._last_rain[key] = now_ts
                last_rain = self._last_rain.get(key)
            wsd = _number(ncst.get("WSD", 0))
            result = {"preset": choose_preset(ncst, fcst, now=now, last_rain_at=None if pty else last_rain),
                      "wind_level": round(min(1.0, wsd / 14.0), 2), "strong_wind": wsd >= STRONG_WIND,
                      "observed_at": f"{ncst_base[0]}{ncst_base[1]}", "source": "kma"}
            ttl = CACHE_SECONDS
        except (URLError, OSError, ValueError, TypeError, KeyError):
            # 키·주소·내용은 응답이나 로그에 남기지 않는다
            result, ttl = {"preset": None, "source": "unavailable"}, FAILURE_SECONDS
        with self._lock:
            if len(self._cache) >= MAX_CACHED_GRIDS and key not in self._cache:
                # 여러 위치가 쌓이면 지난 것을 비운다 (전국 격자는 3만 개가 넘는다)
                self._cache = {k: v for k, v in self._cache.items() if v[0] > now_ts}
                if len(self._cache) >= MAX_CACHED_GRIDS:
                    self._cache.clear()
            self._cache[key] = (now_ts + ttl, result)
        return dict(result)


_service_lock = threading.Lock()
_service: WeatherService | None = None


def default_service() -> WeatherService:
    global _service
    with _service_lock:
        if _service is None:
            _service = WeatherService.from_env()
        return _service


def parse_grid(query: str) -> tuple[int, int] | None:
    """?nx=60&ny=127 → (60, 127). 없거나 범위를 벗어나면 None(서버 기본 위치)."""
    values = parse_qs(query or "")
    try:
        nx, ny = int(values["nx"][0]), int(values["ny"][0])
    except (KeyError, IndexError, ValueError):
        return None
    if GRID_X[0] <= nx <= GRID_X[1] and GRID_Y[0] <= ny <= GRID_Y[1]:
        return nx, ny
    return None


def dispatch_weather_route(handler, path, *, identity_provider, service_provider=default_service) -> bool:
    """GET /api/essay/weather[?nx=&ny=] (로그인한 사용자만). 날씨 이름과 바람 세기만 돌려준다."""
    if path != "/api/essay/weather" or handler.command != "GET":
        return False
    try:
        identity_provider().session(handler.cookie_value())
        grid = parse_grid(urlsplit(getattr(handler, "path", "") or "").query)
        handler.send_json(200, service_provider().current(grid))
    except Exception as error:  # 로그인 오류 등은 기존 형식으로
        handler.identity_error(error)
    return True


__all__ = ["PRESETS", "WeatherService", "base_times", "choose_preset", "dispatch_weather_route", "latlon_to_grid", "parse_grid"]
