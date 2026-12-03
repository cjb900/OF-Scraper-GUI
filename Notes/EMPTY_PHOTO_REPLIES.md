# Photos that fail with "the server sent an empty reply (200)"

Investigation and fix, 2026-12-02. GUI patch **v540** (empty duplicate copies) and **v541** (optional preview for photos that are gone), OF-Scraper 3.18.2.

## The report

A user (pevand, Discord `#suggestions`) found that some old OnlyFans posts never download completely. On the website, the post's gallery shows the photo, but enlarging one shows *"The image could not be loaded"*. OF-Scraper logs every one of them as:

```
the server sent an empty reply (200), not downloaded
```

The user's log (`ofscraper_main_profile_2026-12-02_20.24.54.log`, Windows, OF-Scraper 3.18.2) was a scrape of one creator (`imamberhahn`), posts from 2017-06-03 to 2018-07-26:

- **78 photos failed in 22 posts; nothing in the run downloaded** (`0 downloads total … 78 failed`).
- All 78 are photos from posts dated **June 2017 to July 2018**.
- Every one failed the same way: OnlyFans' file server (`cdn2.onlyfans.com`) answered **200 OK with `Content-Length: 0`**.

The failing posts are listed in `Available Plugins/imamberhahn_failed_posts.md`.

The suggestion was: when a photo can't be downloaded, save the smaller version the website shows instead.

## What OF-Scraper does with an empty reply

OF-Scraper downloads a photo from the `files.full` link OnlyFans gives for it (`classes/of/media.py`, `_url_quality_picker`). When the reply is 200 but empty, `DownloadManager._check_status` raises *"the server sent an empty reply"*. It must: a 0-byte file would otherwise count as downloaded and the photo would never be tried again.

So OF-Scraper was right to refuse these files. The question was why OnlyFans sends nothing.

## Investigation

The creator is also in the maintainer's subscriptions, so the failing posts were scraped again on the maintainer's account (Linux, "Scrape individual posts by URL or Post ID") to compare.

### 1. It isn't the account, the network or the patch

Post `504144` failed the same way on the maintainer's account: 3 of its photos got the empty reply.

### 2. Each failing photo is listed twice

The creator's database (`user_data.db`, table `medias`) showed that the post has **6 entries for 3 photos**. Each photo appears twice: two media IDs with the **same uploaded file name** (`13511959--upload-…`, `86415399--upload-…`, `48878756--upload-…`).

- One entry of each pair has a real file (about 200 KB) and **downloaded normally**.
- The other is the one that failed. Its link's storage key is **`d41d8cd98f00b204e9800998ecf8427e`**: the **MD5 of an empty file**. OnlyFans names stored files by the MD5 of their content, so OnlyFans itself holds a zero-byte file for that entry.

That is pevand's screenshot: the gallery shows **2/2**, and the second image can't be loaded. It's the empty copy.

### 3. The same pattern with ordinary-looking links

**59 of the 78** failures in pevand's log have the empty-file path (`files/d/d4/d41/…`). The other 19 are in posts **1782227** (15 photos) and **990604** (3 photos), whose links look normal. Scraping those two posts showed the same pattern:

| Post | Entries | Downloaded | Failed | Failed entries whose twin downloaded |
|---|---|---|---|---|
| 504144 | 6 | 3 | 3 | 3 (empty-file hash) |
| 1782227 | 30 | 15 | 15 | 14 |
| 990604 | 8 | 4 | 4 | 4 |

The broken copies in posts 1782227 and 990604 have normal-looking storage keys, but the file server still sends 0 bytes for them. In each pair the working copy is 2–4 MB and downloads fine.

**22 of the 23 failures had a working twin.** For those, nothing is missing: the photo is downloaded through its twin.

### 4. The one photo that really is gone

The exception is **IMG-9295** in post 1782227 (media `11686370`). It has no working copy. Asking OnlyFans for the post directly (a read-only check of every size it lists for that media) gave:

| Size OnlyFans lists | Dimensions | What the file server sends |
|---|---|---|
| `full` | 3272 × 3865 | **nothing** (a range request gets *416 Range Not Satisfiable*: the file is empty) |
| `preview` | 760 × 898 | 284 KB |
| `thumb` | 150 × 150 | 16 KB |

So OnlyFans lost the full-size original of IMG-9295, but still has its smaller copies. The same check showed that a broken copy's preview and its working twin's preview are the same file (217,205 bytes each), which confirms the pairs are the same photo.

### Summary of the cause

- **Most failures:** OnlyFans' post data lists the photo twice, and one copy is an empty file. The real copy downloads. Only the run's numbers are wrong: it reports failures for photos that are downloaded.
- **A few failures:** OnlyFans has no full-size file for the photo and no second copy. Only the smaller preview is left.

Nothing on the user's side (network, login, settings) causes either. Allow duplicates makes no difference: it decides how the **same** media ID is handled across posts, while the twins are **different** media IDs in the **same** post, so both are always tried.

## The fix

### v540: an empty duplicate copy counts as skipped

New file `commands/scraper/actions/download/utils/empty_twins.py`, called at the end of `process_dicts` (`download.py`) after every download of the creator has finished. The GUI, the command line and the check-mode cart all download through `process_dicts`.

For each photo that failed with an empty reply, it looks for a **twin**: another media in the **same post** with the same uploaded file name (the name after OnlyFans' leading number, e.g. `86721513-IMG-9295.jpg` → `IMG-9295.jpg`), downloaded in this run or already marked downloaded in the database.

When there is a twin:

- the run's counts move it from **failed** to **skipped**, so the summary, Discord and History show real numbers;
- it's saved in the database as a **permanent skip** (`skip_permanent`), so later runs leave it out; `--retry-permanent-skips` tries it again;
- the GUI's post-run failure list drops it (an `item_finished` event with result *skipped*);
- the log names both: *"Media 3257654 in post 504144 (…): OnlyFans lists this photo twice and this copy is empty; media 3257651 in the same post is downloaded, so it counts as skipped"*.

It still counts as **failed** when:

- no twin is downloaded (the photo really is missing);
- both copies are empty (neither is the other's working twin);
- the run was cancelled (the check doesn't run then).

The check runs after the creator's downloads end, not at the moment of the failure, because downloads run several at a time and the broken copy can fail before its twin has finished.

**Tested** on the maintainer's account with posts 504144, 1782227 and 990604 on v540:

| | Before (v538) | v540 |
|---|---|---|
| Run totals | 22 failed | **21 skipped, 1 failed** |
| Failure list | 22 entries | **1 entry**: IMG-9295 (no twin) |
| Database | broken copies not downloaded | 21 permanent skips (3 + 14 + 4) |

### v541: optional preview for a photo that's gone

New setting **Configuration → Download → Save Preview When Photo Is Gone**, **off by default** (`download_options.photo_preview_fallback` in `config.json`, or `OFSC_PHOTO_PREVIEW_FALLBACK=true`).

After the v540 twin check, each photo still failed with an empty reply (no downloaded twin) is tried once more with OnlyFans' **preview** link, when the setting is on:

- the file keeps the full-size file's name plus **`_preview`**, so it's never mistaken for the original (`Media.use_preview` in `classes/of/media.py`);
- if it downloads, it counts as downloaded and leaves the failure list, and the log says *"OnlyFans has no full-size file for this photo; saved its preview instead (…)"*;
- if OnlyFans has no preview, or the preview fails too, the photo stays failed;
- photos only, not videos.

It's off by default because a preview is much smaller than the original (IMG-9295: 760 × 898 instead of 3272 × 3865), and not everyone wants lower-resolution files in their collection.

## What users see

- **Before:** a creator with old posts could show dozens of failed photos on every run, and the post-run failure list filled up, although almost all of those photos were downloaded.
- **v540:** the empty duplicate copies show as skipped once and are left out of later runs. Only photos that really are missing stay failed.
- **v541:** with the setting on, those few missing photos are saved as their preview, marked `_preview`.

Troubleshooting entry: *Photos fail with "the server sent an empty reply (200)"* in `docs/troubleshooting.md` (also in the GUI's Help / README).

## Files

| File | Change |
|---|---|
| `commands/scraper/actions/download/utils/empty_twins.py` | New: twin check (`settle`) and preview pass (`save_previews`) |
| `commands/scraper/actions/download/download.py` | Calls both after a creator's downloads (now shipped by the patch) |
| `classes/of/media.py` | `preview_url`, `use_preview`: download the preview, keep the full file's name plus `_preview` |
| `utils/config/data.py`, `utils/config/schema.py`, `utils/settings.py` | The `photo_preview_fallback` setting |
| `gui/dialogs/config_dialog.py` | The checkbox on the Download tab |
| `docs/troubleshooting.md`, `docs/gui-reference.md`, `docs/gui-guide.md` | Documentation |
| `test/unit/test_v540_empty_twin_photos.py`, `test/unit/test_v541_photo_preview_fallback.py` | 23 tests |

## Still to check

- **v541 live:** turn the setting on and scrape post 1782227 again. IMG-9295 should save as a 760 × 898 `_preview` file, with 0 failed.
- **pevand:** a normal scrape of the creator should show the empty copies as skipped once; later runs shouldn't try them again.
