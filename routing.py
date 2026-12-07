"""池袋駅: CSV読込、最短経路探索、行動ステップ生成。標準ライブラリのみ。"""
import csv
import heapq
import math
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def load_data(root=ROOT / 'data-source'):
    def rows(name, delimiter=','):
        with (root / name).open(encoding='utf-8-sig', newline='') as f:
            return list(csv.DictReader(f, delimiter=delimiter))
    data = dict(nodes=rows('data/node.csv'), links=rows('data/link.csv'),
                boarding=rows('data/boarding_position_updated.csv'),
                audit=rows('池袋駅_階層間接続検証.tsv', '\t'))
    data['backgrounds'] = {f: (root / f'ikebukuro-python/data/floor-{name}.svg').read_text(encoding='utf-8')
                           for f, name in [('-1', 'B1'), ('1', '1'), ('2', '2')]}
    return data


def xy(n):
    return (float(n['lon']) - 139.711) * 90367.11294740994, -(float(n['lat']) - 35.73) * 111320


def floor_name(f):
    return {'-1': '地下1階', '1': '1階', '2': '2階'}.get(f, f + '階')


class Router:
    def __init__(self, data):
        self.data = data
        self.nodes = {n['node_id']: n for n in data['nodes']}
        self.audit = {a['リンクID']: a for a in data['audit']}
        self.graph = {n: [] for n in self.nodes}
        self.targets = {}
        for b in data['boarding']:
            if b['node_id'] not in self.nodes:
                raise ValueError('号車対応に未登録ノードがあります。')
            self.targets.setdefault((b['track'], b['train_name']), set()).add(b['node_id'])
        for link in data['links']:
            a, b, w = link['start_id'], link['end_id'], float(link['distance'])
            if a not in self.nodes or b not in self.nodes or not math.isfinite(w) or w < 0:
                raise ValueError('リンクデータに不整合があります。')
            if link['direction'] != '1' or '要確認' in self.audit.get(link['link_id'], {}).get('判定', ''):
                continue
            self.graph[a].append((b, w, link))
            self.graph[b].append((a, w, link))

    def route(self, source, track, train_name):
        if source not in self.nodes:
            raise ValueError('出発位置が登録されていません。')
        targets = self.targets.get((track, train_name), set())
        if not targets:
            raise ValueError('到着の路線・番線が登録されていません。')
        best, previous, queue = {source: 0}, {}, [(0, source)]
        while queue:
            distance, node = heapq.heappop(queue)
            if distance != best[node]:
                continue
            if node in targets:
                path, links = [node], []
                while path[-1] != source:
                    parent, link = previous[path[-1]]
                    links.append(link)
                    path.append(parent)
                return dict(nodes=[self.nodes[n] for n in reversed(path)],
                            links=links[::-1], distance=distance, track=track, trainName=train_name)
            for other, weight, link in self.graph[node]:
                value = distance + weight
                if value < best.get(other, math.inf):
                    best[other] = value
                    previous[other] = (node, link)
                    heapq.heappush(queue, (value, other))
        return None

    def steps(self, route):
        steps, walk = [], None
        for i, link in enumerate(route['links']):
            a, b = route['nodes'][i:i + 2]
            if a['floor'] != b['floor']:
                if walk:
                    steps.append(walk)
                    walk = None
                kind = self.audit.get(link['link_id'], {}).get('種類', '階層間通路')
                verb = ('を上る' if int(b['floor']) > int(a['floor']) else 'を下りる') if kind == '階段' else 'で移動'
                steps.append(dict(kind='vertical', title=kind + verb,
                                  detail=f"{floor_name(a['floor'])} → {floor_name(b['floor'])}",
                                  floor=a['floor'], toFloor=b['floor'], distance=float(link['distance']),
                                  nodes=[a, b], links=[link]))
                continue
            turn = None
            if i and route['nodes'][i - 1]['floor'] == a['floor']:
                p, q, r = xy(route['nodes'][i - 1]), xy(a), xy(b)
                u, v = (q[0] - p[0], q[1] - p[1]), (r[0] - q[0], r[1] - q[1])
                angle = math.degrees(math.atan2(u[0] * v[1] - u[1] * v[0], u[0] * v[0] + u[1] * v[1]))
                if abs(angle) > 50:
                    turn = '折り返して進む' if abs(angle) > 150 else '右に曲がって進む' if angle > 0 else '左に曲がって進む'
            if turn and walk:
                steps.append(walk)
                walk = None
            if walk is None:
                walk = dict(kind='walk', title=turn or '経路に沿って進む', detail='地図の強調された区間を確認',
                            floor=a['floor'], distance=0, nodes=[a], links=[])
            walk['distance'] += float(link['distance'])
            walk['nodes'].append(b)
            walk['links'].append(link)
        if walk:
            steps.append(walk)
        for a, b in zip(steps, steps[1:]):
            if a['kind'] == 'walk' and b['kind'] == 'vertical':
                label = b['title']
                for suffix in ['を上る', 'を下りる', 'で移動']:
                    label = label.replace(suffix, '')
                a['detail'] = label + 'の入口まで'
                if a['title'] == '経路に沿って進む':
                    a['title'] = a['detail'] + '進む'
        steps.append(dict(kind='arrival', title=route['trainName'] + 'のホームに到着',
                          detail=f"{route['track']}番線側と行先表示を確認してください。登録点が同じでも番線の反対側へ移動が必要な場合があります。",
                          floor=route['nodes'][-1]['floor'], distance=0, nodes=[route['nodes'][-1]], links=[]))
        return steps
