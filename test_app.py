import json
import threading
import unittest
from urllib.request import Request, urlopen
from urllib.error import HTTPError
from app import make_server
from routing import Router, load_data


class RoutingTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = load_data()
        cls.router = Router(cls.data)

    def test_all_1230_routes(self):
        targets = {(b['track'], b['train_name']) for b in self.data['boarding']}
        count = 0
        for source in self.data['boarding']:
            for track, train in targets:
                route = self.router.route(source['node_id'], track, train)
                self.assertIsNotNone(route)
                self.assertEqual(route['nodes'][0]['node_id'], source['node_id'])
                self.assertTrue(any(b['node_id'] == route['nodes'][-1]['node_id'] and b['track'] == track and b['train_name'] == train for b in self.data['boarding']))
                self.assertAlmostEqual(route['distance'], sum(float(l['distance']) for l in route['links']))
                steps = self.router.steps(route)
                self.assertEqual([l['link_id'] for s in steps for l in s['links']], [l['link_id'] for l in route['links']])
                self.assertAlmostEqual(sum(s['distance'] for s in steps), route['distance'])
                self.assertIn(train, steps[-1]['title'])
                for s in steps:
                    if s['kind'] == 'walk':
                        self.assertTrue(all(n['floor'] == s['floor'] for n in s['nodes']))
                for l in route['links']:
                    self.assertEqual(l['direction'], '1')
                    self.assertNotIn('要確認', self.router.audit.get(l['link_id'], {}).get('判定', ''))
                count += 1
        self.assertEqual(count, 1230)

    def test_invalid_and_unreachable(self):
        with self.assertRaises(ValueError):
            self.router.route('missing', '7', 'unknown')
        with self.assertRaises(ValueError):
            self.router.route('1191', '7', 'unknown')
        router = Router({**self.data, 'links': []})
        train = next(b['train_name'] for b in self.data['boarding'] if b['track'] == '7')
        self.assertIsNone(router.route('1191', '7', train))

    def test_turn_and_floor(self):
        def n(x, y, floor='1'):
            return dict(lon=str(139.711 + x/90367.11294740994), lat=str(35.73-y/111320), floor=floor)
        route = dict(nodes=[n(0, 0), n(0, -10), n(10, -10), n(10, -10, '2')],
                     links=[dict(link_id='test', distance='10') for _ in range(3)], track='7', trainName='テスト')
        steps = self.router.steps(route)
        self.assertTrue(any(s['title'] == '右に曲がって進む' for s in steps))
        self.assertTrue(any(s['kind'] == 'vertical' and s['toFloor'] == '2' for s in steps))


class ServerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = make_server(0)
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()
        cls.url = f'http://127.0.0.1:{cls.server.server_port}'

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join()

    def test_pages_and_api(self):
        for path in ['/', '/data.js', '/ui.js', '/display.js']:
            with urlopen(self.url + path) as r:
                self.assertEqual(r.status, 200)
                self.assertTrue(r.read())
        data = load_data()
        train = next(b['train_name'] for b in data['boarding'] if b['track'] == '7')
        req = Request(self.url + '/api/route', json.dumps(dict(source='1191', track='7', trainName=train)).encode(), {'Content-Type': 'application/json'})
        with urlopen(req) as r:
            result = json.load(r)
        self.assertEqual(result['steps'][-1]['kind'], 'arrival')
        self.assertEqual(result['route']['trainName'], train)

    def test_bad_request_and_file_boundary(self):
        for path, payload, status in [('/api/route', b'{}', 400), ('/api/route', b'bad', 400), ('/routing.py', None, 404), ('/../app.py', None, 404)]:
            with self.assertRaises(HTTPError) as e:
                urlopen(Request(self.url + path, payload))
            self.assertEqual(e.exception.code, status)


if __name__ == '__main__':
    unittest.main(verbosity=2)
