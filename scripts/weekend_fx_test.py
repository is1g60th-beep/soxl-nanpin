"""週末に、端末の為替レートが古い（243時間前）とき、取りに行って計算を再開できることの確認。
実行: python3 scripts/weekend_fx_test.py"""
import json, threading, http.server, functools, os, datetime, collections
from playwright.sync_api import sync_playwright
ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
h = functools.partial(http.server.SimpleHTTPRequestHandler, directory=ROOT); h.log_message = lambda *a: None
srv = http.server.ThreadingHTTPServer(('127.0.0.1', 8769), h); threading.Thread(target=srv.serve_forever, daemon=True).start()

# 2026-12-12(土) 15:36 JST = 06:36 UTC = 12-12 01:36 NY（為替は週末休場）
T0 = datetime.datetime(2026, 12, 12, 6, 36, 0, tzinfo=datetime.timezone.utc)
T0MS = int(T0.timestamp() * 1000)
FRI_CLOSE = T0MS - (6 * 3600 + 36 * 60 + 2 * 3600) * 1000  # 金曜17時(NY)ごろ = 22:00 UTC
counts = collections.Counter()
bars = [{'date': f'2025-{(i//4)%12+1:02d}-{(i%4)*7+1:02d}', 'close': 60 - i} for i in range(40)]
def route(r):
    k = r.request.url.split('/api/')[1].split('?')[0]; counts[k] += 1
    b = {'quote': {'source': 'Finnhub', 'price': 33.73, 'ts': T0MS - 9 * 3600000, 'isOpen': False, 'session': None},
         'fx': {'source': 'Twelve Data', 'market': 156.2, 'ts': FRI_CLOSE, 'marketClosed': False},
         'weekly': {'bars': bars}, 'market': {'spy': [{'date': '2026-10-06', 'close': 600}], 'soxx': bars},
         'vix': {'source': 'FRED', 'vix': 21.0, 'asOf': '2026-12-10'}}[k]
    b['fetchedAt'] = T0MS
    r.fulfill(status=200, content_type='application/json', body=json.dumps(b), headers={'Access-Control-Allow-Origin': '*'})

old = T0MS - 243 * 3600000
fresh = T0MS - 60000
state = {'version': 1, 'settings': {'workerUrl': 'https://mock.workers.dev'}, 'entries': [],
         'cache': {'quote': {'source': 'Finnhub', 'price': 33.73, 'ts': T0MS - 9 * 3600000, 'isOpen': False, 'session': None, 'fetchedAt': fresh},
                   'fx': {'source': 'Twelve Data', 'market': 160.75, 'ts': old, 'marketClosed': False, 'fetchedAt': old},
                   'weekly': {'bars': bars, 'fetchedAt': fresh}, 'market': {'spy': [{'date': '2026-10-06', 'close': 600}], 'soxx': bars, 'fetchedAt': fresh},
                   'vix': {'source': 'FRED', 'vix': 21.0, 'asOf': '2026-12-10', 'fetchedAt': fresh}}}
with sync_playwright() as p:
    b = p.chromium.launch(); ctx = b.new_context(locale='ja-JP', timezone_id='Asia/Tokyo')
    ctx.route('https://mock.workers.dev/**', route)
    ctx.add_init_script(f"if(!sessionStorage.getItem('i')){{localStorage.setItem('soxl-nanpin-v1', {json.dumps(json.dumps(state))});sessionStorage.setItem('i','1')}}")
    pg = ctx.new_page(); errs = []; pg.on('pageerror', lambda e: errs.append(str(e)))
    pg.clock.install(time=T0)
    pg.goto('http://127.0.0.1:8769/index.html'); pg.wait_for_timeout(1500)
    txt = pg.inner_text('main')
    assert counts['fx'] == 1, ('週末でも古いので為替を取りに行くはず', dict(counts))
    assert '計算を停止' not in txt and '156.20' in txt and '株' in txt, txt[:700]
    assert '古いレートしかありません' not in txt, txt[:400]
    notifs = pg.evaluate("JSON.parse(localStorage.getItem('soxl-nanpin-v1')).notifs.map(n=>n.title)")
    assert not any('為替' in t for t in notifs), notifs
    # 取得後は6時間取りに行かない（週末の取得は1日4回程度）
    n = counts['fx']
    for _ in range(36): pg.clock.run_for(10 * 60000); pg.wait_for_timeout(20)   # 6時間
    pg.wait_for_timeout(300)
    print('6時間で為替の取得回数:', counts['fx'] - n)
    assert counts['fx'] - n <= 1, dict(counts)
    b.close()
srv.shutdown()
print('週末・古い為替: 取りに行って計算再開、誤通知なし ✓')
print('ERRORS' if errs else 'OK', errs)
