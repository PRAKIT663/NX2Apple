"""One large file over HTTPS in several ranges at once, so a 45 GB update does not take most of the job's six hours. Each range is tried again from where it stopped.
Nothing here prints the address, and the errors do not hold it either: the log of a public repository is public."""
import os, threading, time, urllib.request
from concurrent.futures import ThreadPoolExecutor

BLOCK = 1 << 20


class Whole(Exception): """The server does not serve ranges: take the file in one piece"""


def ask(url, start, end, tag=None, timeout=60):
    h = {'User-Agent': 'Mozilla/5.0', 'Range': f'bytes={start}-{end}'}
    if tag: h['If-Range'] = tag
    r = urllib.request.urlopen(urllib.request.Request(url, headers=h), timeout=timeout)
    if url.startswith('https:') and not r.url.startswith('https:'): r.close(); raise OSError('sent on to an address without HTTPS')
    return r


def fetch(url, out, parts=6, piece=256 << 20, tries=8, say=print, every=300, wait=3):
    """Writes url to out and returns its size. Raises Whole when ranges are not served, OSError when a range cannot be finished"""
    with ask(url, 0, 0) as r:
        span = r.headers.get('Content-Range', '')
        if r.status != 206 or not span.rpartition('/')[2].isdigit(): raise Whole
        size, tag = int(span.rpartition('/')[2]), r.headers.get('ETag')
        if tag and tag.startswith('W/'): tag = None
    got, lock, stop, began = [0], threading.Lock(), threading.Event(), time.monotonic()
    fd = os.open(out, os.O_RDWR | os.O_CREAT | os.O_TRUNC, 0o600)

    def one(start):
        at, end, left = start, min(start + piece, size) - 1, tries
        while at <= end:
            if stop.is_set(): return
            before = at
            try:
                with ask(url, at, end, tag) as r:
                    if r.status != 206 or r.headers.get('Content-Range') != f'bytes {at}-{end}/{size}': raise OSError('the file changed while it was read')
                    while at <= end and (b := r.read(min(BLOCK, end - at + 1))):
                        done = 0
                        while done < len(b): done += os.pwrite(fd, b[done:], at + done)
                        at += len(b)
                        with lock: got[0] += len(b)
                if at <= end: raise OSError('the connection closed early')
            except Exception as e:
                left = tries if at > before else left - 1   # a range that moves on may be cut as often as it likes
                if left <= 0: stop.set(); raise OSError(f'a part could not be finished ({type(e).__name__})') from None
                time.sleep(wait)

    def progress():
        while not stop.wait(every):
            rate = got[0] / max(time.monotonic() - began, 1)
            say(f'  {got[0] / 1e9:.1f} of {size / 1e9:.1f} GB, {rate / 1e6:.1f} MB/s, about {(size - got[0]) / max(rate, 1) / 60:.0f} min left', flush=True)

    t = threading.Thread(target=progress, daemon=True); t.start()
    try:
        os.ftruncate(fd, size)
        with ThreadPoolExecutor(parts) as pool:
            for f in [pool.submit(one, s) for s in range(0, size, piece)]: f.result()
        if got[0] != size: raise OSError('the file is not complete')
    finally: stop.set(); os.close(fd)
    return size
