"""
pawchive posts whose files are marked preview_only.

The file host does not have those originals, and the app used to fall back to
the thumbnail host, which only serves a downscaled preview (about 57 KB for an
image that is about 400 KB at full size). The API also hands out a signed
temp_url on t1/t3/t4.pawchive.pw that serves the original. That link is what
gets downloaded now. The preview is only used when there is no usable link.
"""
from datetime import datetime, timedelta, timezone

import pytest

from downloader.downloader import Downloader

SITE = "pawchive.pw"
PATH = "/39/e6/39e634404df1e0daba371bfa34176c2feafccfa9409cb98a94ffee906b3469b9.jpg"
FILE_URL = "https://file.pawchive.pw/data" + PATH
THUMB_URL = "https://img.pawchive.pw/thumbnail/data" + PATH
TEMP_URL = "https://t3.pawchive.pw/f/ea0b8f62e6df80a9/1000012388.jpg?e=1796030485&s=8768"


def _entry(**extra):
    entry = {"name": "1000012388.jpg", "path": PATH, "preview_only": True}
    entry.update(extra)
    return entry


def _in(days):
    return (datetime.now(timezone.utc) + timedelta(days=days)).isoformat()


@pytest.fixture
def downloader(isolated_cwd, tr):
    instance = Downloader(download_folder=str(isolated_cwd / "downloads"), tr=tr,
                          max_retries=0, rate_limit_interval=0)
    instance.logs = []
    instance.log_callback = lambda *args: instance.logs.append(args[-1])
    yield instance
    instance.executor.shutdown(wait=False)


def test_a_preview_only_file_with_a_temp_url_is_fetched_at_full_size(downloader):
    urls = downloader.process_post({"file": _entry(temp_url=TEMP_URL, temp_expires=_in(10))},
                                   SITE)

    # keyed by the canonical file URL, so dedupe and names stay stable
    # while the signed link changes from one API call to the next
    assert urls == [FILE_URL]
    assert downloader.pawchive_temp_urls[FILE_URL] == TEMP_URL


def test_an_expired_temp_url_falls_back_to_the_preview(downloader):
    urls = downloader.process_post({"file": _entry(temp_url=TEMP_URL, temp_expires=_in(-1))},
                                   SITE)
    assert urls == [THUMB_URL]
    assert downloader.pawchive_temp_urls == {}


def test_without_a_temp_url_the_preview_is_still_downloaded(downloader):
    assert downloader.process_post({"file": _entry()}, SITE) == [THUMB_URL]


def test_attachments_get_their_temp_url_too(downloader):
    post = {"file": {}, "attachments": [_entry(temp_url=TEMP_URL, temp_expires=_in(10))]}
    assert downloader.process_post(post, SITE) == [FILE_URL]


def test_files_the_file_host_has_are_untouched(downloader):
    entry = {"name": "a.jpg", "path": PATH}
    assert downloader.process_post({"file": entry}, SITE) == [FILE_URL]
    assert downloader.pawchive_temp_urls == {}


class _Body:
    def __init__(self, data):
        self.data = data
        self.headers = {"content-length": str(len(data))}
        self.status_code = 200

    def iter_content(self, chunk_size=1):
        yield self.data

    def close(self):
        pass


def _serve(downloader, monkeypatch, answers):
    asked = []

    def safe_request(url, **_kwargs):
        asked.append(url)
        data = answers.get(url)
        return _Body(data) if data is not None else None

    monkeypatch.setattr(downloader, "safe_request", safe_request)
    return asked


def test_the_download_requests_the_temp_url(downloader, monkeypatch, isolated_cwd):
    downloader.pawchive_temp_urls[FILE_URL] = TEMP_URL
    asked = _serve(downloader, monkeypatch, {TEMP_URL: b"x" * 405958})

    downloader.process_media_element(FILE_URL, user_id="192363776", post_id="168342743")

    assert asked == [TEMP_URL]
    saved = list((isolated_cwd / "downloads").rglob("*.jpg"))
    assert [p.stat().st_size for p in saved] == [405958]


def test_a_temp_url_that_fails_still_leaves_the_preview(downloader, monkeypatch, isolated_cwd):
    downloader.pawchive_temp_urls[FILE_URL] = TEMP_URL
    asked = _serve(downloader, monkeypatch, {THUMB_URL: b"x" * 58636})

    downloader.process_media_element(FILE_URL, user_id="192363776", post_id="168342743")

    assert asked == [TEMP_URL, THUMB_URL]
    saved = list((isolated_cwd / "downloads").rglob("*.jpg"))
    assert [p.stat().st_size for p in saved] == [58636]
