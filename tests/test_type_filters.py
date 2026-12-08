"""
The "download images / videos / compressed" checkboxes (discussion #129).

Coomer, Kemono, Erome and CoomerFans already honoured them. SimpCity was
built with all three hardcoded on and Bunkr never got them, so both always
downloaded everything, including what a SimpCity thread links on Bunkr,
GoonBox or turbo. .webp files were not counted as images either.
"""
import pytest

from app.adapters.downloader_factory import DownloaderFactory
from downloader.downloader import Downloader

SKIP = "SKIPPING_MEDIA_DUE_TO_SETTINGS"


class FakeFrontend:
    def __init__(self, images=True, videos=True, compressed=True):
        self.images, self.videos, self.compressed = images, videos, compressed
        self.log = lambda *args, **kwargs: None
        self.enable_widgets = lambda: None
        self.update_progress = lambda *args, **kwargs: None
        self.update_global_progress = lambda *args, **kwargs: None

    def get_download_images(self):
        return self.images

    def get_download_videos(self):
        return self.videos

    def get_download_compressed(self):
        return self.compressed

    def get_download_folder(self):
        return "downloads"

    def get_max_downloads(self):
        return 1

    def get_tr(self):
        return lambda key, **kwargs: key


def _build(kind, frontend):
    factory = DownloaderFactory(frontend)
    if kind == "simpcity":
        return factory.create_simpcity_downloader()
    if kind == "bunkr":
        return factory.create_bunkr_downloader()
    return factory.create_jpg5_downloader("https://jpg5.su/album/x")


def _watch(downloader):
    downloader.logs = []
    downloader.requested = []
    downloader.log_callback = lambda *args: downloader.logs.append(args[-1])

    def fake_request(url, **kwargs):
        downloader.requested.append(url)
        return None

    downloader.safe_request = fake_request
    return downloader


@pytest.mark.parametrize("kind", ["simpcity", "bunkr"])
def test_factory_passes_the_checkboxes(isolated_cwd, kind):
    downloader = _build(kind, FakeFrontend(images=False, videos=False, compressed=False))
    try:
        assert downloader.download_images is False
        assert downloader.download_videos is False
        assert downloader.download_compressed is False
    finally:
        downloader.executor.shutdown(wait=False)


def test_jpg5_follows_the_images_checkbox(isolated_cwd):
    downloader = _build("jpg5", FakeFrontend(images=False))
    try:
        assert downloader.download_images is False
    finally:
        downloader.executor.shutdown(wait=False)


@pytest.mark.parametrize("kind", ["simpcity", "bunkr"])
def test_unchecked_videos_are_not_requested(isolated_cwd, kind):
    downloader = _watch(_build(kind, FakeFrontend(videos=False)))
    try:
        downloader.process_media_element("https://cdn.example/clip.mp4",
                                         target_folder=str(isolated_cwd))
        assert downloader.requested == []
        assert SKIP in downloader.logs
    finally:
        downloader.executor.shutdown(wait=False)


def test_extension_comes_from_the_name_when_the_link_has_none(isolated_cwd):
    # turbo.cr hands out signed links; the extension is only in the name.
    downloader = _watch(_build("simpcity", FakeFrontend(videos=False)))
    try:
        downloader.process_media_element("https://turbo.example/s/abc123?sig=x",
                                         target_folder=str(isolated_cwd),
                                         forced_filename="clip.mp4")
        assert downloader.requested == []
        assert SKIP in downloader.logs
    finally:
        downloader.executor.shutdown(wait=False)


def test_checked_types_still_download(isolated_cwd):
    downloader = _watch(_build("bunkr", FakeFrontend(videos=False)))
    try:
        downloader.process_media_element("https://cdn.example/photo.jpg",
                                         target_folder=str(isolated_cwd))
        assert downloader.requested == ["https://cdn.example/photo.jpg"]
    finally:
        downloader.executor.shutdown(wait=False)


def test_webp_counts_as_an_image(isolated_cwd, tr):
    downloader = Downloader(download_folder=str(isolated_cwd), tr=tr,
                            download_images=False, max_retries=0)
    try:
        post = {"id": "1", "file": {"path": "/aa/bb/photo.webp"},
                "attachments": [{"path": "/aa/bb/clip.mp4"}]}
        kept = [e["media_url"] for e in downloader._collect_filtered_media([post], "coomer.st")]
        assert kept == ["https://coomer.st/aa/bb/clip.mp4"]
    finally:
        downloader.executor.shutdown(wait=False)
