[🏠 README](../README.md) · [Install](install.md) · [GUI guide](gui-guide.md) · [GUI reference](gui-reference.md) · [Command line](command-line.md) · [Docker](docker.md) · [PostgreSQL](postgresql.md) · [Plugins](plugins.md) · [Versions](versions.md) · [Troubleshooting](troubleshooting.md)

---

# Command line

Every option and command `ofscraper` takes, with an example for each, for OF-Scraper 3.20.3 with the GUI patch. `ofscraper --help` and `ofscraper <command> --help` print the same options in the terminal.

The usernames in the examples (`creator_a`, `creator_b`) are placeholders: use your own creators' names.

## Contents

- [How options are written](#how-options-are-written)
- [Common examples](#common-examples)
- [Options with `--gui`](#options-with---gui)
- [Main program options](#main-program-options)
  - [Program](#program)
  - [Logging](#logging)
  - [Download](#download)
  - [Media filters](#media-filters)
  - [File names](#file-names)
  - [Post filters](#post-filters)
  - [Automation](#automation)
  - [Choosing creators](#choosing-creators)
  - [Creator filters](#creator-filters)
  - [Creator filters by price and date](#creator-filters-by-price-and-date)
  - [Creator order](#creator-order)
  - [Search and processing](#search-and-processing)
  - [Scripts](#scripts)
  - [Advanced](#advanced)
- [Commands](#commands)
  - [`manual`](#manual)
  - [`msg_check`, `post_check`, `story_check`, `paid_check`](#check-commands)
  - [`metadata`](#metadata)
  - [`db`](#db)
  - [`live_tui`](#live_tui)
- [Tools](#tools)

## How options are written

- **Short and long names do the same thing.** `-o` is `--posts`, `-u` is `--username`. Many options have several long names too (`--user`, `--users`, `--usernames`); the tables list the main ones.
- **Lists:** separate the values with commas and no spaces (`-o timeline,messages`), repeat the option (`-o timeline -o messages`), or put them in quotes with spaces (`-o "timeline messages"`). `-o timeline messages` without quotes fails (*No such command 'messages'*), and so does `-o "timeline, messages"`.
- **Area and type names** aren't case-sensitive: `-o timeline` and `-o Timeline` are the same.
- **Leaving an area out:** put a minus in front of it. `-o all,-messages` is every area except Messages.
- **Dates:** `YYYY-MM-DD`, `MM/DD/YYYY`, or a relative date in quotes such as `"3 weeks ago"`. A date without a time means the start of that day.
- **Sizes:** a number of bytes or a size with a unit: `500KB`, `10MB`, `2GB`.
- **Only / skip pairs:** some filters are two flags for one setting, e.g. `--promo-only` and `--promo-skip`. Give one of them, or neither for no filter.
- **Options and `config.json`:** many options override a `config.json` setting for one run only; they never change the file.
- **Commands** go after the program name, with their options after them: `ofscraper metadata -md check -u creator_a`.

## Common examples

```bash
# Download new timeline and message videos from one creator
ofscraper -a download -u creator_a -o timeline,messages -mt videos

# Everything from two creators, posted since December 1st
ofscraper -a download -u creator_a,creator_b -o all --after 2026-12-01

# Every creator on a list, skipping one of them
ofscraper -a download -ul favourites -eu creator_b -o all

# Download again what was already downloaded, in a date range
ofscraper -a download -u creator_a -o timeline --force-all --after 2026-01-01 --before 2026-03-31

# See what a run would download without downloading anything
ofscraper -a download -u creator_a -o all --dry-run

# Like the last week's timeline posts
ofscraper -a like -u creator_a -la timeline --after "1 week ago"

# Run every 2 hours with a Discord summary each time
ofscraper -a download -u ALL -o all -d 120 -dc SUMMARY

# Open the GUI with dates and areas already set
ofscraper --gui -u creator_a -o timeline,messages --after 2026-12-01 --before 2026-12-31
```

## Options with `--gui`

`ofscraper --gui` takes the same options. At launch, those with a GUI control set it (the command line wins over saved settings); the others still apply to every scrape in the session and are listed on the Areas page. See [Setting GUI options from the command line](gui-guide.md#setting-gui-options-from-the-command-line). If the options name creators, an action and areas, the scrape starts on its own ([CLI auto-start](gui-guide.md#cli-auto-start)).

The **With `--gui`** column in the tables below says which:

- **Sets *control*:** the option sets that GUI control at launch.
- **Applies:** no GUI control; the option applies to each scrape in the session and is listed under the Areas page title.
- **At launch:** chooses how the program starts (config, profile, site).
- **—:** not used by the GUI.

## Main program options

The main program is `ofscraper` with no command. Without `--action`, `--daemon` or `--scrape-paid` it opens the menu in the terminal.

### Program

| Option | What it does | Example | With `--gui` |
|---|---|---|---|
| `-v`, `--version` | Print the version and exit | `ofscraper -v` | — |
| `-cg`, `--config` | Use another config file or folder | `ofscraper -cg ~/ofscraper-test/config.json` | At launch |
| `-r`, `--profile` | Use another profile (otherwise `main_profile` from `config.json`) | `ofscraper -r second_profile -a download -u creator_a -o all` | At launch |
| `--site` | `onlyfans` or `fansly` for this run (otherwise the profile's `site.json`; OnlyFans by default) | `ofscraper --site fansly -a download -u creator_a -o all` | At launch: opens that site's tab |
| `--env-files` | Load settings from an environment file (`.env`, `.yaml`/`.yml` or `.json`); give it more than once, later files win | `ofscraper --env-files ~/ofscraper.env -a download -u creator_a -o all` | At launch |
| `--gui` | Open the GUI instead of the terminal menu | `ofscraper --gui` | — |

### Logging

| Option | What it does | Example | With `--gui` |
|---|---|---|---|
| `-p`, `--output` | Console output level: `PROMPT`, `LOW`, `NORMAL`, `DEBUG` | `ofscraper -p DEBUG -a download -u creator_a -o all` | — |
| `-nl`, `--no-live-screen` (`--no-rich`) | Turn off the live progress display | `ofscraper -nl -a download -u creator_a -o all` | — |
| `-dc`, `--discord` | Discord log level: `OFF`, `SUMMARY` (one message per run or daemon pass), `LOW`, `NORMAL`. Needs a webhook in `config.json` | `ofscraper -dc SUMMARY -a download -u creator_a -o all` | Sets **Discord updates** and level |
| `-l`, `--log` | Log file level: `OFF`, `LOW`, `NORMAL`, `DEBUG`, `TRACE` | `ofscraper -l DEBUG -a download -u creator_a -o all` | At launch |
| `-dp`, `--discord-ping` (`--daemon-ping`) | In daemon mode, add `@here` to the Discord message when something new was downloaded | `ofscraper -d 60 -dc SUMMARY -dp -a download -u ALL -o all` | Sets the daemon **Discord ping** |

### Download

| Option | What it does | Example | With `--gui` |
|---|---|---|---|
| `-ar`, `--no-auto-resume` | Delete leftover `.part` files instead of resuming them | `ofscraper -ar -a download -u creator_a -o all` | Applies |
| `-db`, `--downloadbars` | Show a progress bar for each download | `ofscraper -db -a download -u creator_a -o all` | Applies |
| `-sd`, `--sem` (`--download-sem`) | Downloads at the same time (overrides `download_sems` in `config.json`) | `ofscraper -sd 8 -a download -u creator_a -o all` | Applies |
| `-dl`, `--download-limit` | Maximum download speed per second | `ofscraper -dl 5MB -a download -u creator_a -o all` | Applies |
| `-ad`, `--allow-dupes`, `--no-allow-dupes` | Download media that's in several posts once per post, not once | `ofscraper -ad -a download -u creator_a -o all` | Sets **Allow duplicates** |
| `--skip-purchased-dupes` | With `--allow-dupes`, skip the Purchased copy of media that's also in another post | `ofscraper -ad --skip-purchased-dupes -a download -u creator_a -o all` | Applies |
| `--nfo` | Write an `.nfo` file (caption, date, creator) next to each downloaded video, for Jellyfin, Kodi and Emby (3.19.0; also `manual`) | `ofscraper --nfo -a download -u creator_a -o all` | Applies (**Write .nfo Files for Videos** in Configuration saves it) |

### Media filters

| Option | What it does | Example | With `--gui` |
|---|---|---|---|
| `-q`, `--quality` | Lowest video quality to accept: `240`, `720` or `source` | `ofscraper -q 720 -a download -u creator_a -o all` | Sets **Video quality** |
| `-mt`, `--mediatype` | Only these types: `videos`, `images`, `audios` | `ofscraper -mt videos,images -a download -u creator_a -o all` | Sets the **Media Types** ticked |
| `-sx`, `--size-max` | Leave out files larger than this | `ofscraper -sx 2GB -a download -u creator_a -o all` | Applies |
| `-sm`, `--size-min` | Leave out files smaller than this | `ofscraper -sm 100KB -a download -u creator_a -o all` | Applies |
| `-lx`, `--length-max` | Longest video, in seconds | `ofscraper -lx 600 -mt videos -a download -u creator_a -o all` | Applies |
| `-lm`, `--length-min` | Shortest video, in seconds | `ofscraper -lm 30 -mt videos -a download -u creator_a -o all` | Applies |
| `-mid`, `--media-id` | Only these media ids | `ofscraper -mid 1234567890 -a download -u creator_a -o all` | Applies |
| `-mxc`, `--max-media-count` | At most this many media per creator | `ofscraper -mxc 50 -a download -u creator_a -o timeline` | Applies |
| `-mst`, `--media-sort` | Order media before downloading: `date`, `filename`, `text` or `random` | `ofscraper -mst date -a download -u creator_a -o all` | Applies |
| `-mdc`, `--media-desc` | Reverse that order | `ofscraper -mst date -mdc -a download -u creator_a -o all` | Applies |
| `-e`, `--force-all` (`--dupe`) | Download even what the database says is already downloaded | `ofscraper -e -a download -u creator_a -o timeline` | Applies |
| `-eq`, `--force-model-unique` | Only media whose id isn't in this creator's database yet | `ofscraper -eq -a download -u creator_a -o all` | Applies |
| `-be`, `--before` | Only posts at or before this date | `ofscraper --before 2026-06-30 -a download -u creator_a -o all` | Sets **Before** |
| `-af`, `--after` | Only posts at or after this date | `ofscraper --after "2 weeks ago" -a download -u creator_a -o all` | Sets **After** |
| `-rd`, `--redownload` | Scan everything and download it all again (`--force-all` with no date limits) | `ofscraper -rd -a download -u creator_a -o messages` | Applies (the GUI's date range still limits it) |

### File names

| Option | What it does | Example | With `--gui` |
|---|---|---|---|
| `-g`, `--original` | Don't shorten long paths | `ofscraper -g -a download -u creator_a -o all` | Applies |
| `-sr`, `--space-replacer` | Character to put in place of spaces | `ofscraper -sr _ -a download -u creator_a -o all` | Applies |
| `-tl`, `--textlength` | Longest `{text}` in file names, in words or letters (see `--text-type`) | `ofscraper -tl 10 -a download -u creator_a -o all` | Applies |
| `-tt`, `--text-type` | Measure `--textlength` in `word` or `letter` | `ofscraper -tl 40 -tt letter -a download -u creator_a -o all` | Applies |

### Post filters

| Option | What it does | Example | With `--gui` |
|---|---|---|---|
| `-o`, `--posts` | Areas to scrape: `all`, `profile`, `timeline`, `pinned`, `archived`, `highlights`, `stories`, `messages`, `purchased`, `streams`, `labels`. `all` leaves out Labels; `labels+` or `labels*` is everything with Labels | `ofscraper -a download -u creator_a -o timeline,pinned,messages` | Sets the **Content Areas** ticked |
| `-da`, `--download-area` | Areas for downloading, over `--posts` | `ofscraper -a download,like -u creator_a -da all -la timeline` | Sets the **Content Areas** ticked |
| `-la`, `--like-area` | Areas for liking or unliking, over `--posts`: `all`, `timeline`, `pinned`, `archived`, `streams`, `labels` | `ofscraper -a like -u creator_a -la timeline,pinned` | Sets the **Content Areas** ticked (like/unlike) |
| `-to`, `--protected-only` / `-no`, `--normal-only` | Only DRM-protected media, or only media without DRM | `ofscraper -to -a download -u creator_a -o all` | Applies |
| `-pd`, `--post-id` | Only these post ids | `ofscraper -pd 1234567890 -a download -u creator_a -o timeline` | Applies |
| `-xc`, `--max-post-count` | Same setting as `--max-media-count` | `ofscraper -xc 20 -a download -u creator_a -o timeline` | Applies |
| `-pst`, `--post-sort` | Order posts before liking or unliking (`date`) | `ofscraper -pst date -a like -u creator_a -la timeline` | Applies |
| `-pdc`, `--post-desc` | Reverse that order | `ofscraper -pst date -pdc -a like -u creator_a -la timeline` | Applies |
| `-ft`, `--filter` | Only posts whose text matches this regular expression (case-sensitive if it has capitals) | `ofscraper -ft "beach" -a download -u creator_a -o timeline` | Applies |
| `-nf`, `--neg-filter` | Leave out posts whose text matches this regular expression | `ofscraper -nf "promo" -a download -u creator_a -o timeline` | Applies |
| `-ba`, `--block-ads` | Leave out posts with common advertising words | `ofscraper -ba -a download -u creator_a -o timeline` | Applies |
| `-lb`, `--label` | Only posts with this label | `ofscraper -lb vacation -a download -u creator_a -o labels` | Applies |
| `-mm`, `--mass-only` / `-ms`, `--mass-skip` | Only, or no, mass messages and promos | `ofscraper -ms -a download -u creator_a -o messages` | Applies |
| `-ok`, `--only-timed` / `-sk`, `--skip-timed` | Only, or no, temporary (timed) posts | `ofscraper -sk -a download -u creator_a -o timeline` | Applies |
| `-sp`, `--scrape-paid` | Scrape the whole paid content page, all creators (can take a very long time). With `--username` (3.19.0), only those creators' purchases are read | `ofscraper -sp -a download` | Sets **Scrape paid** |
| `--list-paid-creators` | Print every creator you bought from (OnlyFans), with account id and counts, then exit (3.19.0) | `ofscraper --list-paid-creators` | — (Tools page: **List creators I bought from**) |
| `-t`, `--text` | Also save post text as `.txt` files | `ofscraper -t -a download -u creator_a -o timeline` | Sets **Include Post Text** |
| `-tx`, `--text-only` | Save only post text, no media | `ofscraper -tx -a download -u creator_a -o timeline` | Applies |

### Automation

| Option | What it does | Example | With `--gui` |
|---|---|---|---|
| `-a`, `--action` | What to do: `download`, `like`, `unlike`, or `download` with one of the other two (`like` and `unlike` can't be combined) | `ofscraper -a download,like -u creator_a -o timeline` | Sets the action on the Action page |
| `--dry-run` | Scan and report how many files a download would get, without downloading or changing anything | `ofscraper --dry-run -a download -u creator_a -o all` | Sets **Dry run** |
| `--dry-run-json` | Also write the dry run's report to a JSON file (implies `--dry-run`) | `ofscraper --dry-run-json report.json -a download -u creator_a -o all` | Applies |
| `-d`, `--daemon` | Run again every this many minutes | `ofscraper -d 180 -a download -u ALL -o all` | Sets **Daemon** and its interval |
| `--daemon-jitter` | Add up to this many random minutes to each daemon interval | `ofscraper -d 180 --daemon-jitter 20 -a download -u ALL -o all` | Applies |
| `--profiles` | Run these profiles one after another on each daemon pass | `ofscraper -d 120 --profiles main_profile,second_profile -a download -u ALL -o all` | — |
| `--live` | Record the selected creators who are live right now, then go on with the run (OnlyFans needs the optional live install) | `ofscraper --live -u creator_a` | — |
| `--live-watch` | Keep checking who is live and record them; with `--daemon`, beside the scheduled scrapes | `ofscraper --live-watch -u creator_a,creator_b` | — |
| `--live-interval` | Seconds between live checks (default 60) | `ofscraper --live-watch --live-interval 120 -u creator_a` | — |
| `--live-jitter` | Up to this many random extra seconds per check (default 10) | `ofscraper --live-watch --live-jitter 30 -u creator_a` | — |
| `--live-max` | Most livestreams recorded at once (default 2) | `ofscraper --live-watch --live-max 4 -u ALL` | — |
| `--live-chat` | Fansly only: also save the livestream chat to a `.jsonl` file | `ofscraper --site fansly --live-watch --live-chat -u creator_a` | — |
| `--refresh-users` (`--daemon-pull`) | Load the creator list again on each daemon or live pass | `ofscraper -d 120 --refresh-users -a download -u ALL -o all` | Sets daemon **Refresh the creator list** |

### Choosing creators

| Option | What it does | Example | With `--gui` |
|---|---|---|---|
| `-u`, `--username` | These creators; `ALL` for every subscription | `ofscraper -a download -u creator_a,creator_b -o all` | Loads only these creators, ticked |
| `-eu`, `--excluded-username` | Leave these creators out (over `--username`); also skipped by `--scrape-paid` | `ofscraper -a download -u ALL -eu creator_b -o all` | Applies |
| `-ul`, `--user-list` (`-ml`, `--my-list` on Fansly) | Only the creators on these lists | `ofscraper -a download -ul favourites,close -o all` | Sets **User Lists** |
| `-bl`, `--blacklist` | Leave out the creators on these lists | `ofscraper -a download -u ALL -bl paused -o all` | Applies |

### Creator filters

| Option | What it does | Example | With `--gui` |
|---|---|---|---|
| `-cp`, `--current-price` | `paid` or `free`, by the current price (subscription, claimable promo, or regular price) | `ofscraper -cp free -a download -u ALL -o all` | Applies |
| `-rp`, `--renewal-price` | `paid` or `free`, by the renewal price | `ofscraper -rp paid -a download -u ALL -o all` | Applies |
| `-gp`, `--regular-price` | `paid` or `free`, by the regular price | `ofscraper -gp free -a download -u ALL -o all` | Applies |
| `-pp`, `--promo-price` | `paid` or `free`, by the lowest promo price, claimable or not | `ofscraper -pp free -a download -u ALL -o all` | Applies |
| `-lo`, `--last-seen-only` / `-ls`, `--last-seen-skip` | Only creators who show, or hide, when they were last seen | `ofscraper -lo -a download -u ALL -o all` | Sets Select Models **Last Seen** |
| `-fo`, `--free-trial-only` / `-fs`, `--free-trial-skip` | Only, or no, creators with a free trial (normally paid) | `ofscraper -fo -a download -u ALL -o all` | Sets Select Models **Free Trial** |
| `-po`, `--promo-only` / `-psk`, `--promo-skip` | Only, or no, creators with a promo you can claim | `ofscraper -po -a download -u ALL -o all` | Sets Select Models **Promo** |
| `-ao`, `--all-promo-only` / `--all-promo-skip` | Only, or no, creators with any promo | `ofscraper --all-promo-skip -a download -u ALL -o all` | Applies |
| `-ts`, `--active-subscription` / `-es`, `--expired-subscription` | Only active, or only expired, subscriptions | `ofscraper -es -a download -u ALL -o purchased` | Sets Select Models **Status** |
| `-ro`, `--renew-on` / `-rf`, `--renew-off` | Only creators with auto-renew on, or off | `ofscraper -ro -a download -u ALL -o all` | Sets Select Models **Renewal** |

### Creator filters by price and date

| Option | What it does | Example | With `--gui` |
|---|---|---|---|
| `-cpn`, `--current-price-min` / `-cpm`, `--current-price-max` | Current price at least / at most | `ofscraper -cpn 5 -cpm 15 -a download -u ALL -o all` | Sets Select Models **Price Range** |
| `-rpn`, `--renewal-price-min` / `-rpm`, `--renewal-price-max` | Renewal price at least / at most | `ofscraper -rpm 10 -a download -u ALL -o all` | Applies |
| `-gpn`, `--regular-price-min` / `-gpm`, `--regular-price-max` | Regular price at least / at most | `ofscraper -gpn 1 -a download -u ALL -o all` | Applies |
| `-ppn`, `--promo-price-min` / `-ppm`, `--promo-price-max` | Lowest promo price at least / at most | `ofscraper -ppm 5 -a download -u ALL -o all` | Applies |
| `-lsa`, `--last-seen-after` / `-lsb`, `--last-seen-before` | Last seen at or after / at or before a date | `ofscraper -lsa "1 month ago" -a download -u ALL -o all` | Applies |
| `-ea`, `--expired-after` / `-eb`, `--expired-before` | Subscription ends (or renews) at or after / at or before a date | `ofscraper -eb 2026-12-31 -a download -u ALL -o all` | Applies |
| `-sa`, `--subscribed-after` / `-sb`, `--subscribed-before` | Subscribed after / at or before a date | `ofscraper -sa 2026-01-01 -a download -u ALL -o all` | Applies |

### Creator order

| Option | What it does | Example | With `--gui` |
|---|---|---|---|
| `-st`, `--sort` | Order creators by `name`, `subscribed`, `expired`, `current-price`, `renewal-price`, `regular-price`, `promo-price` or `last-seen` | `ofscraper -st subscribed -a download -u ALL -o all` | Sets Select Models **Sort by** |
| `-ds`, `--desc` | Reverse that order | `ofscraper -st current-price -ds -a download -u ALL -o all` | Sets Select Models **Descending** |

### Search and processing

| Option | What it does | Example | With `--gui` |
|---|---|---|---|
| `-uf`, `--users-first` | Scrape every creator first, then download, rather than one creator at a time | `ofscraper -uf -a download -u ALL -o all` | Applies |
| `-fi`, `--username-individual-search` / `-fl`, `--username-list-search` | How `--username` finds creators: look each one up (`-fi`), or load your subscriptions and pick them (`-fl`). Without either, it chooses by how many names you give | `ofscraper -fl -a download -u creator_a,creator_b -o all` | Applies |

### Scripts

Each takes the path of a script to run, for this run in place of the one set in `config.json` (in the GUI: [Configuration → Scripts](gui-reference.md#config-scripts)).

| Option | What it does | Example | With `--gui` |
|---|---|---|---|
| `-aas`, `--after-action-script` | Run after each creator's action finishes | `ofscraper -aas ~/scripts/after_action.py -a download -u creator_a -o all` | Applies |
| `-ns`, `--naming-script` | Script that makes each file's final name or path | `ofscraper -ns ~/scripts/naming.py -a download -u creator_a -o all` | Applies |
| `-ps`, `--post-script` | Run once after every creator is done | `ofscraper -ps ~/scripts/finished.sh -a download -u ALL -o all` | Applies |
| `--alert-script` | Run when something needs a person: login rejected, disk full, a daemon pass failing | `ofscraper --alert-script ~/scripts/alert.sh -d 120 -a download -u ALL -o all` | Applies |
| `-adl`, `--after-download-script` | Run after each download | `ofscraper -adl ~/scripts/after_download.py -a download -u creator_a -o all` | Applies |
| `-sdl`, `--skip-download-script` | Script that decides whether to skip a download | `ofscraper -sdl ~/scripts/skip.py -a download -u creator_a -o all` | Applies |
| `--retry-permanent-skips` | Ask the skip script again about files it skipped for good | `ofscraper -sdl ~/scripts/skip.py --retry-permanent-skips -a download -u creator_a -o all` | Applies |

### Advanced

| Option | What it does | Example | With `--gui` |
|---|---|---|---|
| `-nc`, `--no-cache` | Don't use the cache; scan the API fresh | `ofscraper -nc -a download -u creator_a -o all` | Applies (**Rescrape all** does the same) |
| `-nca`, `--no-api-cache` | Scan the API fresh, but keep other caches | `ofscraper -nca -a download -u creator_a -o all` | Applies |
| `-k`, `--key-mode` | How DRM keys are fetched: `manual` (`cdrm` no longer works) | `ofscraper -k manual -a download -u creator_a -o all` | Applies |
| `-pk`, `--private-key` | Private key file for `manual` key mode | `ofscraper -k manual -pk ~/cdm/private_key.pem -ci ~/cdm/client_id.bin -a download -u creator_a -o all` | Applies |
| `-ci`, `--client-id` | Client id file for `manual` key mode | (see `--private-key`) | Applies |
| `-dr`, `--dynamic-rules` | Source of the request-signing rules: `digitalcriminals`, `datawhores`, `xagler`, `rafa`, `generic` or `manual` | `ofscraper -dr datawhores -a download -u creator_a -o all` | Applies |
| `-up`, `--update-profile` | Fetch creators' profile info fresh instead of from the cache | `ofscraper -up -a download -u creator_a -o profile` | Applies |
| `-al`, `--auth-fail` | Quit when the login fails, instead of asking | `ofscraper -al -d 120 -a download -u ALL -o all` | Applies |
| `--migrate-sqlite-to-postgres` | Copy a `user_data.db` file, or a folder of them, into the PostgreSQL database `OFSC_DATABASE_URL` names, then exit | `ofscraper --migrate-sqlite-to-postgres ~/merged/user_data.db` | — |

## Commands

A command goes right after `ofscraper`. Each takes most of the main program's options (Program, Logging, Download, Media filters, File names, Scripts, Advanced; `metadata`, `db` and `live_tui` also take the creator options). The tables list only what each command adds.

> [!NOTE]
> A few short names mean something else in a command: in `manual`, `msg_check` and `post_check`, `-u` is `--url`; in every command but `metadata`, `db` and `live_tui`, `-fo` is `--force`, not `--free-trial-only`.

### `manual`

Download the posts or media at the URLs (or ids) you give.

| Option | What it does | Example |
|---|---|---|
| `-u`, `--url` | Post URLs or ids, comma-separated. A message: `https://onlyfans.com/my/chats/chat/<creator id>/?firstId=<message id>` (right-click its row in the GUI's table → **Copy link for manual download**). On Fansly: `https://fansly.com/post/<id>` links, post ids, and (3.19.0) `https://fansly.com/messages/<conversation>[/<message>]` links | `ofscraper manual -u https://onlyfans.com/1234567890/creator_a`<br>`ofscraper manual --site fansly -u https://fansly.com/post/123456789012345678` |
| `-f`, `--file` | A file with one URL per line | `ofscraper manual -f ~/urls.txt` |
| `-fo`, `--force` | Fetch the posts from the API again, not from the cache | `ofscraper manual -fo -u https://onlyfans.com/1234567890/creator_a` |

<a id="check-commands"></a>

### `msg_check`, `post_check`, `story_check`, `paid_check`

Show a creator's media in a table (messages, posts, stories and highlights, or purchases), to filter and download from.

| Option | Commands | What it does | Example |
|---|---|---|---|
| `-u`, `--url` | `msg_check`, `post_check` | Creator or chat URLs | `ofscraper post_check -u https://onlyfans.com/creator_a` |
| `-u`, `--username` | `story_check`, `paid_check` | Creators, by username | `ofscraper paid_check -u creator_a` |
| `-f`, `--file` | all | A file with one URL (or, for `story_check` and `paid_check`, one username) per line | `ofscraper story_check -f ~/creators.txt` |
| `-fo`, `--force` | all | Fetch from the API again, not from the cache | `ofscraper msg_check -fo -u https://onlyfans.com/my/chats/chat/1234567890/` |
| `-ucl`, `--unlocked` / `-lc`, `--locked` | all | Only unlocked, or only locked, media in the table | `ofscraper paid_check -ucl -u creator_a` |
| `-dwl`, `--downloaded` / `-ndw`, `--not-downloaded` | all | Only downloaded, or only not-downloaded, media | `ofscraper post_check -ndw -u https://onlyfans.com/creator_a` |
| `-pf`, `--posted-after` / `-pb`, `--posted-before` | all | Only media from posts on or after / on or before a date | `ofscraper post_check -pf 2026-11-01 -u https://onlyfans.com/creator_a` |
| `-ca`, `--check-area` | `post_check` | Areas to check: `all`, `timeline`, `pinned`, `archived`, `streams`, `labels` | `ofscraper post_check -ca timeline,pinned -u https://onlyfans.com/creator_a` |
| `-tls`, `--timeline-strict` | `post_check` | With `timeline`, leave out pinned and archived posts | `ofscraper post_check -ca timeline -tls -u https://onlyfans.com/creator_a` |

### `metadata`

Update creators' databases from the API without downloading. It takes the main program's creator and area options.

| Option | What it does | Example |
|---|---|---|
| `-md`, `--metadata` | `check` refreshes the media details; `update` also sets downloaded and file names from the files on disk; `complete` marks media as downloaded | `ofscraper metadata -md update -u creator_a -o all` |
| `-sp`, `--scrape-paid` | The same modes for the paid content page | `ofscraper metadata -sp check` |
| `-ms`, `--mark-stray` | Mark media in the database that the scan didn't find (within `--after` / `--before`) as locked | `ofscraper metadata -md check -ms -u creator_a -o all` |
| `-an`, `--anon` | Use anonymous credentials (most media is skipped) | `ofscraper metadata -md check -an -u creator_a -o profile` |

### `db`

Print what's in the database as a table, filtered with the creator, area and media options (`-u`, `-o`, `-mt`, sizes, lengths, ids, `-to`/`-no`).

| Option | What it does | Example |
|---|---|---|
| `-dst`, `--db-sort` | Sort by `posted`, `created`, `filename`, `length`, `postid`, `mediaid` or `size` | `ofscraper db -u creator_a -dst size` |
| `-bdc`, `--db-asc` | Sort ascending | `ofscraper db -u creator_a -dst posted -bdc` |
| `-ucl`, `--unlocked` / `-lc`, `--locked` | Only unlocked, or only locked, media | `ofscraper db -u creator_a -lc` |
| `-dwl`, `--downloaded` / `-ndw`, `--not-downloaded` | Only downloaded, or only not-downloaded, media | `ofscraper db -u creator_a -ndw -mt videos` |
| `-pv`, `--preview` / `-npv`, `--no-preview` | Only previews, or no previews | `ofscraper db -u creator_a -npv` |
| `-pf`, `--posted-after` / `-pb`, `--posted-before` | Posted on or after / on or before a date | `ofscraper db -u creator_a -pf 2026-01-01` |
| `-cf`, `--created-after` / `-cb`, `--created-before` | Media created on or after / on or before a date | `ofscraper db -u creator_a -cb 2025-12-31` |
| `-ep`, `--export` | Save the table as a CSV file | `ofscraper db -u creator_a -ep ~/creator_a.csv` |
| `--unmark-permanent-skips` | Let the skip script decide again about the files it skipped for good, among the selected rows | `ofscraper db -u creator_a --unmark-permanent-skips` |

### `live_tui`

A terminal dashboard that watches for livestreams and records them. It takes the creator options and the live options (`--live-interval`, `--live-jitter`, `--live-max`, `--live-chat`, `--refresh-users`).

| Option | What it does | Example |
|---|---|---|
| `--once` (`--live`) | Check once, record whoever is live until they stop, then exit | `ofscraper live_tui --once -u creator_a,creator_b` |
| (none) | Keep checking until you quit | `ofscraper live_tui -u ALL --live-max 3` |

## Tools

Offline tools for the files and databases. They don't take the main program's options; `ofscraper <tool> --help` lists theirs. Without `--apply`, the ones that change things only report what they would do.

| Tool | What it does | Example |
|---|---|---|
| `doctor` | Check the setup and print PASS / WARN / FAIL per check; `--online` also checks the login, PostgreSQL and the signing rules. Options: `--config`, `--profile`, `--site`, `--json`, `--online` | `ofscraper doctor --online` |
| `health` | Say whether an unattended daemon is healthy, from its status file. Options: the status file, `--max-quiet MINUTES` | `ofscraper health --max-quiet 90` |
| `verify` | Check downloaded files against the database: missing, empty, wrong size. `--apply` marks missing and empty ones to download again (with an undo file). Options include `--hash`, `--untracked`, `--reset-size-differs`, `--undo FILE`, `--path-map`, `--sample N`, `--postgres --creator NAME` | `ofscraper verify ~/.config/ofscraper/main_profile/.data` |
| `creator_names` | List and record the usernames each creator account has had. Options: `--all`, `--find NAME`, `--add ID NAME`, `--csv FILE`, `--data-dir`, `--postgres` | `ofscraper creator_names --find creator_a` |
| `move_creator_files` | Move a renamed creator's files to the folder for their current name, and update the database. Options: `--apply`, `--to NAME`, `--path-root`, `--postgres --creator NAME` | `ofscraper move_creator_files path/to/user_data.db --apply` |
| `rename_to_format` | Rename a creator's downloaded files to the current `file_format` and `dir_format` (with an undo file). Options: `--apply`, `--username`, `--config`, `--profile`, `--sample N`, `--undo FILE` | `ofscraper rename_to_format path/to/user_data.db --sample 50` |
| `recover_collisions` | Find media that share one recorded file and mark them to download again. Options: `--apply`, `--undo FILE`, `--path-root`, `--postgres --creator NAME` | `ofscraper recover_collisions path/to/user_data.db` |
| `stash_sync` | Send downloaded media's details from the databases to Stash. Options include `--apply`, `--scan`, `--url`, `--api-key`, `--studio`, `--no-tags`, `--path-map LOCAL=STASH`, `--postgres` (GUI: Tools → **Sync to Stash**) | `ofscraper stash_sync ~/.config/ofscraper/main_profile/.data --apply` |
| `postgres_import` | Copy `user_data.db` files into PostgreSQL. Options: `--apply`, `--skip-bad-files`, `--staging` | `ofscraper postgres_import ~/.config/ofscraper/main_profile/.data --apply` |
| `postgres_export` | Write PostgreSQL's creators back out as `user_data.db` files. Options: `--apply`, `--site` | `ofscraper postgres_export ~/ofscraper-export --apply` |

See [PostgreSQL](postgresql.md) for the database tools, and [Troubleshooting](troubleshooting.md) for `doctor`.
