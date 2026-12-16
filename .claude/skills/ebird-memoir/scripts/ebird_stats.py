#!/usr/bin/env python3
"""從 eBird「下載我的資料」的 CSV（MyEBirdData.csv，中文欄位）整理出回憶錄網頁需要的統計。

用法：
  python3 -I ebird_stats.py MyEBirdData.csv --ids S416367891 S416391319 ...   > stats.json
  python3 -I ebird_stats.py MyEBirdData.csv --from 2026-12-11 --to 2026-12-14 > stats.json
  可加 --habitats habitats.json（{"地點名稱": "棲地類別", ...}）算各棲地鳥種數與獨有種數。

鳥種計算規則（2026-12 宜蘭這趟和使用者確認過）：
  * 以學名前兩個字（屬＋種）合併亞種與族群，例如「東方黃鶺鴒(黃眉)」併入「東方黃鶺鴒」。
  * 「寒林豆雁/凍原豆雁」這類二選一的紀錄算 1 種；但若其中任一種另有確定紀錄，就不另計。
  * sp.（只到屬）、家禽（Domestic type）、雜交個體不計入鳥種數，隻數仍會加總。
  * 隻數寫 X（有看到但沒數）時以 0 計，並列在 warnings。
"""
import argparse, csv, html, json, sys
from collections import OrderedDict, defaultdict
from datetime import datetime

WEEK = '一二三四五六日'
TYPE = {'eBird - Traveling Count': '移動紀錄', 'eBird - Stationary Count': '定點紀錄',
        'eBird - Casual Observation': '隨機紀錄'}


def taxon(sci):
    """回傳 (類型, 鍵)。類型：species / slash / other。"""
    base = sci.split('[')[0].split('(')[0].strip()
    w = base.split()
    if len(w) < 2 or w[1] == 'sp.' or ' x ' in f' {base} ' or 'Domestic' in sci:
        return 'other', sci
    if '/' in w[1]:
        return 'slash', base
    return 'species', f'{w[0]} {w[1]}'


def num(v):
    v = (v or '').strip()
    return int(v) if v.isdigit() else 0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('csv')
    ap.add_argument('--ids', nargs='*')
    ap.add_argument('--from', dest='d0')
    ap.add_argument('--to', dest='d1')
    ap.add_argument('--habitats')
    ap.add_argument('--top', type=int, default=8)
    a = ap.parse_args()

    rows = list(csv.DictReader(open(a.csv, encoding='utf-8-sig')))
    if a.ids:
        rows = [r for r in rows if r['清單編號'] in set(a.ids)]
    if a.d0:
        rows = [r for r in rows if r['日期'] >= a.d0]
    if a.d1:
        rows = [r for r in rows if r['日期'] <= a.d1]
    if not rows:
        sys.exit('找不到符合條件的紀錄')
    warnings = []

    def when(r):
        return datetime.strptime(f"{r['日期']} {r['時間'] or '12:00 AM'}", '%Y-%m-%d %I:%M %p')

    rows.sort(key=lambda r: (when(r), float(r['分類順序'] or 0)))

    # 物種顯示名稱：優先用二名法那筆的中文名
    names = {}
    for r in rows:
        kind, key = taxon(r['學名'])
        if kind == 'species':
            plain = len(r['學名'].split()) == 2
            if key not in names or plain:
                names[key] = r['中文俗名']
        elif kind == 'slash':
            names[key] = r['中文俗名']
    firm = {taxon(r['學名'])[1] for r in rows if taxon(r['學名'])[0] == 'species'}

    def counted(r):
        """回傳計入鳥種數用的鍵；不計入回傳 None。"""
        kind, key = taxon(r['學名'])
        if kind == 'species':
            return key
        if kind == 'slash':
            g, sp = key.split()[0], key.split()[1].split('/')
            return None if any(f'{g} {s}' in firm for s in sp) else key
        return None

    # 清單
    cls = OrderedDict()
    for r in rows:
        c = cls.setdefault(r['清單編號'], {
            'id': r['清單編號'], 'date': r['日期'], 'weekday': WEEK[when(r).weekday()],
            'time': when(r).strftime('%H:%M'), 'location': r['地點名稱'],
            'type': TYPE.get(r['賞鳥類型'], r['賞鳥類型']), 'minutes': num(r['持續時間(分鐘)']),
            'km': r['距離(公里)'], 'party': r['團體人數'], 'species': 0, 'birds': 0,
            'notes': html.unescape(r['紀錄清單備註'] or ''), 'list': []})
        if r['隻數'].strip().upper() == 'X':
            warnings.append(f"{r['清單編號']} {r['中文俗名']} 隻數為 X，以 0 計")
        c['list'].append({'name': r['中文俗名'], 'sci': r['學名'], 'count': num(r['隻數']),
                          'detail': html.unescape(r['觀察細節'] or ''), 'key': counted(r)})
        c['birds'] += num(r['隻數'])
    for c in cls.values():
        c['species'] = len({x['key'] for x in c['list'] if x['key']})

    # 每天的新增與累積
    days, seen = OrderedDict(), set()
    for c in cls.values():
        d = days.setdefault(c['date'], {'date': c['date'], 'weekday': c['weekday'], 'keys': set(),
                                         'checklists': [], 'birds': 0, 'minutes': 0})
        d['keys'] |= {x['key'] for x in c['list'] if x['key']}
        d['checklists'].append(c['id'])
        d['birds'] += c['birds']
        d['minutes'] += c['minutes']
    for d in days.values():
        d['species'] = len(d['keys'])
        d['new'] = len(d['keys'] - seen)
        seen |= d['keys']
        d['cumulative'] = len(seen)
        del d['keys']
    seen = set()  # 當天新增的鳥種名單
    for c_date, d in days.items():
        keys = {x['key'] for c in cls.values() if c['date'] == c_date for x in c['list'] if x['key']}
        d['new_list'] = [names.get(k, k) for k in sorted(keys - seen)]
        seen |= keys

    # 全部物種
    sp = OrderedDict()
    for c in cls.values():
        for x in c['list']:
            k = x['key'] or x['name']
            s = sp.setdefault(k, {'name': names.get(x['key'], x['name']), 'sci': k if x['key'] else x['sci'],
                                  'counted': bool(x['key']), 'total': 0, 'checklists': 0, 'forms': set(),
                                  'first': {'date': c['date'], 'weekday': c['weekday'], 'time': c['time'],
                                            'location': c['location'], 'checklist': c['id']},
                                  'places': set(), 'details': []})
            s['total'] += x['count']
            s['forms'].add(x['name'])
            s['places'].add(c['location'])
            if x['detail']:
                s['details'].append(f"{c['date']} {c['location']}：{x['detail']}")
    for k, s in sp.items():
        s['checklists'] = sum(1 for c in cls.values() if any((x['key'] or x['name']) == k for x in c['list']))
        s['forms'] = sorted(s['forms'] - {s['name']})
        s['places'] = sorted(s['places'])
    tax = {}
    for r in rows:
        k = counted(r) or r['中文俗名']
        tax[k] = min(tax.get(k, 1e9), float(r['分類順序'] or 1e9))
    order = sorted(sp, key=lambda k: tax.get(k, 1e9))
    counted_sp = [k for k in order if sp[k]['counted']]

    out = {
        'summary': {
            'days': len(days), 'checklists': len(cls),
            'locations': len({c['location'] for c in cls.values()}),
            'species': len(counted_sp), 'birds': sum(c['birds'] for c in cls.values()),
            'minutes': sum(c['minutes'] for c in cls.values()),
            'max_party': max((num(c['party']) for c in cls.values()), default=0),
            'not_counted': [sp[k]['name'] for k in order if not sp[k]['counted']],
        },
        'days': list(days.values()),
        'checklists': [{k: v for k, v in c.items() if k != 'list'} | {
            'list': [{k: v for k, v in x.items() if k != 'key'} for x in c['list']]} for c in cls.values()],
        'top': [{'name': sp[k]['name'], 'total': sp[k]['total'], 'checklists': sp[k]['checklists']}
                for k in sorted(counted_sp, key=lambda k: -sp[k]['total'])[:a.top]],
        'most_frequent': [{'name': sp[k]['name'], 'checklists': sp[k]['checklists']}
                          for k in sorted(counted_sp, key=lambda k: -sp[k]['checklists'])[:5]],
        'species': [sp[k] | {'taxon_order': tax.get(k)} for k in order],
        'warnings': warnings,
    }
    if a.habitats:
        hm = json.load(open(a.habitats, encoding='utf-8'))
        by = defaultdict(set)
        for c in cls.values():
            h = hm.get(c['location'])
            if not h:
                warnings.append(f"地點沒有指定棲地：{c['location']}")
                continue
            by[h] |= {x['key'] for x in c['list'] if x['key']}
        out['habitats'] = [{'habitat': h, 'species': len(s),
                            'only_here': len(s - set().union(*[t for g, t in by.items() if g != h])),
                            'locations': sorted({c['location'] for c in cls.values() if hm.get(c['location']) == h})}
                           for h, s in by.items()]
    json.dump(out, sys.stdout, ensure_ascii=False, indent=1, default=sorted)


if __name__ == '__main__':
    main()
