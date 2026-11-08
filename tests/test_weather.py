"""교사 첫 화면 3D 배경 날씨(cloud/weather.py) — 기상청 호출은 가짜 응답으로만 시험한다."""
import sys
import unittest
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from cloud.weather import KST, WeatherService, base_times, choose_preset, dispatch_weather_route, latlon_to_grid, parse_grid  # noqa: E402

NOON = datetime(2026, 11, 8, 12, 50, tzinfo=KST)


def kma(items):
    return {"response": {"header": {"resultCode": "00"}, "body": {"items": {"item": items}}}}


def ncst(**values):
    return kma([{"category": k, "obsrValue": str(v)} for k, v in values.items()])


def fcst(**values):
    rows = [{"category": k, "fcstDate": "20261108", "fcstTime": "1300", "fcstValue": str(v)} for k, v in values.items()]
    rows += [{"category": "SKY", "fcstDate": "20261108", "fcstTime": "1400", "fcstValue": "4"}]  # 나중 시각은 무시
    return kma(rows)


class FakeFetch:
    def __init__(self, ncst_payload, fcst_payload):
        self.payloads = {"getUltraSrtNcst": ncst_payload, "getUltraSrtFcst": fcst_payload}
        self.urls = []

    def __call__(self, url):
        self.urls.append(url)
        for name, payload in self.payloads.items():
            if f"/{name}?" in url:
                if isinstance(payload, Exception):
                    raise payload
                return payload
        raise AssertionError(url)


class GridTest(unittest.TestCase):
    def test_known_grids(self):
        self.assertEqual(latlon_to_grid(37.5665, 126.9780), (60, 127))  # 서울
        self.assertEqual(latlon_to_grid(35.1796, 129.0756), (98, 76))   # 부산
        self.assertEqual(latlon_to_grid(33.4996, 126.5312), (53, 38))   # 제주

    def test_base_times_leave_margin(self):
        (nd, nt), (fd, ft) = base_times(NOON)
        self.assertEqual((nd, nt), ("20261108", "1200"))
        self.assertEqual((fd, ft), ("20261108", "1130"))
        (_, nt), (_, ft) = base_times(datetime(2026, 11, 8, 0, 20, tzinfo=KST))
        self.assertEqual((nt, ft), ("2300", "2330"))


class PresetTest(unittest.TestCase):
    def pick(self, n=None, f=None, **kw):
        return choose_preset(n or {}, f or {}, now=kw.pop("now", NOON), **kw)

    def test_sky(self):
        self.assertEqual(self.pick({"PTY": "0"}, {"SKY": "1"}), "sunny")
        self.assertEqual(self.pick({"PTY": "0"}, {"SKY": "3"}), "partly_cloudy")
        self.assertEqual(self.pick({"PTY": "0"}, {"SKY": "4"}), "overcast")

    def test_precipitation(self):
        self.assertEqual(self.pick({"PTY": "1", "RN1": "0.5"}), "light_rain")
        self.assertEqual(self.pick({"PTY": "5", "RN1": "강수없음"}), "light_rain")
        self.assertEqual(self.pick({"PTY": "1", "RN1": "3.0"}), "heavy_rain")
        for pty in ("2", "3", "6", "7"):
            self.assertEqual(self.pick({"PTY": pty}), "snow")
        self.assertEqual(self.pick({"PTY": "1", "RN1": "8"}, {"LGT": "2"}), "thunderstorm")

    def test_fog_and_rainbow(self):
        self.assertEqual(self.pick({"PTY": "0", "REH": "97"}, {"SKY": "4"}), "fog")
        rained = NOON.timestamp() - 30 * 60
        self.assertEqual(self.pick({"PTY": "0"}, {"SKY": "1"}, last_rain_at=rained), "rainbow")
        self.assertEqual(self.pick({"PTY": "0"}, {"SKY": "1"}, last_rain_at=NOON.timestamp() - 3 * 3600), "sunny")
        night = datetime(2026, 11, 8, 21, 0, tzinfo=KST)
        self.assertEqual(self.pick({"PTY": "0"}, {"SKY": "1"}, now=night, last_rain_at=night.timestamp() - 60), "sunny")


class ServiceTest(unittest.TestCase):
    def test_without_key_reports_unavailable_and_never_calls(self):
        fetch = FakeFetch(ncst(), fcst())
        service = WeatherService(auth_key="", fetch=fetch, clock=NOON.timestamp)
        self.assertEqual(service.current(), {"preset": None, "source": "unavailable"})
        self.assertEqual(fetch.urls, [])

    def test_result_cached_and_key_not_returned(self):
        fetch = FakeFetch(ncst(PTY=0, RN1="강수없음", REH=50, WSD="10.2"), fcst(SKY=3, LGT=0))
        service = WeatherService(auth_key="test-key", fetch=fetch, clock=NOON.timestamp)
        result = service.current()
        self.assertEqual(result["preset"], "partly_cloudy")
        self.assertTrue(result["strong_wind"])
        self.assertEqual(result["source"], "kma")
        self.assertNotIn("test-key", repr(result))
        self.assertIn("nx=60", fetch.urls[0])
        self.assertIn("base_time=1200", fetch.urls[0])
        service.current()
        self.assertEqual(len(fetch.urls), 2)  # 30분 안에는 다시 묻지 않음

    def test_failure_is_quiet_and_retried_later(self):
        now = [NOON.timestamp()]
        fetch = FakeFetch(OSError("down"), fcst())
        service = WeatherService(auth_key="test-key", fetch=fetch, clock=lambda: now[0])
        self.assertEqual(service.current(), {"preset": None, "source": "unavailable"})
        service.current()
        self.assertEqual(len(fetch.urls), 1)
        now[0] += 6 * 60
        service.current()
        self.assertEqual(len(fetch.urls), 2)

    def test_error_result_code(self):
        bad = {"response": {"header": {"resultCode": "30", "resultMsg": "SERVICE_KEY_IS_NOT_REGISTERED_ERROR"}}}
        service = WeatherService(auth_key="test-key", fetch=FakeFetch(bad, fcst()), clock=NOON.timestamp)
        self.assertIsNone(service.current()["preset"])

    def test_rainbow_after_rain_stops(self):
        now = [NOON.timestamp()]
        fetch = FakeFetch(ncst(PTY=1, RN1="1.0"), fcst(SKY=4))
        service = WeatherService(auth_key="test-key", fetch=fetch, clock=lambda: now[0])
        self.assertEqual(service.current()["preset"], "light_rain")
        now[0] += 31 * 60
        fetch.payloads = {"getUltraSrtNcst": ncst(PTY=0), "getUltraSrtFcst": fcst(SKY=1)}
        self.assertEqual(service.current()["preset"], "rainbow")

    def test_from_env_location(self):
        service = WeatherService.from_env({"THINKGROW_KMA_AUTH_KEY": "", "THINKGROW_WEATHER_LAT": "35.1796",
                                           "THINKGROW_WEATHER_LON": "129.0756"})
        self.assertEqual(service.grid, (98, 76))
        self.assertEqual(WeatherService.from_env({"THINKGROW_WEATHER_LAT": "x"}).grid, (60, 127))


class RouteTest(unittest.TestCase):
    class Handler:
        def __init__(self, command="GET"):
            self.command, self.sent, self.errors = command, None, []

        def cookie_value(self):
            return "cookie"

        def send_json(self, code, body):
            self.sent = (code, body)

        def identity_error(self, error):
            self.errors.append(error)

    class Identity:
        def __init__(self, ok=True):
            self.ok = ok

        def session(self, cookie):
            if not self.ok:
                raise PermissionError("login")
            return {"role": "teacher"}

    def test_route(self):
        handler = self.Handler()
        service = WeatherService(auth_key="", fetch=FakeFetch(ncst(), fcst()))
        self.assertTrue(dispatch_weather_route(handler, "/api/essay/weather", identity_provider=lambda: self.Identity(), service_provider=lambda: service))
        self.assertEqual(handler.sent, (200, {"preset": None, "source": "unavailable"}))

    def test_route_requires_login_and_get(self):
        handler = self.Handler()
        self.assertTrue(dispatch_weather_route(handler, "/api/essay/weather", identity_provider=lambda: self.Identity(False), service_provider=lambda: None))
        self.assertIsNone(handler.sent)
        self.assertEqual(len(handler.errors), 1)
        self.assertFalse(dispatch_weather_route(self.Handler("POST"), "/api/essay/weather", identity_provider=None))
        self.assertFalse(dispatch_weather_route(self.Handler(), "/api/essay/other", identity_provider=None))

    def test_parse_grid(self):
        self.assertEqual(parse_grid("nx=53&ny=38"), (53, 38))
        for bad in ("", "nx=53", "nx=a&ny=1", "nx=0&ny=38", "nx=150&ny=38", "nx=53&ny=254"):
            self.assertIsNone(parse_grid(bad), bad)

    def test_route_passes_chosen_grid(self):
        seen = []

        class Service:
            def current(self, grid=None):
                seen.append(grid)
                return {"preset": "sunny", "source": "kma"}

        for path, grid in (("/api/essay/weather?nx=53&ny=38", (53, 38)), ("/api/essay/weather?nx=999&ny=1", None)):
            handler = self.Handler()
            handler.path = path
            self.assertTrue(dispatch_weather_route(handler, "/api/essay/weather", identity_provider=lambda: self.Identity(), service_provider=Service))
        self.assertEqual(seen, [(53, 38), None])


if __name__ == "__main__":
    unittest.main()
