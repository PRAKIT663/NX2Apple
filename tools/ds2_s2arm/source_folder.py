"""Verify a private source-folder setting without logging links or credentials."""
import json
import os
import re
import sys
from contextlib import redirect_stderr, redirect_stdout
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

from tools.ds2_s2arm.check_inputs import SOURCES
from tools.ds2_s2arm.source_zip import archive_names


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def gofile_names(folder_id, token):
    headers = {"Accept": "application/json"}
    if token:
        headers["Authorization"] = "Bearer " + token
    request = Request("https://api.gofile.io/contents/" + folder_id + "?pageSize=100", headers=headers)
    try:
        with build_opener(NoRedirect()).open(request, timeout=45) as response:
            raw = response.read(2_000_000)
    except HTTPError as exc:
        if exc.code in (401, 403):
            raise ValueError("Gofile folder listing denied (HTTP %d)" % exc.code) from None
        raise ValueError("Gofile folder listing HTTP %d" % exc.code) from None
    payload = json.loads(raw)
    status = payload.get("status")
    if status != "ok":
        known = {"error-token", "error-notPremium", "error-notFound", "error-notOwner", "error-rateLimit"}
        raise ValueError("Gofile folder status: " + (status if status in known else "request rejected"))
    data = payload.get("data") or {}
    if data.get("type") != "folder" or not isinstance(data.get("children"), dict):
        raise ValueError("Expected an accessible Gofile folder")
    return [child["name"] for child in data["children"].values() if child.get("type") == "file"]


def main():
    url = os.environ.get("DS2_SOURCE_FOLDER_URL", "").strip()
    if not url:
        raise ValueError("DS2_SOURCE_FOLDER_URL is empty")
    if re.match(r"^(?:(?:www\.)?gofile\.io|drive\.google\.com)/", url, re.I):
        url = "https://" + url
    if len(url.split()) != 1:
        raise ValueError("The secret contains multiple words or lines; expected one folder link")
    parts = urlsplit(url)
    host = parts.hostname
    if not host:
        raise ValueError("The configured value contains no website address")
    if parts.scheme != "https":
        raise ValueError("The folder address must start with HTTPS")
    if ((host == "gofile.io" or host.endswith(".gofile.io")) and
            parts.path.startswith("/download/") and parts.path.lower().endswith(".zip")):
        print("Checking direct Gofile ZIP directory.", flush=True)
        names = archive_names(url)
    elif host in {"gofile.io", "www.gofile.io"}:
        match = re.fullmatch(r"/d/([A-Za-z0-9-]{6,64})/?", parts.path)
        if not match:
            raise ValueError("Expected a Gofile folder share link under /d/")
        print("Gofile folder link is configured. Reading the catalog.", flush=True)
        names = gofile_names(match[1], os.environ.get("DS2_GOFILE_TOKEN", "").strip())
    elif host == "drive.google.com":
        match = re.fullmatch(r"/drive/(?:u/\d+/)?folders/([-_A-Za-z0-9]+)/?", parts.path)
        if not match:
            raise ValueError("Google Drive link points outside its shared-folder page")
        print("Google Drive folder link is configured. Reading the catalog.", flush=True)
        import gdown
        with open(os.devnull, "w") as sink, redirect_stdout(sink), redirect_stderr(sink):
            try:
                files = gdown.download_folder(id=match[1], quiet=True, use_cookies=False, skip_download=True)
            except Exception:
                raise ValueError("Google Drive did not return the shared folder listing") from None
        if files is None:
            raise ValueError("Google Drive did not return the shared folder listing")
        names = [file.path for file in files]
    else:
        raise ValueError("Folder link points to a site other than Gofile or Google Drive")
    for role, expected in SOURCES.items():
        count = sum(name.casefold() == expected.casefold() for name in names)
        if count != 1:
            raise ValueError(f"{role}: expected one matching file, found {count}")
        print(f"{role}: listed")
    print("All five filenames matched. Package contents have not been validated.")


if __name__ == "__main__":
    try:
        main()
    except (ValueError, URLError, TimeoutError, KeyError, TypeError) as exc:
        # Only our own ValueError text may enter the log. Provider payloads stay private.
        if type(exc) is ValueError:
            sys.exit(str(exc))
        sys.exit("Gofile request or response could not be processed: " + type(exc).__name__)
