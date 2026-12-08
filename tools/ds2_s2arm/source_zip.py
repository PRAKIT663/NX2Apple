"""Read the directory of a Gofile ZIP or ZIP64 without storing game data."""
import tempfile
import re
import zipfile
from pathlib import PurePosixPath
from urllib.error import HTTPError
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

TAIL_BYTES = 1024 * 1024


class GofileRedirects(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        target = urlsplit(newurl)
        host = target.hostname or ""
        if target.scheme != "https" or not (host == "gofile.io" or host.endswith(".gofile.io")):
            raise ValueError("The ZIP link redirected outside Gofile")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def archive_names(url):
    opener = build_opener(GofileRedirects())
    headers = {"Range": f"bytes=-{TAIL_BYTES}", "Accept-Encoding": "identity"}
    try:
        response = opener.open(Request(url, headers=headers), timeout=90)
    except HTTPError as exc:
        if exc.code not in (400, 416):
            raise ValueError(f"Gofile direct ZIP returned HTTP {exc.code}") from None
        try:
            response = opener.open(Request(url, headers={"Accept-Encoding": "identity"}), timeout=90)
        except HTTPError as retry:
            raise ValueError(f"Gofile direct ZIP returned HTTP {retry.code}") from None

    with response:
        if response.status == 206:
            match = re.fullmatch(r"bytes (\d+)-(\d+)/(\d+)", response.headers.get("Content-Range", ""))
            if not match:
                raise ValueError("Gofile returned an invalid byte range")
            start, end, size = map(int, match.groups())
            tail = response.read(TAIL_BYTES + 1)
            if end + 1 != size or start != max(0, size - TAIL_BYTES) or len(tail) != size - start:
                raise ValueError("Gofile returned an incomplete ZIP directory range")
        elif response.status == 200:
            tail = response.read(4)
            if tail != b"PK\x03\x04":
                raise ValueError("Gofile returned a page or another file instead of ZIP bytes")
            size = len(tail)
            # Some generated folder ZIPs only support a sequential download.
            while chunk := response.read(TAIL_BYTES):
                size += len(chunk)
                tail = (tail + chunk)[-TAIL_BYTES:]
        else:
            raise ValueError("Gofile returned an unexpected response to the ZIP request")
    try:
        return directory_names(tail, size)
    except (zipfile.BadZipFile, OSError):
        raise ValueError("Could not read the ZIP or ZIP64 central directory") from None


def directory_names(tail, size):
    # ZIP64 locators contain absolute offsets. Preserve them in a sparse file
    # while storing only the downloaded directory bytes.
    with tempfile.TemporaryFile() as catalog:
        catalog.seek(size - len(tail))
        catalog.write(tail)
        catalog.seek(0)
        with zipfile.ZipFile(catalog) as archive:
            return [PurePosixPath(item.filename).name for item in archive.infolist()
                    if not item.is_dir() and item.file_size > 0 and "__MACOSX" not in PurePosixPath(item.filename).parts]
