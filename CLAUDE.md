# CLAUDE.md - medialab-web

Workspace rules, conventions, standards and workflow live in the root
[`medialab/CLAUDE.md`](../CLAUDE.md); it is the authority when anything here
disagrees. This file holds only what is specific to this code.

## Commands

```bash
uv sync --dev
uv run medialab-web-dev
uv run pytest
```

## Architecture

Server-rendered FastAPI + Jinja2 + HTMX. No JavaScript build. No business
logic: every action is one gateway call and a re-rendered fragment. The
gateway client (`client/`, `schemas/`) is a copy of the bot's; extract into a
shared package on the third consumer, not before.

Auth: a Jellyfin account through the gateway (`POST /household/sign-in`), or the
emergency key. An `itsdangerous` signed cookie holds the gateway session.
`require_session` asks the gateway who that is (kept for a few seconds) and gives a
`Visitor`; `require_admin` is on every admin route. A route that changes something
and is not an admin's must be named in `tests/test_roles.py`. The gateway decides
again on every call: `get_client` sends who it is for (`X-Medialab-Person`), so never call
the app's own client for a page. What a page needs for itself goes through
`client.as_service()`. `/login`, `/health` and `/static` need no session.

## Module layout

```
src/medialab_web/
├── main.py         app factory, routers, static mount, startup password check
├── config.py       AppConfig (pydantic-settings)
├── constants.py    named limits and cookie/session values
├── auth.py         the cookie, who is asking (Visitor), require_session, require_admin
├── deps.py         the gateway client for whoever is asking
├── format.py       presentation helpers (show, browse and job URLs, episode codes, follow start text)
├── client/         OrchestratorClient mixins (copied from medialab-bot); _shows.py and
│                   _watchlist.py (start, stop, level, dates, check, episodes, retry) are web-only
├── coming_up.py    how the cards of Coming Up read, and what is asked before an action
├── title_actions.py  what stands on a title: its state or Add to Library, and the choices beside it
├── adding.py       adding a title with the usual options
├── releases.py     which buttons a movie gets by its release dates, and how dates read
├── schemas/        gateway response models; CardItem (a poster card's hx-vals);
│                   watchlist.py (the forms of adding a show and of Options, FollowView)
├── routes/         pages (/ opens the start page, /settings/downloads, /login, /logout), jobs (partials + actions; a flagged row's actions follow
│                   attention_cause; select mode posts the checked ids to the combined plan, bulk delete
│                   and bulk dismiss),
│                   search (/search, tmdb/scope/torrents partials, /downloads, /downloads/best, the progress
│                   partial the searching bar polls while a search runs),
│                   settings (/settings page, save and reset rows, the services partial), household (the People section
│                   of Settings: approve, role, Discord, remove, and who is on Discord only),
│                   profile (/profile: name, picture, look, messages; everyone's picture), messages (the Discord
│                   messages section of Settings: states, send again, send test), system (/health),
│                   discover (/discover grid and detail partial),
│                   coming_up (/coming-up, the partial it draws itself again with, and the
│                   redirects of its old addresses),
│                   watchlist (add-show, keep-adding, Options, start, stop, start all, now,
│                   level, check, episodes and retry,
│                   the season pack decision),
│                   shows (/shows/{tmdb_id}: seasons and episodes, Add to Library and Choose a version per level;
│                   episode_list_context and picker_seasons shared with watchlist),
│                   trailers (/partials/trailers: player, list or notice; /play; nothing on render),
│                   library (/library: LibraryQuery in library_filters.py sorts and filters from the
│                   address; library.js filters by name, selects, and deletes several titles one by one),
│                   notifications (/notifications, the seen call it makes on load, and the bell partial
│                   every page asks for after it is drawn, so a gateway that is down never holds a page),
│                   tidy (/library/tidy: preview of the documented names, start, continue, undo;
│                   the progress partial reloads the page once the run is over),
│                   leftovers (/library/leftovers: what belongs to nothing anymore, remove),
│                   people (/titles/{media_type}/{tmdb_id}, the card's cast row partial,
│                   /people/{id} with its credits partial); search's /partials/search
│                   dispatches titles or people and remembers the mode in a cookie
├── media.py        TMDB media type -> contracts MediaType
├── templates/      base, login, index, search, discover, coming_up, all_downloads, show, settings, partials/
│                   (title_row macro shared by search, discover and person credits, opening
│                   discover_detail in place; the card hosts the download flow in a .download-slot
│                   and the trailer in a .trailer-slot; scope and torrents target
│                   "closest .download-slot", which the show page and All downloads put on #stage;
│                   title_actions is the state or the buttons of a title and re-renders itself;
│                   title_options are the choices of an added title;
│                   add_show is the form of a show, movie_picker that of a movie; download_pair is
│                   Add to Library beside Choose a version, level.html the icons of the two levels, copy_choice is its question;
│                   quick_add is that button, answered in place by routes/quick_add.py)
└── static/         app.css (layout; colours only through variables), themes.css (the palettes)
```

## Testing patterns

- `httpx.AsyncClient` with `ASGITransport` against the app; the gateway client
  is a `MagicMock` installed through `app.state.client`. Never mock `httpx`
  except in `test_client.py`.
- `logged_in` is an admin with the emergency key; `general` is Alex, a general user.
