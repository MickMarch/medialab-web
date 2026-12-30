# medialab-web

Browser UI for the medialab suite. A thin client of the
[medialab-orchestrator](https://github.com/MickMarch/medialab-orchestrator)
gateway, beside the Discord bot: the bot keeps notifications and quick search,
this page holds the tables and the buttons. Spec:
[docs/specs/web-ui.md](https://github.com/MickMarch/medialab/blob/main/docs/specs/web-ui.md).

Workspace rules, conventions and the release flow:
[medialab/CLAUDE.md](https://github.com/MickMarch/medialab/blob/main/CLAUDE.md).

## Run

```bash
uv sync --dev
cp .env.example .env   # fill ORCHESTRATOR_API_KEY, WEB_PASSWORD, WEB_SECRET_KEY
uv run medialab-web-dev
uv run pytest
```

## Pages

| Page | Gateway calls | Controls |
|---|---|---|
| `/login` | none | shared password (`WEB_PASSWORD`); signed cookie for `SESSION_MAX_AGE_SECONDS` |
| `/` | - | opens the start page chosen in Settings (Discover by default, kept per browser) |
| `/jobs` | `GET /jobs`, `GET /storage`, `GET /health` | status filter; on a flagged row (FAILED, NEEDS_ATTENTION) the action its `attention_cause` calls for: Redo when the torrent vanished with nothing placed, Retry otherwise, and Dismiss either way (`POST /jobs/{id}/dismiss`); Delete (plan, then confirm); Redo (DONE); Stop seeding; rows link a replaced job and its replacement; DISMISSED rows stay listed, muted |
| `/jobs/dismiss` (Dismiss selected in the bulk bar) | `POST /jobs/dismiss` | dismisses the checked rows in one gateway call with no plan step (nothing on disk changes), then re-renders the table with a notice naming any refused row and why |
| `/jobs/{id}/plan` | `GET /jobs/{id}/deletion-plan` | the plan and the red Delete button; nothing is touched before it |
| `/partials/jobs/{id}/redo` | `GET /search/torrents`, `POST /jobs/{id}/redo` | the torrent step with the job's scope preset, above the table; Replace per row (confirmed) deletes the original and submits the replacement in one gateway action, then re-renders the table |
| `/search` | `GET /search/tmdb`, `GET /search/tmdb/show/{id}`, `GET /search/torrents`, `POST /download`, `POST /download/best` | all titles, Movies, Shows or People, chosen in the search bar; title cards with **Add to Library**, or where the title stands once it is added (`GET /jobs?media_type=&tmdb_id=`, `GET /watchlist/movie/{id}/release`); a show in the library leads to its episodes; season/episode scope for shows; torrent table by resolution with languages; Add to Library picks the best release by itself and asks before a lower resolution or a second copy of a movie, **Choose a version** opens the torrent table; when nothing is found, a movie can be waited for from there; Download per row (confirmed), carrying the searched season and episode |
| `/search/cache` (button on `/search`) | `DELETE /search/cache` | drops the downloader's cached search result sets so the next search runs fresh |
| `/discover` | `GET /discover/{type}`, `GET /discover/{type}/genres` | Movies/Shows toggle; one select with Trending, the season's list, Kids, then the genres; one title per row, marked Movie or Show, with More; detail card with the same buttons as Search and Watch trailer; badges for what is ready to watch or was added |
| `/following`, shown as Coming Up (`/watchlist` and `/wishlist` redirect here) | `GET /watchlist/upcoming`, `GET /watchlist?media_type=`, `DELETE /watchlist/{type}/{id}`, `POST /watchlist/movie/resume-all` | two tabs. **Upcoming**: the added movies in cinemas now with Showtimes, the release dates ahead, grouped by nearness, what has none and what it waits for, and what was cancelled or has ended; opens first when anything has a date or is in cinemas. **All titles**, with a Movies / Shows / All toggle: one card per title with its options, last check, its level (Add to Library or Just keep me posted), Check now, and Stop adding new episodes for a show or Remove for a movie. A show has Browse episodes and an Episodes panel; a movie says where it stands and has Options, the buttons that fit, and Retry when it stopped |
| `/partials/watchlist/add-show` (Add to Library on a show) | `GET /shows/{id}` for the season list, `PUT /watchlist/{type}/{id}` when not on the list, `PUT /watchlist/{type}/{id}/follow` | which seasons, or new episodes only, and whether to keep adding new ones; the resolution is the one in Settings. `/partials/watchlist/keep-adding` is that switch on an added show |
| `/partials/watchlist/follow` (Options on a movie's card on Coming Up) | the same | level, quality and resolution (4K, 1080p, 720p) of an added movie. `/now` adds with the usual options in one tap, `/level` changes the level |
| `/partials/watchlist/{type}/{id}/follow/check`; `/partials/watchlist/movie/{id}/retry` | the same paths under `/watchlist` | the card's controls; Check now reports what was started |
| `/partials/watchlist/{id}/episodes` (Episodes on a show's card) | `GET /watchlist/show/{id}/episodes`, `DELETE /watchlist/show/{id}/episodes/{s}/{e}/submission` | the show page's season rows with the extra "Submitted" / "Ignored" / "Wanted" badges; Retry clears a submission and re-renders |
| `/shows/{tmdb_id}` | `GET /shows/{tmdb_id}`, and `GET /watchlist/show/{tmdb_id}/episodes` when the show is on the list | show header with badges, Add to Library or where the show stands, with the switch for new episodes; seasons as collapsible rows (latest open) listing episodes with still, air date, overview and "Ready to watch" / "Queued" / "Unaired" plus the badges of an added show and Retry; Add to Library and Choose a version per season and episode, Choose a version for the series; reached by Browse episodes on an opened show card, on Coming Up, and from a show's job row |
| `/partials/trailers` (Watch trailer on the detail card and on each season row of `/shows/{tmdb_id}`) | `GET /search/tmdb/{type}/{id}/videos` | nothing loads before the click; one trailer plays at once in an embedded youtube-nocookie player, several are listed (official first) to pick from, none shows a notice; Close stops playback and one player is open at a time |
| `/library` | `GET /library?details=true`, `GET /library/{id}/files`, `GET /library/{id}/poster`, `POST /library/deletion-plan`, `POST /library/deletion-plans`, `POST /library/delete` | every title in Jellyfin with sorting and filters, all in the address; opens in place to its versions, seasons and episodes, each with Delete; Select ticks up to 50 titles, which are deleted one after another after a dialog with every file |
| `/notifications` | `GET /notifications`, `GET /notifications/count`, `POST /notifications/seen` | news about followed titles and finished downloads by day, with All, Releases and Ready to watch; the bell on every page shows how many are new |
| `/library/leftovers` (Clean up in Settings > Maintenance) | `GET /library/leftovers`, `POST /library/leftovers/remove` | what belongs to nothing anymore, by kind, with the reason and files of each; deletes the ticked ones for good |
| `/library/tidy` (Tidy names in Settings > Maintenance) | `GET` and `POST /library/tidy`, `GET /library/tidy/run`, `POST /library/tidy/run/continue` and `/undo` | every file and folder that Jellyfin's documented names would change, with a checkbox per title and the reason for those left alone; renames the ticked ones with progress; undoes the last run |
| `/settings` | `GET /settings`, `PUT` and `DELETE /settings/{service}/{key}` | groups by what a setting does (`?group=discord`), named in `settings_groups.py`; Maintenance has no settings but the services and the upkeep tools; one row per setting: value, source, when it applies; Save and Reset per row |
| `/partials/services` | `GET /health` | the services section of Settings > Maintenance: each service, the VPN and the keys; Jobs only names what has a problem |
| `/partials/bot-people` | `GET /bot/people`, `POST /bot/people/{id}/approve`, `DELETE /bot/people/{id}`, `PUT` and `DELETE /notices/recipients/{id}` | the Discord people section of Settings: who may use the bot, and who wrote to it and may not |
| `/partials/search/suggest` | `GET /search/suggest` | names under the search box while typing (`static/suggest.js`) |
| `/partials/messages` | `GET /notices`, `POST /notices/test`, `POST /notices/{id}/retry`, `DELETE /notices/recipients/{id}` | the Discord messages section of Settings: waiting, sent or failed with the reason; Send again, Send test message |
| `/health` | none | liveness for the doctor and compose |
| `/partials/credentials` | `GET /health` | banner polled on every signed-in page: credentials the gateway reports `invalid`, with the fix command |

Every control is an HTMX request that swaps the affected row or panel. The
jobs table refreshes itself every 30 seconds.

Posters are hotlinked from the TMDB image CDN, which the browser caches; a
missing or broken poster falls back to a text card. This product uses the
TMDB API but is not endorsed or certified by TMDB.

## Config

`.env.example` is the authoritative variable list. `APP_NAME` is the name
people see (Medialab by default). `WEB_PASSWORD` and
`WEB_SECRET_KEY` are secrets; where they come from is in the workspace
[secrets map](https://github.com/MickMarch/medialab/blob/main/docs/secrets.md).
