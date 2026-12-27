# -*- coding: utf-8 -*-
"""PICKT 휴대폰 연결. 같은 와이파이의 휴대폰에서 사진을 보고 고르기.
사진 원본은 읽기만 함. 휴대폰에서 누른 표시는 _휴대폰 폴더에 적어 두고, PC의 PICKT가 읽어 반영함.
휴대폰에서 보낸 사진은 _휴대폰/받은사진/앨범이름 폴더에 저장하고, PC의 PICKT가 앨범에 넣음."""
import base64, shutil, http.server, json, os, re, secrets, socket, struct, sys, threading, time, urllib.parse, io, mimetypes, tempfile, hashlib, webbrowser
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
IMG = re.compile(r'\.(jpe?g|png|webp|gif)$', re.I)
VID = re.compile(r'\.(mp4|m4v|mov|webm|mkv|3gp)$', re.I)
CAM = re.compile(r'^DSCF\d{4}\.JPG$', re.I)
KIND = {'main': ['_AllPhotos', 'instackssavephoto', '전체사진'], 'like': ['_Likes', 'instackssave', '좋아요'], 'high': ['_Highlights'],
        'print': ['_Print', 'instacksprint', '프린트'], 'edit': ['_Edited'], 'trash': ['_Deleted', '_휴지통']}
MIME = {'.jpg': 'image/jpeg', '.jpeg': 'image/jpeg', '.png': 'image/png', '.webp': 'image/webp', '.gif': 'image/gif', '.mp4': 'video/mp4', '.mov': 'video/quicktime', '.m4v': 'video/mp4', '.webm': 'video/webm', '.txt': 'text/plain; charset=utf-8'}
LOCK = threading.RLock()
INBOX = os.path.join(HERE, '받은사진')
SENT = os.path.join(HERE, '받은기록.txt')
UPX = re.compile(r'\.(jpe?g|png|webp|gif|hei[cf]|hif|avif|tiff?|dng|jfif|mp4|m4v|mov|webm|3gp)$', re.I)

def safe(n):
    # 폴더를 벗어나거나 윈도우에서 쓸 수 없는 이름 막기
    n = re.sub(r'[<>:"/\\|?*\x00-\x1f]', '_', str(n).replace('\\', '/').split('/')[-1]).strip(' .')
    a, x = os.path.splitext(n)
    if re.match(r'^(con|prn|aux|nul|com\d|lpt\d)$', a, re.I) or not a: a = '_' + a
    return a[:100] + x

def sent(album):
    try:
        with open(SENT, encoding='utf-8') as f:
            return {l.rstrip('\n').split('\t', 1)[1] for l in f if l.startswith(album + '\t')}
    except OSError:
        return set()

try:
    from PIL import Image, ImageOps
except Exception:
    Image = None
CACHE = os.path.join(tempfile.gettempdir(), 'pickt_phone')
os.makedirs(CACHE, exist_ok=True)

def jload(p, d):
    try:
        with open(p, encoding='utf-8-sig') as f:
            return json.load(f)
    except Exception:
        return d

def jsave(p, v):
    t = p + '.tmp'
    with open(t, 'w', encoding='utf-8') as f:
        json.dump(v, f, ensure_ascii=False)
        f.flush(); os.fsync(f.fileno())
    os.replace(t, p)

CONF = os.path.join(HERE, '설정.json')
conf = jload(CONF, {})
if not isinstance(conf.get('key'), str) or len(conf['key']) < 16:
    conf = {'key': secrets.token_urlsafe(15), 'port': 8765}
    jsave(CONF, conf)
KEY = conf['key']
DAY = re.compile(r'^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d$')

def rekey():
    # PICKT에서 [모든 휴대폰 연결 끊기]를 누르면 설정이 비워짐 → 새 열쇠. 예전 QR 코드와 로그인은 모두 무효
    global KEY, conf
    c = jload(CONF, None)
    if isinstance(c, dict) and isinstance(c.get('key'), str) and len(c['key']) >= 16: return
    if c is None and os.path.exists(CONF) and os.path.getsize(CONF) == 0: return
    conf = {'key': secrets.token_urlsafe(15), 'port': conf.get('port', 8765)}; jsave(CONF, conf); KEY = conf['key']

def names(album):
    """앨범 안의 폴더 이름 (PICKT와 같은 규칙)"""
    p = os.path.join(ROOT, album); have = [x for x in os.listdir(p) if os.path.isdir(os.path.join(p, x))]; o = {}
    for k, (a, *old) in KIND.items():
        o[k] = album + a if album + a in have else next((n for n in have if n.endswith(a)), None) or next((n for n in old if n in have), album + a)
    return o

def albums():
    return sorted(n for n in os.listdir(ROOT) if n[:1] not in '._$' and os.path.isdir(os.path.join(ROOT, n)))

def files(base, skip=()):
    out = []
    for d, ds, fs in os.walk(base):
        if d == base:
            ds[:] = [x for x in ds if x not in skip and not x.startswith('.')]
        for f in fs:
            out.append(os.path.relpath(os.path.join(d, f), base).replace(os.sep, '/'))
    return out

def ename(n):
    return re.sub(r'\.[^.]+$', '', n) + '_edit.jpg'

IDX = {}
def index(album):
    """사진 목록과 지금 표시. 12초 동안 기억"""
    with LOCK:
        c = IDX.get(album)
        if c and time.time() - c['at'] < 12:
            return c
    p = os.path.join(ROOT, album); k = names(album); rec = jload(os.path.join(ROOT, '_기록.json'), {})
    g = lambda n: rec.get(n) if isinstance(rec.get(n), dict) else {}
    allf = files(p, {k['like'], k['high'], k['print'], k['edit'], 'instacksgoods', k['trash']})
    tr = files(os.path.join(p, k['trash'])) if os.path.isdir(os.path.join(p, k['trash'])) else []
    ls = lambda n: {os.path.basename(x) for x in files(os.path.join(p, n))} if os.path.isdir(os.path.join(p, n)) else set()
    L, H, P, E = ls(k['like']), ls(k['high']), ls(k['print']), ls(k['edit'])
    main = lambda x: x.startswith(k['main'] + '/')
    pics = [x for x in allf if IMG.search(x)]
    both = sorted(pics + [x for x in tr if IMG.search(x)])
    own = {'_'.join(x.split('/')[1:]) for x in both if main(x)}; used = set(); outs = {}
    for x in both:
        s = x.split('/'); o = '_'.join(s[1:] if len(s) > 1 else s)
        if not main(x):
            if o in own: o = 'Added_' + o
            while o in used: o = '_' + o
            used.add(o)
        outs[x] = o
    pn, dates, rot, done = g('pn'), g('d'), g('r'), g('done')
    PV = {v for q, v in pn.items() if q.startswith(album + '/')}
    items = []; by = {}
    for x in pics:
        key = album + '/' + x; o = outs[x]; e = ename(o); n = pn.get(key)
        r = (n in P) if n else ((o in P and o not in PV) or e in P)
        t = (dates.get(key) if isinstance(dates.get(key), str) and DAY.match(dates[key]) else None) or time.strftime('%Y-%m-%dT%H:%M:%S', time.localtime(os.path.getmtime(os.path.join(p, x))))
        ed = e in E
        it = {'k': key, 't': t, 's': o in L, 'g': o in H, 'r': bool(r), 'o': 0 if ed or type(rot.get(key)) is not int or rot[key] not in (90, 180, 270) else rot[key], 'e': ed, 'd': bool(done.get(key))}
        items.append(it); by[key] = os.path.join(p, k['edit'], e) if ed else os.path.join(p, x)
    items.sort(key=lambda i: (i['t'], i['k']))
    vids = []
    for x in allf:
        if VID.search(x):
            key = album + '/' + x; by[key] = os.path.join(p, x)
            vids.append({'k': key, 'v': 1, 't': time.strftime('%Y-%m-%dT%H:%M:%S', time.localtime(os.path.getmtime(by[key]))), 'z': os.path.getsize(by[key])})
    c = {'at': time.time(), 'items': items, 'vids': vids, 'by': by, 'ack': int(g('ph').get(album, 0) or 0)}
    with LOCK:
        IDX[album] = c
    return c

def qpath(album):
    return os.path.join(HERE, '표시_' + album + '.json')

def queue(album):
    q = jload(qpath(album), [])
    return [e for e in q if isinstance(e, dict) and isinstance(e.get('id'), int)] if isinstance(q, list) else []

def listing(album):
    c = index(album); st = {}
    with LOCK:
        for e in queue(album):
            if e['id'] > c['ack']:
                st[(e['key'], e['k'])] = e['on']
    out = []
    for i in c['items']:
        i = dict(i)
        for m in 'sgr':
            if (i['k'], m) in st: i[m] = st[(i['k'], m)]
        i['x'] = bool(st.get((i['k'], 'd')))
        out.append(i)
    return {'items': out, 'vids': c['vids'], 'wait': len(st)}

def add_marks(album, marks):
    c = index(album)
    with LOCK:
        q = [e for e in queue(album) if e['id'] > c['ack']]; n = max([e['id'] for e in q] + [c['ack'], int(time.time() * 1000)])
        seen = {e.get('u') for e in q}
        for m in marks[:500]:
            if m.get('key') in c['by'] and m.get('k') in ('s', 'g', 'r', 'd') and isinstance(m.get('on'), bool) and m.get('u') not in seen:
                n += 1; q.append({'id': n, 'key': m['key'], 'k': m['k'], 'on': m['on'], 'u': str(m.get('u', ''))[:40]})
        jsave(qpath(album), q)
    return {'ok': True}

def shot(path, size):
    """작은 사진. 한 번 만들면 임시 폴더에 저장"""
    if not Image: return None
    s = os.stat(path); f = os.path.join(CACHE, hashlib.sha1(f'{path}|{s.st_size}|{s.st_mtime_ns}|{size}'.encode()).hexdigest() + '.jpg')
    if not os.path.exists(f):
        with Image.open(path) as m:
            m.draft('RGB', (size * 2, size * 2)); m = ImageOps.exif_transpose(m); prof = m.info.get('icc_profile')
            m = m.convert('RGB'); m.thumbnail((size, size), Image.LANCZOS)
            t = f + str(threading.get_ident()); m.save(t, 'JPEG', quality=80 if size < 600 else 87, icc_profile=prof); os.replace(t, f)
    return f

def ready():
    """인스타 미리 올리기에서 저장한 파일"""
    b = os.path.join(ROOT, '_인스타'); r = []
    if os.path.isdir(b):
        for n in os.listdir(b):
            d = os.path.join(b, n)
            if os.path.isdir(d):
                fs = sorted(x for x in os.listdir(d) if IMG.search(x) or VID.search(x)); t = os.path.join(d, '글.txt')
                r.append({'n': n, 'f': fs, 't': open(t, encoding='utf-8-sig').read() if os.path.exists(t) else '', 'at': os.path.getmtime(d)})
    return sorted(r, key=lambda x: -x['at'])[:60]

def CSP(s):
    # 이 화면에 원래 들어 있는 코드만 실행. 사진과 표시는 이 컴퓨터하고만 주고받음
    j = re.search(r'<script>(.*?)</script>', s, re.S)[1]
    h = base64.b64encode(hashlib.sha256(j.replace('\r\n', '\n').encode()).digest()).decode()
    return f"default-src 'none'; script-src 'sha256-{h}'; style-src 'unsafe-inline'; img-src 'self' blob: data:; media-src 'self'; connect-src 'self'; manifest-src 'self'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'"

class Web(http.server.BaseHTTPRequestHandler):
    protocol_version = 'HTTP/1.1'; server_version = 'PICKT'; sys_version = ''; timeout = 30
    def host(self, only=False):
        # 다른 웹사이트가 주소를 이 컴퓨터로 바꿔치기해서 들어오는 것 막기: 숫자 주소로 직접 연 경우만 허용
        h = self.headers.get_all('Host') or []
        return len(h) == 1 and bool(re.fullmatch(r'(127\.0\.0\.1|localhost' + ('' if only else r'|\d{1,3}(?:\.\d{1,3}){3}') + r'):' + str(PORT), h[0]))
    def log_message(self, *a): pass
    def out(self, code, body, typ='application/json; charset=utf-8', head=()):
        if isinstance(body, (dict, list)): body = json.dumps(body, ensure_ascii=False).encode()
        elif isinstance(body, str): body = body.encode()
        self.send_response(code); self.send_header('Content-Type', typ); self.send_header('Content-Length', str(len(body)))
        self.send_header('X-Content-Type-Options', 'nosniff'); self.send_header('Referrer-Policy', 'no-referrer'); self.send_header('X-Frame-Options', 'DENY'); self.send_header('Cross-Origin-Resource-Policy', 'same-origin')
        for a, b in head: self.send_header(a, b)
        self.end_headers()
        if self.command != 'HEAD': self.wfile.write(body)
    def file(self, p, save=False, keep=86400):
        n = os.path.getsize(p); a, b, code = 0, n - 1, 200; r = re.match(r'bytes=(\d*)-(\d*)$', self.headers.get('Range', ''))
        if r and (r[1] or r[2]) and n:
            if r[1]: a = int(r[1]); b = min(int(r[2]), n - 1) if r[2] else n - 1
            else: a = max(0, n - int(r[2]))
            if a > b: return self.out(416, '', head=[('Content-Range', f'bytes */{n}')])
            code = 206
        self.send_response(code); self.send_header('Content-Type', MIME.get(os.path.splitext(p)[1].lower(), 'application/octet-stream')); self.send_header('Content-Length', str(b - a + 1 if n else 0)); self.send_header('Accept-Ranges', 'bytes')
        self.send_header('Cache-Control', f'private, max-age={keep}'); self.send_header('X-Content-Type-Options', 'nosniff')
        if code == 206: self.send_header('Content-Range', f'bytes {a}-{b}/{n}')
        if save: self.send_header('Content-Disposition', "attachment; filename*=UTF-8''" + urllib.parse.quote(os.path.basename(p)))
        self.end_headers()
        if self.command == 'HEAD': return
        with open(p, 'rb') as f:
            f.seek(a); left = b - a + 1
            while left > 0:
                d = f.read(min(left, 1 << 18))
                if not d: break
                self.wfile.write(d); left -= len(d)
    def ok(self, q):
        c = self.headers.get('Cookie', ''); m = re.search(r'(?:^|;\s*)pk=([\w-]+)', c)
        return secrets.compare_digest(q.get('key', [''])[0], KEY) or bool(m and secrets.compare_digest(m[1], KEY))
    def do_HEAD(self): self.do_GET()
    def do_GET(self):
        try: self.get()
        except (BrokenPipeError, ConnectionError): pass
        except FileNotFoundError: self.out(404, {'e': '파일 없음'})
        except Exception as e: self.out(500, {'e': str(e)})
    def get(self):
        u = urllib.parse.urlsplit(self.path); q = urllib.parse.parse_qs(u.query); p = u.path
        if not self.host(): return self.out(403, '')
        if p == '/icon.png': return self.file(os.path.join(HERE, 'icon.png'))
        if p == '/pc':
            if self.client_address[0] not in ('127.0.0.1', '::1') or not self.host(True): return self.out(403, '')
            s = open(os.path.join(HERE, 'pc.html'), encoding='utf-8').read().replace('{{URL}}', address())
            return self.out(200, s, 'text/html; charset=utf-8')
        if not self.ok(q): return self.out(403, '<meta charset=utf-8><meta name=viewport content="width=device-width"><body style="background:#000;color:#fff;font:17px sans-serif;padding:40px 24px">PC 화면의 QR 코드를 다시 찍기', 'text/html; charset=utf-8')
        if p == '/':
            s = open(os.path.join(HERE, 'phone.html'), encoding='utf-8').read()
            return self.out(200, s, 'text/html; charset=utf-8', [('Content-Security-Policy', CSP(s)), ('Set-Cookie', f'pk={KEY}; Path=/; Max-Age=31536000; HttpOnly; SameSite=Strict'), ('Cache-Control', 'no-store')])
        if p == '/m.json': return self.out(200, {'name': 'PICKT', 'short_name': 'PICKT', 'display': 'standalone', 'background_color': '#000000', 'theme_color': '#000000', 'start_url': '/?key=' + KEY, 'icons': [{'src': '/icon.png', 'sizes': '512x512', 'type': 'image/png'}]})
        if p == '/a': 
            rec = jload(os.path.join(ROOT, '_기록.json'), {}); n = rec.get('n') or {}
            return self.out(200, [{'n': a, 't': n.get(a, a)} for a in albums()], head=[('Cache-Control', 'no-store')])
        if p == '/up': return self.out(200, ready(), head=[('Cache-Control', 'no-store')])
        if p == '/uf':
            n, f = q['n'][0], q['f'][0]
            r = next((x for x in ready() if x['n'] == n and f in x['f']), None)
            if not r: return self.out(404, {})
            return self.file(os.path.join(ROOT, '_인스타', n, f), 'd' in q, 60)
        al = q.get('a', [''])[0]
        if al not in albums(): return self.out(404, {'e': '앨범 없음'})
        if p == '/l':
            if 'f' in q: IDX.pop(al, None)
            return self.out(200, listing(al), head=[('Cache-Control', 'no-store')])
        if p == '/i':
            f = index(al)['by'].get(q['k'][0])
            if not f: return self.out(404, {})
            z = q.get('s', [''])[0]
            if z in ('360', '1600') and not VID.search(f) and not f.lower().endswith('.gif'):
                t = None
                try: t = shot(f, int(z))
                except Exception: pass
                if t: return self.file(t)
            return self.file(f, 'd' in q)
        self.out(404, {})
    def take(self, q, n):
        # 휴대폰에서 보낸 파일 하나 받기. 다 받은 파일만 이름을 바꿔 놓음
        def no(c, e):
            self.close_connection = True; self.out(c, {'e': e}, head=[('Connection', 'close')])
        if not self.host() or not self.ok(q): return no(403, '')
        al = q.get('a', [''])[0]; raw = q.get('n', [''])[0]; name = safe(raw)
        if al not in albums(): return no(404, '앨범 없음')
        if n <= 0 or not UPX.search(name): return no(415, '보낼 수 없는 파일')
        d = os.path.join(INBOX, al); os.makedirs(d, exist_ok=True)
        if shutil.disk_usage(d).free < n + 500_000_000: return no(507, 'PC 저장 공간 부족')
        t = os.path.join(d, secrets.token_hex(8) + '.part'); left = n
        try:
            with open(t, 'wb') as f:
                while left > 0:
                    b = self.rfile.read(min(left, 1 << 20))
                    if not b: raise ConnectionError()
                    f.write(b); left -= len(b)
            try:
                at = min(int(q['t'][0]) / 1000, time.time())
                if at > 0: os.utime(t, (at, at))
            except (KeyError, ValueError, OSError): pass
            with LOCK:
                a, x = os.path.splitext(name); p = os.path.join(d, name); k = 2
                while os.path.exists(p): p = os.path.join(d, f'{a} ({k}){x}'); k += 1
                os.replace(t, p)
                with open(SENT, 'a', encoding='utf-8') as f: f.write(al + '\t' + re.sub(r'[\r\n\t]', ' ', raw) + '|' + str(n) + '\n')
        finally:
            if os.path.exists(t): os.remove(t)
        self.out(200, {'ok': 1})
    def do_POST(self):
        try:
            u = urllib.parse.urlsplit(self.path); q = urllib.parse.parse_qs(u.query); n = int(self.headers.get('Content-Length', 0))
            if u.path == '/s': return self.take(q, n)
            if not self.host() or not self.ok(q) or n < 0 or n > 400000:
                self.close_connection = True; return self.out(413 if n > 400000 else 403, {}, head=[('Connection', 'close')])
            b = self.rfile.read(n)
            al = q.get('a', [''])[0]
            if u.path == '/sq' and al in albums():
                h = sent(al); return self.out(200, [x for x in json.loads(b) if isinstance(x, str) and x in h])
            if u.path != '/m' or al not in albums(): return self.out(404, {})
            self.out(200, add_marks(al, json.loads(b)))
        except (BrokenPipeError, ConnectionError): pass
        except Exception as e: self.out(500, {'e': str(e)})

def myip():
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try: s.connect(('192.168.255.255', 1)); return s.getsockname()[0]
    except Exception: return socket.gethostbyname(socket.gethostname())
    finally: s.close()

PORT = 0
def address(): return f'http://{myip()}:{PORT}/?key={KEY}'

LIVE = os.path.join(HERE, '연결.json')
def live():
    # PICKT 창에 QR 코드를 보여 주도록 주소를 적어 둠
    while True:
        try:
            rekey(); a = [myip()]
            for x in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET):
                if x[4][0] not in a and not x[4][0].startswith(('127.', '169.254.')): a.append(x[4][0])
            jsave(LIVE, {'u': [f'http://{i}:{PORT}/?key={KEY}' for i in a]})
        except Exception: pass
        time.sleep(5)

class Srv(http.server.ThreadingHTTPServer):
    daemon_threads = True; allow_reuse_address = os.name != 'nt'; cnt = {}
    # 한 기기에서 40개, 전부 160개까지만 동시에 연결
    def process_request(self, r, a):
        with LOCK:
            if self.cnt.get(a[0], 0) >= 40 or sum(self.cnt.values()) >= 160: full = True
            else: full = False; self.cnt[a[0]] = self.cnt.get(a[0], 0) + 1
        if full: return self.shutdown_request(r)
        super().process_request(r, a)
    def process_request_thread(self, r, a):
        try: super().process_request_thread(r, a)
        finally:
            with LOCK:
                self.cnt[a[0]] -= 1
                if not self.cnt[a[0]]: del self.cnt[a[0]]
    def handle_error(self, r, a): pass

def main():
    global PORT
    if hasattr(sys.stdout, 'reconfigure'): sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    v = None
    for p in [conf.get('port', 8765)] + list(range(8766, 8786)):
        try: v = Srv(('0.0.0.0', p), Web); PORT = p; break
        except OSError: continue
    if not v: print('빈 포트 없음'); return
    print('\n  PICKT 휴대폰 연결 켜짐\n\n  1. 휴대폰을 이 컴퓨터와 같은 와이파이에 연결\n  2. 방금 열린 화면의 QR 코드를 휴대폰 카메라로 찍기\n\n  주소: ' + address() + '\n\n  이 창을 닫으면 연결 끊김\n')
    threading.Thread(target=live, daemon=True).start()
    if '--quiet' not in sys.argv: threading.Timer(.6, lambda: webbrowser.open(f'http://127.0.0.1:{PORT}/pc')).start()
    try: v.serve_forever()
    except KeyboardInterrupt: pass
    finally:
        try: os.remove(LIVE)
        except OSError: pass

if __name__ == '__main__':
    main()
