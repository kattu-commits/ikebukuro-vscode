"""Run: python3 app.py (Python 3.9+, no pip packages required)."""
import argparse
import json
import threading
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlsplit
from routing import ROOT, Router, load_data


def make_server(port=8765):
    data = load_data()
    router = Router(data)

    class Handler(BaseHTTPRequestHandler):
        def send(self, code, body, content_type='application/json; charset=utf-8'):
            payload = body if isinstance(body, bytes) else json.dumps(body, ensure_ascii=False).encode('utf-8')
            self.send_response(code)
            self.send_header('Content-Type', content_type)
            self.send_header('Content-Length', str(len(payload)))
            self.send_header('Cache-Control', 'no-store')
            self.send_header('X-Content-Type-Options', 'nosniff')
            self.end_headers()
            self.wfile.write(payload)

        def do_GET(self):
            path = urlsplit(self.path).path
            if path == '/data.js':
                payload = ('const DATA=' + json.dumps(data, ensure_ascii=False) + ';').encode('utf-8')
                return self.send(200, payload, 'text/javascript; charset=utf-8')
            files = {'/': ('index.html', 'text/html'), '/ui.js': ('ui.js', 'text/javascript'),
                     '/display.js': ('display.js', 'text/javascript')}
            if path not in files:
                return self.send(404, {'error': 'ページがありません。'})
            name, mime = files[path]
            self.send(200, (ROOT / 'web' / name).read_bytes(), mime + '; charset=utf-8')

        def do_POST(self):
            if self.path != '/api/route':
                return self.send(404, {'error': 'APIがありません。'})
            origin = self.headers.get('Origin')
            if origin and origin != f'http://127.0.0.1:{self.server.server_port}':
                return self.send(403, {'error': 'この画面から検索してください。'})
            try:
                length = int(self.headers.get('Content-Length', '0'))
                if not 0 < length <= 8192:
                    raise ValueError('リクエストのサイズが不正です。')
                request = json.loads(self.rfile.read(length))
                if not isinstance(request, dict):
                    raise ValueError('検索条件が不正です。')
                values = [request.get(k) for k in ['source', 'track', 'trainName']]
                if not all(isinstance(v, str) and v for v in values):
                    raise ValueError('出発位置と到着条件を指定してください。')
                route = router.route(*values)
                if route is None:
                    return self.send(404, {'error': 'この条件では経路が見つかりません。'})
                self.send(200, {'route': route, 'steps': router.steps(route)})
            except (ValueError, TypeError, UnicodeError) as e:
                self.send(400, {'error': str(e)})

    return ThreadingHTTPServer(('127.0.0.1', port), Handler)


def main():
    parser = argparse.ArgumentParser(description='池袋駅 全路線乗換ナビ')
    parser.add_argument('--port', type=int, default=8765)
    parser.add_argument('--no-browser', action='store_true')
    args = parser.parse_args()
    try:
        server = make_server(args.port)
    except OSError as e:
        parser.exit(1, f'起動できません: {e}\n別のポートを指定してください: python3 app.py --port 8766\n')
    url = f'http://127.0.0.1:{server.server_port}'
    print(f'池袋駅 乗換ナビ: {url}\n終了するには Ctrl+C', flush=True)
    if not args.no_browser:
        threading.Timer(0.5, webbrowser.open, args=(url,)).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == '__main__':
    main()
