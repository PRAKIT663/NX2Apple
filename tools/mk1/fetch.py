"""One large file over HTTPS in several ranges at once, so a 45 GB update does not take most of the job's six hours. What has arrived is kept: a range that is cut or refused goes on from
where it stopped, after a pause that grows, and with fewer connections, as the server asks for by refusing.
Nothing here prints the address, and the errors do not hold it either: the log of a public repository is public."""
import collections, os, threading, time, urllib.request

BLOCK = 1 << 20


class Whole(Exception): """The server does not serve ranges: take the file in one piece"""


def ask(url, start, end, tag=None, timeout=60):
    h = {'User-Agent': 'Mozilla/5.0', 'Range': f'bytes={start}-{end}'}
    if tag: h['If-Range'] = tag
    r = urllib.request.urlopen(urllib.request.Request(url, headers=h), timeout=timeout)
    if url.startswith('https:') and not r.url.startswith('https:'): r.close(); raise OSError('sent on to an address without HTTPS')
    return r


def reason(e):   # never str(e): it can hold the address
    code = getattr(e, 'code', None)
    return f'HTTP {code}' if isinstance(code, int) else type(e).__name__


def fetch(url, out, parts=6, piece=256 << 20, patience=900, say=print, every=300, wait=5):
    """Writes url to out and returns its size. Raises Whole when ranges are not served, OSError when nothing has arrived for patience seconds"""
    with ask(url, 0, 0) as r:
        span = r.headers.get('Content-Range', '')
        if r.status != 206 or not span.rpartition('/')[2].isdigit(): raise Whole
        size, tag = int(span.rpartition('/')[2]), r.headers.get('ETag')
        if tag and tag.startswith('W/'): tag = None
    todo = collections.deque((s, min(s + piece, size) - 1) for s in range(0, size, piece))
    lock, stop, began = threading.Condition(), threading.Event(), time.monotonic()
    now = {'got': 0, 'limit': parts, 'active': 0, 'moved': began, 'error': None}
    whys = collections.Counter()
    fd = os.open(out, os.O_RDWR | os.O_CREAT | os.O_TRUNC, 0o600)

    def work():
        pause = wait
        while True:
            with lock:
                while not stop.is_set() and (not todo or now['active'] >= now['limit']):
                    if not todo and not now['active']: lock.notify_all(); return
                    lock.wait(1)
                if stop.is_set(): return
                at, end = todo.popleft(); now['active'] += 1
            start = at
            try:
                with ask(url, at, end, tag) as r:
                    if r.status != 206 or r.headers.get('Content-Range') != f'bytes {at}-{end}/{size}': raise OSError
                    while at <= end and not stop.is_set() and (b := r.read(min(BLOCK, end - at + 1))):
                        done = 0
                        while done < len(b): done += os.pwrite(fd, b[done:], at + done)
                        at += len(b)
                        with lock: now['got'] += len(b); now['moved'] = time.monotonic()
                if at <= end: raise ConnectionError
                with lock: now['active'] -= 1; lock.notify_all()
                pause = wait
            except Exception as e:
                refused = getattr(e, 'code', None) is not None
                with lock:
                    todo.appendleft((at, end)); now['active'] -= 1; whys[reason(e)] += 1; now['error'] = reason(e)
                    if refused and now['limit'] > 1:   # it wants fewer connections
                        now['limit'] -= 1; say(f'  {reason(e)}: going on with {now["limit"]} connection(s)', flush=True)
                    if time.monotonic() - now['moved'] > patience: stop.set()
                    lock.notify_all()
                if at > start: pause = wait
                stop.wait(pause); pause = min(max(pause * 2, wait), 60)

    def progress():
        last, then = 0, began
        while not stop.wait(every):
            t, got = time.monotonic(), now['got']; rate = (got - last) / max(t - then, 1); last, then = got, t
            say(f'  {got / 1e9:.1f} of {size / 1e9:.1f} GB, {rate / 1e6:.1f} MB/s, about {(size - got) / max(rate, 1) / 60:.0f} min left', flush=True)

    try:
        os.ftruncate(fd, size)
        threading.Thread(target=progress, daemon=True).start()
        crew = [threading.Thread(target=work, daemon=True) for _ in range(parts)]
        for t in crew: t.start()
        for t in crew: t.join()
        if whys: say('  interruptions: ' + ', '.join(f'{k} x{n}' for k, n in whys.most_common()), flush=True)
        if now['got'] != size: raise OSError(f'{now["got"] / 1e9:.1f} of {size / 1e9:.1f} GB arrived, then nothing more ({now["error"]})')
    finally: stop.set(); os.close(fd)
    return size
