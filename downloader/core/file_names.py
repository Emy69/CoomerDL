"""
Keeping the name a file had on the site it came from (file naming mode 4).

Those names are not unique the way the other modes are: two posts can both
have an IMG_0001.jpg. So the path is claimed before anything is written, and
a file already sitting under that name only counts as the same file when it
has the same size. Otherwise the new one is saved as "name (2).ext", and so
on, and nothing that is already on disk gets replaced.
"""
import os
import threading

ORIGINAL_NAME_MODE = 4

# Room for " (n)", ".tmp" and a long folder path on Windows.
_MAX_STEM_LENGTH = 180


def clean_original_name(name, sanitize, fallback_extension=""):
    """
    `name` made safe to use as a file name in the download folder, or "" when
    there is nothing usable in it. A name without an extension borrows
    `fallback_extension`, usually the one from the URL.
    """
    name = os.path.basename(str(name or "").replace("\\", "/")).strip()
    if name in ("", ".", ".."):
        return ""

    stem, extension = os.path.splitext(name)
    # Windows drops trailing dots and spaces, which would make two different
    # names point at the same file.
    stem = sanitize(stem).strip().rstrip(". ")
    extension = sanitize(extension).strip() or fallback_extension
    if not stem:
        return ""

    return stem[:_MAX_STEM_LENGTH] + extension


class PathClaims:
    """The paths downloads in progress are going to be saved under."""

    def __init__(self):
        self._lock = threading.Lock()
        self._claimed = set()

    def claim(self, path, size):
        """
        Returns (path, already_there). `path` is free to write to and stays
        claimed until `release`. When already_there is True nothing was
        claimed: a file with that name and `size` bytes is on disk already.
        A size of 0 (unknown) never matches an existing file.
        """
        stem, extension = os.path.splitext(path)
        candidate = path
        number = 1

        with self._lock:
            while True:
                key = os.path.normcase(candidate)
                if key not in self._claimed:
                    if not os.path.exists(candidate):
                        self._claimed.add(key)
                        return candidate, False
                    if size and os.path.isfile(candidate) and os.path.getsize(candidate) == size:
                        return candidate, True

                number += 1
                candidate = f"{stem} ({number}){extension}"

    def release(self, path):
        with self._lock:
            self._claimed.discard(os.path.normcase(path))
