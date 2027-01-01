"""scan_ads marks the images it moves away in the creator's database.

The databases are in the profile's .data folder by default, not in the
download folder scan_ads scans, so it found none to update: the next scrape
saw the image as missing and downloaded the ad again. --data-dir (which the
GUI's Tools page passes) names the folder of user_data.db files.
"""

import contextlib
import sqlite3
import sys

sys.argv = sys.argv[:1]
import ofscraper.main.open.load  # noqa: E402,F401

import pytest

pytestmark = pytest.mark.unit

import ofscraper.commands.scan_ads as scan_ads  # noqa: E402
import ofscraper.db.operations_.media as media_ops  # noqa: E402


@pytest.fixture
def library(tmp_path, monkeypatch):
    save = tmp_path / "downloads"
    folder = save / "creator_one" / "Posts" / "Images"
    folder.mkdir(parents=True)
    ad = folder / "ad.jpg"
    ad.write_bytes(b"not really an image")
    keep = folder / "photo.jpg"
    keep.write_bytes(b"also not an image")

    data = tmp_path / "profile" / ".data" / "creator_one"
    data.mkdir(parents=True)
    db = data / "user_data.db"
    with contextlib.closing(sqlite3.connect(db)) as conn, conn:
        conn.execute(media_ops.mediaCreate)
        for i, f in enumerate((ad, keep), 1):
            conn.execute(
                "INSERT INTO medias (media_id, post_id, directory, filename, downloaded, model_id)"
                " VALUES (?, ?, ?, ?, 1, 7)",
                (i, i, str(f.parent), f.name),
            )

    monkeypatch.setattr(scan_ads.sticker_ads, "is_sticker_ad", lambda p, **k: p.name == "ad.jpg")
    monkeypatch.setattr(scan_ads.sticker_ads, "is_blurred_preview", lambda p: False)
    return save, tmp_path / "profile" / ".data", db


def _row(db, media_id):
    with contextlib.closing(sqlite3.connect(db)) as conn:
        conn.row_factory = sqlite3.Row
        return dict(conn.execute("SELECT * FROM medias WHERE media_id=?", (media_id,)).fetchone())


def test_a_moved_ad_is_marked_in_a_database_outside_the_download_folder(library):
    save, data_dir, db = library

    assert scan_ads.main([str(save), "--apply", "--data-dir", str(data_dir)]) == 0

    assert not (save / "creator_one" / "Posts" / "Images" / "ad.jpg").exists()
    assert (save / "_quarantined_ads" / "creator_one" / "Posts" / "Images" / "ad.jpg").exists()
    ad = _row(db, 1)
    assert ad["skip_permanent"] == 1 and ad["filename"] is None
    assert _row(db, 2)["filename"] == "photo.jpg"  # the image that isn't an ad


def test_a_preview_changes_nothing(library):
    save, data_dir, db = library

    assert scan_ads.main([str(save), "--data-dir", str(data_dir)]) == 0

    assert (save / "creator_one" / "Posts" / "Images" / "ad.jpg").exists()
    assert _row(db, 1)["filename"] == "ad.jpg"


def test_databases_in_the_download_folder_are_still_found(library):
    save, data_dir, db = library
    moved = save / "creator_one" / "user_data.db"
    db.rename(moved)

    assert scan_ads.main([str(save), "--apply"]) == 0

    assert _row(moved, 1)["skip_permanent"] == 1
