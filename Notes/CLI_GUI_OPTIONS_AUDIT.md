# Command-line options vs the GUI (`ofscraper --gui ...`), v546

All 114 options of the main program (`program.params`), checked against what
the GUI does with them today.

How a command-line value reaches the GUI now:

- **Startup:** `main_window._maybe_autostart_from_cli_args` copies some
  options onto the pages, but only when it can auto-start a scrape (`-u`/`-ul`
  plus areas). Otherwise no page shows them.
- **Scrape start:** `workflow._set_args` writes the page's values into the
  run's arguments, so for options with a GUI control the control wins and the
  command-line value is lost. `--after`, `--no-cache` and `--no-api-cache` are
  restored from the startup arguments (`_baseline_args`) unless the GUI sets
  them.
- **Everything else** is left in the run's arguments, so it applies to the
  scrape without being shown anywhere.

Key:

- **Shown**: the GUI shows it and uses it.
- **Auto-start only**: put on the page only when the scrape auto-starts; lost otherwise.
- **Lost**: the GUI has a control, and at scrape start the control's value replaces the command-line one.
- **Hidden**: the GUI has a control, the command-line value is used, but the control doesn't show it.
- **Pass-through**: no GUI control; the value applies to the scrape, unseen.
- **Config**: a `config.json` setting on the Configuration page; the option overrides it for the run (pass-through).
- **Program**: about starting the program, not a scrape.

## Have a GUI control

| Option | Dest | GUI control | Today |
|---|---|---|---|
| `-a/--action` | actions | Action page radio buttons | Auto-start only |
| `-u/--username` | usernames | Loads only those creators (v544), ticked | Shown |
| `-ul/--user-list` (`-ml`) | userlist | Action page: User Lists | Lost (Next writes the empty box over it); used by auto-start |
| `-eu/--excluded-username` | excluded_username | (scrape-paid exclusions box is separate) | Hidden (kept for the run) |
| `-o/--posts`, `-da/--download-area` | posts, download_area | Areas page: area checkboxes | Auto-start only |
| `-la/--like-area` | like_area | Areas page: area checkboxes (like/unlike) | Auto-start only |
| `-mt/--mediatype` | mediatypes | Areas sidebar: media type checkboxes | Lost |
| `-af/--after` | after | Areas sidebar: After date | Hidden (restored from startup args) |
| `-be/--before` | before | Areas sidebar: Before date | Lost (set to none unless the GUI date is on) |
| `-q/--quality` | quality | Areas page: video quality | Auto-start only |
| `-ad/--allow-dupes` | allow_dupe_downloads | Areas page: Allow duplicates | Auto-start only |
| `--dry-run` | dry_run | Areas page: Dry run | Lost |
| `-sp/--scrape-paid` | scrape_paid | Areas page: Scrape paid | Auto-start only |
| `-t/--text` | text | Areas page: Include Post Text | Hidden (kept unless the box is ticked) |
| `-d/--daemon` | daemon | Areas page: Daemon + interval | Auto-start only |
| `--refresh-users` | refresh_users | Areas page: Refresh the creator list | Auto-start only |
| `-dp/--discord-ping` | discord_ping | Areas page: daemon Discord ping | Auto-start only |
| `-dc/--discord` | discord_level | Areas page: Discord updates + level | Hidden (honoured at scrape); shown on auto-start |
| `-ts`/`-es` (active/expired) | sub_status | Select Models: Status | Not applied to the GUI's list |
| `-ro`/`-rf` (renew on/off) | renewal | Select Models: Renewal | Not applied to the GUI's list |
| `-po`/`-psk` (promo) | promo | Select Models: Promo | Not applied to the GUI's list |
| `-fo`/`-fs` (free trial) | free_trial | Select Models: Free trial | Not applied to the GUI's list |
| `-lo`/`-ls` (last seen) | last_seen | Select Models: Last seen | Not applied to the GUI's list |
| `-st/--sort`, `-ds/--desc` | sort, desc | Select Models: Sort, Descending | Not applied to the GUI's list |
| `-cpn/-cpm` etc. (price ranges) | *_price_min/max | Select Models: one Price min/max | Not applied to the GUI's list |
| `-sr`, `-tl`, `-tt`, `-g` | space_replacer, textlength, text_type, original | Configuration (file options) | Config |
| `-sd/--sem`, `-dl/--download-limit`, `-db/--downloadbars`, `-ar/--no-auto-resume` | download_sem, download_limit, downloadbars, no_auto_resume | Configuration | Config |
| `-k`, `-pk`, `-ci`, `-dr` | key_mode, private_key, client_id, dynamic_rules | Configuration | Config |
| `-aas`, `-ns`, `-ps`, `--alert-script`, `-adl`, `-sdl` | scripts | Configuration → Scripts | Config |
| `-nc/--no-cache`, `-nca/--no-api-cache` | no_cache, no_api_cache | Areas page: Rescrape all (turns both on) | Hidden (restored from startup args) |

## No GUI control (pass-through)

These apply to the scrape but nothing on screen says so:

`--skip-purchased-dupes`, `-sx/-sm` (size), `-lx/-lm` (video length; the
sidebar's length box filters the table, not the scrape), `-mid/--media-id`,
`-pd/--post-id` (the sidebar boxes filter the table), `-mxc`/`-xc` (max
counts), `-mst/-mdc`, `-pst/-pdc` (media and post sort), `-ft/-nf` (text
filters; the sidebar's text box filters the table), `-ba/--block-ads`,
`-lb/--label`, `-mm/-ms` (mass messages), `-ok/-sk` (timed posts),
`-to/-no` (protected or normal only), `-tx/--text-only`, `-e/--force-all`,
`-eq/--force-model-unique`, `-rd/--redownload` (only partly: the GUI resets
its `--before`), `--dry-run-json`, `--daemon-jitter`, `-ao` (all promo),
`-cp/-rp/-gp/-pp` (paid/free price), `-lsb/-lsa`, `-ea/-eb`, `-sa/-sb`
(date filters on creators), `-uf/--users-first`, `-fi/-fl` (username
search), `--retry-permanent-skips`, `-up/--update-profile`,
`-al/--auth-fail`.

## Program (not a scrape setting)

`-v`, `-cg/--config`, `-r/--profile`, `--site`, `--env-files`, `--gui`,
`-p/--output`, `-nl/--no-rich`, `-l/--log`, `--profiles`, `--live`,
`--live-watch`, `--live-interval`, `--live-jitter`, `--live-max`,
`--live-chat`, `--migrate-sqlite-to-postgres`.
