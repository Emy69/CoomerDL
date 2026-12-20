"""
File naming mode 4: keep the name the file had on the site (issue #86).

The Coomer-style API sends that name next to each file ("name") while the
URL only has the hash, so the app used to save
953daa802e28bfe57d51997d8c8de1dbad35c8f96598d937cf0443d907938a5f.mp4 for what
the creator uploaded as 0i1my06z7ukcblg7bo2gz_source.mp4.

Original names repeat (two posts can both have an IMG_0001.jpg), so in this
mode a file never replaces another one: the same name and size counts as
already downloaded, and anything else gets " (2)".
"""
import os

import pytest

from app.services.download_settings_service import DownloadSettingsService
from downloader.core.base_api_downloader import BaseApiDownloader
from downloader.core.file_names import ORIGINAL_NAME_MODE, PathClaims, clean_original_name
from downloader.downloader import Downloader

SITE = "kemono.cr"
HASH_PATH = "/95/3d/953daa802e28bfe57d51997d8c8de1dbad35c8f96598d937cf0443d907938a5f.mp4"
HASH_URL = "https://kemono.cr" + HASH_PATH
ORIGINAL = "0i1my06z7ukcblg7bo2gz_source.mp4"
BUNKR_URL = (
    "https://c4s5-b.cdn.cr/storage/media/51858954-a8c0-42e9-941c-6d9e3b64f5e0.mp4"
    "?n=Street_Fighter_Chun-Li_4_v2_60.mp4&token=b7ec300d&ex=1789621602"
)


def _sanitize(name):
    return Downloader.sanitize_filename(None, name)


class _Body:
    def __init__(self, data):
        self.data = data
        self.headers = {"content-length": str(len(data))}
        self.status_code = 200
        self.closed = False

    def iter_content(self, chunk_size=1):
        yield self.data

    def close(self):
        self.closed = True


def _serve(downloader, monkeypatch, answers):
    """Answer each URL with its bytes; keep the responses to check them later."""
    sent = []

    def safe_request(url, **_kwargs):
        body = _Body(answers[url])
        sent.append(body)
        return body

    monkeypatch.setattr(downloader, "safe_request", safe_request)
    return sent


@pytest.fixture
def coomer(isolated_cwd, tr):
    instance = Downloader(download_folder=str(isolated_cwd / "downloads"), tr=tr,
                          max_retries=0, rate_limit_interval=0)
    instance.file_naming_mode = ORIGINAL_NAME_MODE
    instance.logs = []
    instance.log_callback = lambda *args: instance.logs.append(args[-1])
    yield instance
    instance.executor.shutdown(wait=False)


@pytest.fixture
def base(isolated_cwd, tr):
    instance = BaseApiDownloader(download_folder=str(isolated_cwd / "downloads"), tr=tr)
    instance.file_naming_mode = ORIGINAL_NAME_MODE
    yield instance
    instance.executor.shutdown(wait=False)


# ── Cleaning the name ────────────────────────────────────────────────────────
@pytest.mark.parametrize("name,expected", [
    (ORIGINAL, ORIGINAL),
    ("../../../Windows/evil.mp4", "evil.mp4"),
    ("folder\\inside\\clip.mp4", "clip.mp4"),
    ('what?: "a" <b>|c*.jpg', 'what__ _a_ _b__c_.jpg'),
    ("trailing dots... .jpg", "trailing dots.jpg"),
])
def test_names_are_made_safe(name, expected):
    assert clean_original_name(name, _sanitize) == expected


def test_a_name_without_an_extension_borrows_one():
    assert clean_original_name("IMG_0001", _sanitize, ".jpg") == "IMG_0001.jpg"


@pytest.mark.parametrize("name", [None, "", ".", "..", "...", "/"])
def test_nothing_usable_gives_an_empty_name(name):
    assert clean_original_name(name, _sanitize, ".jpg") == ""


def test_very_long_names_are_shortened_but_keep_the_extension():
    name = clean_original_name("a" * 400 + ".mp4", _sanitize)
    assert name.endswith(".mp4")
    assert len(name) < 200


# ── Claiming the path ────────────────────────────────────────────────────────
def test_a_free_path_is_claimed_as_is(tmp_path):
    path = str(tmp_path / "IMG_0001.jpg")
    assert PathClaims().claim(path, 10) == (path, False)


def test_a_path_being_downloaded_is_not_handed_out_twice(tmp_path):
    claims = PathClaims()
    path = str(tmp_path / "IMG_0001.jpg")

    claims.claim(path, 10)

    assert claims.claim(path, 10) == (str(tmp_path / "IMG_0001 (2).jpg"), False)
    assert claims.claim(path, 10) == (str(tmp_path / "IMG_0001 (3).jpg"), False)


def test_a_released_path_can_be_claimed_again(tmp_path):
    claims = PathClaims()
    path = str(tmp_path / "IMG_0001.jpg")

    claims.claim(path, 10)
    claims.release(path)

    assert claims.claim(path, 10) == (path, False)


def test_a_file_with_the_same_name_and_size_is_already_there(tmp_path):
    path = tmp_path / "IMG_0001.jpg"
    path.write_bytes(b"x" * 10)

    assert PathClaims().claim(str(path), 10) == (str(path), True)


def test_a_different_file_under_the_same_name_is_left_alone(tmp_path):
    path = tmp_path / "IMG_0001.jpg"
    path.write_bytes(b"x" * 10)

    assert PathClaims().claim(str(path), 11) == (str(tmp_path / "IMG_0001 (2).jpg"), False)


def test_an_unknown_size_never_matches_an_existing_file(tmp_path):
    path = tmp_path / "IMG_0001.jpg"
    path.write_bytes(b"")

    assert PathClaims().claim(str(path), 0) == (str(tmp_path / "IMG_0001 (2).jpg"), False)


# ── Picking the name ─────────────────────────────────────────────────────────
def test_the_name_comes_from_the_api(coomer):
    urls = coomer.process_post({"file": {"name": ORIGINAL, "path": HASH_PATH}}, SITE)

    assert urls == [HASH_URL]
    assert coomer.get_filename(HASH_URL, post_id="7", post_name="My Post") == ORIGINAL


def test_attachments_keep_their_names_too(coomer):
    post = {"file": {}, "attachments": [{"name": "set 1.jpg", "path": "/aa/bb/one.jpg"},
                                        {"name": "set 2.jpg", "path": "/aa/bb/two.jpg"}]}

    urls = coomer.process_post(post, SITE)

    assert [coomer.get_filename(u) for u in urls] == ["set 1.jpg", "set 2.jpg"]


def test_without_a_name_the_file_id_is_used(coomer):
    coomer.process_post({"file": {"path": HASH_PATH}}, SITE)

    assert coomer.get_filename(HASH_URL) == os.path.basename(HASH_PATH)


def test_the_other_modes_are_unchanged(coomer):
    coomer.process_post({"file": {"name": ORIGINAL, "path": HASH_PATH}}, SITE)
    coomer.file_naming_mode = 0

    assert coomer.get_filename(HASH_URL) == os.path.basename(HASH_PATH).replace(".mp4", "_1.mp4")


def test_other_sites_use_the_name_the_host_sends(base):
    assert base.get_filename(BUNKR_URL) == "Street_Fighter_Chun-Li_4_v2_60.mp4"


def test_the_setting_is_offered():
    service = DownloadSettingsService()

    assert "Original File Name" in service.get_naming_options()
    assert service.get_naming_label_from_setting(4) == "Original File Name"
    assert service.parse_form_values(3, "default", 3, 2.0, "Original File Name", 1)[
        "file_naming_mode"] == ORIGINAL_NAME_MODE


# ── Downloading ──────────────────────────────────────────────────────────────
def _images(root):
    return {p.name: p.read_bytes() for p in (root / "downloads").rglob("*.jpg")}


def test_two_files_with_the_same_name_are_both_kept(coomer, monkeypatch, isolated_cwd):
    post_a = {"file": {"name": "IMG_0001.jpg", "path": "/aa/bb/first.jpg"}}
    post_b = {"file": {"name": "IMG_0001.jpg", "path": "/cc/dd/second.jpg"}}
    first, second = coomer.process_post(post_a, SITE) + coomer.process_post(post_b, SITE)
    _serve(coomer, monkeypatch, {first: b"first", second: b"second!"})

    coomer.process_media_element(first, user_id="creator", post_id="1")
    coomer.process_media_element(second, user_id="creator", post_id="2")

    assert _images(isolated_cwd) == {"IMG_0001.jpg": b"first", "IMG_0001 (2).jpg": b"second!"}


def test_a_file_already_in_the_folder_is_not_downloaded_again(coomer, monkeypatch, isolated_cwd):
    (url,) = coomer.process_post({"file": {"name": "IMG_0001.jpg", "path": "/aa/bb/x.jpg"}}, SITE)
    folder = isolated_cwd / "downloads" / "creator" / "images"
    folder.mkdir(parents=True)
    (folder / "IMG_0001.jpg").write_bytes(b"saved from the site")
    sent = _serve(coomer, monkeypatch, {url: b"saved from the site"})

    coomer.process_media_element(url, user_id="creator", post_id="1")

    assert _images(isolated_cwd) == {"IMG_0001.jpg": b"saved from the site"}
    assert sent[0].closed, "the body is not read"
    assert "FILE_SAME_NAME_AND_SIZE_SKIPPING" in coomer.logs
    # remembered, so the next run skips it without asking the site
    assert coomer.download_cache[url][0] == str(folder / "IMG_0001.jpg")


def test_a_different_file_in_the_folder_is_never_replaced(coomer, monkeypatch, isolated_cwd):
    (url,) = coomer.process_post({"file": {"name": "IMG_0001.jpg", "path": "/aa/bb/x.jpg"}}, SITE)
    folder = isolated_cwd / "downloads" / "creator" / "images"
    folder.mkdir(parents=True)
    (folder / "IMG_0001.jpg").write_bytes(b"something else")
    _serve(coomer, monkeypatch, {url: b"the new file"})

    coomer.process_media_element(url, user_id="creator", post_id="1")

    assert _images(isolated_cwd) == {"IMG_0001.jpg": b"something else",
                                     "IMG_0001 (2).jpg": b"the new file"}


def test_the_claim_is_released_after_the_download(coomer, monkeypatch, isolated_cwd):
    (url,) = coomer.process_post({"file": {"name": "IMG_0001.jpg", "path": "/aa/bb/x.jpg"}}, SITE)
    _serve(coomer, monkeypatch, {url: b"data"})

    coomer.process_media_element(url, user_id="creator", post_id="1")

    assert coomer.path_claims._claimed == set()


def test_other_sites_do_not_replace_files_either(base, monkeypatch, isolated_cwd):
    folder = isolated_cwd / "downloads" / "album" / "images"
    folder.mkdir(parents=True)
    (folder / "photo.jpg").write_bytes(b"something else")
    url = "https://img1.coomerfans.com/abc/photo.jpg"
    _serve(base, monkeypatch, {url: b"the new file"})

    base.process_media_element(url, user_id="album")

    assert _images(isolated_cwd) == {"photo.jpg": b"something else",
                                     "photo (2).jpg": b"the new file"}
