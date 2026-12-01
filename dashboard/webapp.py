"""Минимальный HTTP-каркас админки поверх stdlib (без внешних зависимостей).

`App` — таблица маршрутов (метод+regex пути → хендлер) + раздача статики SPA из
`dashboard/static/` + JSON-хелперы + проверка токена для write/control-эндпоинтов.
Один `App` обслуживает оба режима:

- read-only (отдельный `python -m dashboard`): `runner is None`, доступны только read;
- full (встроен в процесс тестера): `runner` задан → доступны и control/config.

Хендлеры регистрируются в модулях `api_*` через `App.route(...)`. Каркас ничего не
знает о предметной области — только маршрутизация, статика, JSON и токен.
"""

from __future__ import annotations

import gzip
import json
import os
import posixpath
import re
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlsplit, parse_qs

_STATIC_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "static")

# Тип контента по расширению для раздачи собранного Vite-бандла.
_MIME = {
    ".html": "text/html; charset=utf-8", ".js": "text/javascript; charset=utf-8",
    ".mjs": "text/javascript; charset=utf-8", ".css": "text/css; charset=utf-8",
    ".json": "application/json; charset=utf-8", ".map": "application/json; charset=utf-8",
    ".svg": "image/svg+xml", ".png": "image/png", ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg", ".gif": "image/gif", ".ico": "image/x-icon",
    ".webp": "image/webp", ".woff": "font/woff", ".woff2": "font/woff2",
    ".ttf": "font/ttf", ".txt": "text/plain; charset=utf-8",
}


class HttpError(Exception):
    """Хендлер бросает это, чтобы вернуть код ошибки с JSON-телом {error: ...}."""

    def __init__(self, status: int, message: str, extra: dict | None = None):
        super().__init__(message)
        self.status = status
        self.message = message
        self.extra = extra or {}              # машиночитаемые поля рядом с error


class Request:
    """Разобранный запрос, который получает хендлер."""

    def __init__(self, method: str, path: str, query: dict, headers, body: bytes):
        self.method = method
        self.path = path                 # путь без query
        self.query = query               # {ключ: [значения]}
        self.headers = headers
        self.body = body

    def q(self, key: str, default=None):
        vals = self.query.get(key)
        return vals[0] if vals else default

    def json(self):
        if not self.body:
            return {}
        try:
            return json.loads(self.body.decode("utf-8"))
        except (ValueError, UnicodeDecodeError) as exc:
            raise HttpError(400, f"невалидный JSON в теле: {exc}") from exc

    def token(self) -> str:
        # Authorization: Bearer — так токен передают MCP-клиенты.
        auth = self.headers.get("Authorization") or ""
        if auth[:7].lower() == "bearer ":
            return auth[7:].strip()
        return self.headers.get("X-Admin-Token", "") or ""


class Response:
    """Ответ хендлера. Хендлер может вернуть Response, либо dict/list (→ JSON 200)."""

    def __init__(self, status: int, ctype: str, body: bytes, headers: dict | None = None):
        self.status = status
        self.ctype = ctype
        self.body = body
        self.headers = headers or {}

    @classmethod
    def json(cls, data, status: int = 200) -> "Response":
        body = json.dumps(data, ensure_ascii=False).encode("utf-8")
        return cls(status, "application/json; charset=utf-8", body)

    @classmethod
    def text(cls, text: str, status: int = 200,
             ctype: str = "text/plain; charset=utf-8") -> "Response":
        return cls(status, ctype, text.encode("utf-8"))


class _Route:
    __slots__ = ("method", "regex", "fn", "needs_token")

    def __init__(self, method: str, pattern: str, fn, needs_token: bool):
        self.method = method.upper()
        # {name} в пути → именованная группа (без слэшей).
        rx = re.sub(r"\{(\w+)\.\.\.\}", r"(?P<\1>.+)", pattern)
        rx = re.sub(r"\{(\w+)\}", r"(?P<\1>[^/]+)", rx)
        self.regex = re.compile("^" + rx + "$")
        self.fn = fn
        self.needs_token = needs_token


class App:
    """Композиция маршрутов + статика. Строится в `server.build_app`."""

    def __init__(self, cfg, *, runner=None, interval: int = 10,
                 token: str = "", read_open: bool = True,
                 static_dir: str = _STATIC_DIR):
        self.cfg = cfg
        self.runner = runner            # None = read-only режим
        self.interval = interval
        self.token = token or ""
        self.read_open = read_open
        self.static_dir = static_dir
        self._routes: list[_Route] = []

    # --- Регистрация маршрутов ---------------------------------------------

    def route(self, method: str, pattern: str, needs_token: bool = False):
        """Декоратор: app.route('GET', '/api/rating')(fn)."""
        def deco(fn):
            self._routes.append(_Route(method, pattern, fn, needs_token))
            return fn
        return deco

    # --- Диспетчеризация ----------------------------------------------------

    def handle(self, method: str, raw_path: str, headers, body: bytes) -> Response:
        split = urlsplit(raw_path)
        path = split.path
        allowed = []
        for route in self._routes:
            m = route.regex.match(path)
            if not m:
                continue
            allowed.append(route.method)
            if route.method != method:
                continue
            req = Request(method, path, parse_qs(split.query), headers, body)
            try:
                if route.needs_token:
                    self._check_token(req)
                result = route.fn(self, req, **m.groupdict())
            except HttpError as exc:
                return Response.json({"error": exc.message, **exc.extra}, status=exc.status)
            if isinstance(result, Response):
                return result
            return Response.json(result)          # dict/list → JSON 200
        if allowed:
            resp = Response.json({"error": "method not allowed"}, status=405)
            resp.headers["Allow"] = ", ".join(dict.fromkeys(allowed))
            return resp
        # Не API — пробуем статику / SPA-фолбэк (только на GET).
        if method == "GET" and not path.startswith("/api/"):
            return self._serve_static(path)
        return Response.json({"error": "not found"}, status=404)

    def _check_token(self, req: Request) -> None:
        if not self.token:
            raise HttpError(403, "admin token не настроен — write/control отключены")
        if req.token() != self.token:
            raise HttpError(401, "неверный или отсутствующий X-Admin-Token")

    # --- Статика / SPA ------------------------------------------------------

    def _serve_static(self, path: str) -> Response:
        index = os.path.join(self.static_dir, "index.html")
        has_spa = os.path.isfile(index)
        if path in ("/", "/index.html"):
            if has_spa:
                return self._file(index)
            return Response.text("nodes-tester: SPA ещё не собрана (web/ → npm run build)",
                                 status=200, ctype="text/html; charset=utf-8")
        # Обычный файл из static/. Оба вида разделителей нормализуем, затем
        # проверяем итоговый canonical path: одной строковой проверки `..` на Windows
        # недостаточно (`\\` там является разделителем каталогов).
        rel = posixpath.normpath(path.lstrip("/").replace("\\", "/"))
        root = os.path.realpath(self.static_dir)
        full = os.path.realpath(os.path.join(root, rel.replace("/", os.sep)))
        try:
            inside = os.path.commonpath((root, full)) == root
        except ValueError:                       # разные диски/тома на Windows
            inside = False
        if rel.startswith("..") or not inside:
            return Response.json({"error": "not found"}, status=404)
        if os.path.isfile(full):
            return self._file(full)
        # SPA client-side routing: только URL без расширения получают index.html.
        # Иначе отсутствующий JS/CSS нельзя маскировать HTML-ответом с HTTP 200.
        if has_spa and not os.path.splitext(rel)[1]:
            return self._file(index)
        return Response.json({"error": "not found"}, status=404)

    def _file(self, full: str) -> Response:
        ext = os.path.splitext(full)[1].lower()
        ctype = _MIME.get(ext, "application/octet-stream")
        try:
            with open(full, "rb") as fh:
                return Response(200, ctype, fh.read())
        except OSError:
            return Response.json({"error": "not found"}, status=404)


# --- HTTP-сервер поверх App ------------------------------------------------


def _accepts_gzip(header: str) -> bool:
    for item in header.split(","):
        parts = [p.strip().lower() for p in item.split(";")]
        if parts[0] != "gzip":
            continue
        q = 1.0
        for param in parts[1:]:
            if param.startswith("q="):
                try:
                    q = float(param[2:])
                except ValueError:
                    return False
        return q > 0
    return False


def _compressible(ctype: str) -> bool:
    mime = ctype.split(";", 1)[0].strip().lower()
    return mime.startswith(("application/json", "text/")) or mime == "image/svg+xml"


class _Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    timeout = 60                                    # простаивающий keep-alive не держит поток вечно

    def _dispatch(self, method: str) -> None:
        try:
            length = int(self.headers.get("Content-Length") or 0)
            if length < 0 or length > 2 * 1024 * 1024:
                raise ValueError("Content-Length вне допустимого диапазона")
            body = self.rfile.read(length) if length > 0 else b""
            resp = self.server.app.handle(method, self.path, self.headers, body)
        except ValueError as exc:
            resp = Response.json({"error": f"bad request: {exc}"}, status=400)
        except Exception as exc:                    # noqa: BLE001 — не роняем сервер
            resp = Response.json({"error": f"internal: {exc}"}, status=500)
        out = resp.body
        headers = dict(resp.headers)
        if (method != "HEAD" and len(out) >= 1024
                and "content-encoding" not in {k.lower() for k in headers}
                and _compressible(resp.ctype)
                and _accepts_gzip(self.headers.get("Accept-Encoding") or "")):
            out = gzip.compress(out, compresslevel=5)
            headers["Content-Encoding"] = "gzip"
            vary = headers.get("Vary", "")
            headers["Vary"] = f"{vary}, Accept-Encoding" if vary else "Accept-Encoding"
        try:
            self.send_response(resp.status)
            self.send_header("Content-Type", resp.ctype)
            self.send_header("Content-Length", str(len(out)))
            self.send_header("Cache-Control", "no-store")
            for name, value in headers.items():
                self.send_header(name, value)
            self.end_headers()
            if method != "HEAD":
                self.wfile.write(out)
        except (BrokenPipeError, ConnectionResetError):
            self.close_connection = True            # клиент ушёл раньше ответа

    def do_GET(self):
        self._dispatch("GET")

    def do_POST(self):
        self._dispatch("POST")

    def do_PUT(self):
        self._dispatch("PUT")

    def do_DELETE(self):
        self._dispatch("DELETE")

    def log_message(self, *a):
        pass                                        # без шумного access-лога


class _Server(ThreadingHTTPServer):
    def handle_error(self, request, client_address):
        # Браузер сбрасывает простаивающее keep-alive соединение — это не ошибка.
        if isinstance(sys.exc_info()[1], (BrokenPipeError, ConnectionResetError)):
            return
        super().handle_error(request, client_address)


def make_server(app: App, host: str, port: int) -> ThreadingHTTPServer:
    httpd = _Server((host, port), _Handler)
    httpd.app = app
    return httpd


def serve_forever(app: App, host: str, port: int) -> None:
    httpd = make_server(app, host, port)
    print(f"Дашборд: http://{host}:{port}/  (обновление {app.interval}s, Ctrl+C для остановки)")
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\nОстановлено.")
    finally:
        httpd.server_close()
