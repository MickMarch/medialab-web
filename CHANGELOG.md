# Changelog

All notable changes to this project are documented here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and this project
adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

## [0.58.1] - 2027-01-01

### Fixed

- Notifications: "Which episodes" lists them by episode number (MickMarch/medialab#299).

## [0.58.0] - 2027-01-01

### Added

- Coming Up: one button for everything of a title that is stuck for the same reason, with its progress and what came of it on the card (MickMarch/medialab#286).
- Coming Up, for an admin: search again for what is stuck or was not found, with lower quality or fewer sharers. It shows what was found before anything starts (MickMarch/medialab#286).

## [0.57.0] - 2027-01-01

### Changed

- Add to Library is one tap that opens nothing: the badge Coming Up takes the place of the button, with Undo for ten seconds, and what comes of it is on the title's card in Coming Up. It is on every row of Search, Discover and a person's page, and on seasons, episodes and movies (MickMarch/medialab#298).
- The setting for how much a general user may add says that it is per title.
- Notifications: the episodes of a season that came in together are one line that opens to each of them (MickMarch/medialab#299).

## [0.56.0] - 2027-01-01

### Fixed

- Give up says which episode or season it is about, and that only that is given up.

### Added

- The Library says from when its list is while Jellyfin does not answer (MickMarch/medialab#295).

## [0.55.0] - 2027-01-01

### Added

- A card says how its title stands in episodes ("6 of 62 ready, 2 downloading, 10 slow, 15 need you, 29 not found") and opens to what is stuck by reason, and to why no good copy was found (MickMarch/medialab#286).
- Who added a title that is not out yet.

### Changed

- What needs attention is a card per title with its choices inside, in one place on the page. The number in the menu counts titles.
- "Stop getting the rest" goes by what is in the library, not by what came in the last week.
- One title card in `partials/title_card.html`, for every page that shows how a title stands.

## [0.54.0] - 2027-01-01

### Changed

- Settings names the time after which a download that never starts is replaced, and the one after which medialab asks about a download that stopped partway (MickMarch/medialab#291).

## [0.53.0] - 2027-01-01

### Changed

- Every title on Coming Up is a card with its poster, also under Out at home and Not out yet, and has an **Open page** button (MickMarch/medialab#286).
- "Don't add it" on a title of which something is ready is called "Stop getting the rest" (MickMarch/medialab#286).

## [0.52.0] - 2026-12-31

### Added

- A download that nobody shares has "Keep waiting" among its buttons, and Settings says after how many hours it is replaced (MickMarch/medialab#280).

## [0.51.0] - 2026-12-31

### Added

- A show that shares its name with another has its country beside the year, in Search, Discover, on its page and on Coming Up (MickMarch/medialab#274).

## [0.50.0] - 2026-12-31

### Added

- A download that may be for another show can be answered with "It's the right one" or "Wrong show" (on the Coming Up page) (MickMarch/medialab#274).

## [0.49.0] - 2026-12-31

### Removed

- The question what to do with a season that is not there as one download: Auto-download goes on by itself (MickMarch/medialab#274).

## [0.48.0] - 2026-12-31

### Added

- Six themes that colour the whole page, each dark and light: Ocean, Forest, Berry, Sunset, Royal and Cherry (MickMarch/medialab#272).

## [0.47.0] - 2026-12-31

### Added

- Needs attention on Coming Up has a button for everything that can be done: try another copy, try again, choose a version, give up, how to go on with a season, let somebody in, and more (MickMarch/medialab#263).
- A general user sees their own stuck downloads there, and can try another copy or ask the admin (MickMarch/medialab#263).
- Coming Up in the menu carries how many things need you (MickMarch/medialab#263).
- "We're done with this" on a title in the library, for whoever may not delete. An admin decides under Needs attention (MickMarch/medialab#263).

### Changed

- All downloads offers Redo for every download that needs attention and placed nothing, not only when its torrent is gone (MickMarch/medialab#263).

## [0.46.0] - 2026-12-30

### Added

- **Everyone signs in with their own Jellyfin name and password.** Whoever is new waits until an admin lets them in (MickMarch/medialab#262).
- **General users and admins.** A general user finds and adds titles, sees Coming Up and the library, and can call off what they added. Settings, All downloads, deleting, choosing a version and "Just keep me posted" are for admins (MickMarch/medialab#262).
- **People** in Settings: approve, change the role of, connect to Discord and remove whoever uses medialab. It replaces Discord people, who are listed below it (MickMarch/medialab#262).
- **Profile**, behind the picture in the top corner: name, picture, Discord messages, look, start page, Sign out, and Sign out on every device (MickMarch/medialab#262).
- Coming Up and each title say who added them. "Don't add it" calls off a title that is not ready yet. A title that needs an admin says "Delayed" or "Waits for an admin" (MickMarch/medialab#262).
- Needs attention lists who waits to be let in, and what a general user added that is over a limit, with Allow and Not now (MickMarch/medialab#262).

### Changed

- `WEB_PASSWORD` is now the emergency key, behind a small link on the sign-in page. It opens everything as an admin without a name: to approve the first person, or while Jellyfin is down. Everyone signs in again once after this update (MickMarch/medialab#262).
- The look and the start page moved from Settings to Profile.
- A form that another website sent is refused (MickMarch/medialab#262).

## [0.45.0] - 2026-12-30

### Added

- **Coming Up** shows everything that was added as one card per movie or show, by what is happening to it: Downloading, Waiting, Ready to watch, Out at home and Not out yet. A show opens to its seasons and episodes with their progress. What needs attention is at the top, closed until it is opened (MickMarch/medialab#261).
- **More options** on an added title: what is added of it, Check now, and its choices. A show can change which seasons are added, starting from what was chosen (MickMarch/medialab#261).

### Changed

- The Jobs page is now All downloads, in Settings > Maintenance. Whoever opens medialab on Jobs gets Coming Up. The old addresses lead to Coming Up (MickMarch/medialab#261).
- "See how far it is" after adding a title, and the Adding mark on an episode, lead to its card on Coming Up.

### Removed

- The Upcoming and All titles tabs. The first is the Not out yet part of Coming Up; the choices of the second are on each title (MickMarch/medialab#261).

## [0.44.0] - 2026-12-30

### Added

- **Add to Library**: one button that fetches a movie that is out, waits for one that is not, and adds a show. For a show it asks which seasons, or only new episodes, and whether to keep adding new ones (MickMarch/medialab#260).
- An added title says where it stands in place of the button: "Adding, 40%", "Coming 14 March", "Coming, no date yet", "Looking for a good copy" or "Ready to watch" (MickMarch/medialab#260).

### Changed

- Plain words everywhere: "Following" is Coming Up, "Follow" and "1-tap Download" are Add to Library, "Download..." is Choose a version, "In Jellyfin" is Ready to watch, "Updates only" is Just keep me posted, and "Stop following" is Stop adding new episodes for a show and Remove for a movie (MickMarch/medialab#260).
- The resolution of what is added comes from the settings unless one is chosen.
- A season that is on its way or not out yet has no Add to Library button (MickMarch/medialab#260).
- The buttons of a title follow the list as it is now, also on a page that was opened before a change (MickMarch/medialab#260).

## [0.43.0] - 2026-12-30

### Added

- Library: sort by release year, rating and length, and reverse any sort. Filter by genre, people, watched, quality, years, length and whether a show still runs; what is chosen shows above the list and is in the address (MickMarch/medialab#256).
- Library: select several titles and delete them after seeing every file (MickMarch/medialab#255).
- A bell on every page with the number of new updates, and a Notifications page: news about followed titles and everything that finished downloading (MickMarch/medialab#258).

### Changed

- The delete dialog of a show says "stop adding new episodes" instead of "stop following".

## [0.42.0] - 2026-12-25

### Added

- A title's page links to IMDb and to a Rotten Tomatoes search (MickMarch/medialab#252).

## [0.41.0] - 2026-12-25

### Added

- Settings has a Maintenance group with the state of the services, and Tidy names and Clean up with what each one does (MickMarch/medialab#250).

### Changed

- The Library's type, sort and name filter line up, and Tidy names and Clean up are no longer there (MickMarch/medialab#250).
- Jobs shows the services only when one of them has a problem (MickMarch/medialab#250).

## [0.40.1] - 2026-12-25

### Fixed

- The Following badge lines up with the badge beside it.
- The buttons on a title's page have one size, also when it is followed or in the library.

## [0.40.0] - 2026-12-25

### Changed

- Upcoming starts with what is in cinemas now, with its home date and Showtimes. A title without a date has its own row with what it waits for, and every row says Movie or Show (MickMarch/medialab#247).

## [0.39.0] - 2026-12-25

### Added

- Upcoming: the release dates ahead of everything followed, on the Following
  page, with a section for what was cancelled or has ended
  (MickMarch/medialab#242).
- A movie in cinemas has a Showtimes link and says when it is out at home; one
  not in cinemas yet says when it is (MickMarch/medialab#242).
- When nothing is found for a movie, it can be followed from there and is
  downloaded once a release appears. The download step of a show offers its new
  episodes (MickMarch/medialab#242).

### Changed

- Auto-download is now Follow, with two levels: Download automatically, or
  Updates only, which replaces Pause. The Watchlist page is now Following
  (MickMarch/medialab#242).
- Download is now "1-tap Download" and Choose is "Download...". A movie shows
  only the buttons that fit it: no Follow once it is out at home, no download
  before it is in cinemas (MickMarch/medialab#242).

## [0.38.0] - 2026-12-25

### Added

- Discover has seasonal lists (Christmas, Winter, Valentine's, Summer, Halloween)
  and one for Kids, above the genres (MickMarch/medialab#241).

### Changed

- Opens on Discover unless another start page was chosen, and Search is a
  magnifying glass at the end of the menu. A start page chosen before is
  forgotten once, since saving any look stored the old one
  (MickMarch/medialab#241).
- A movie in the library offers only "Another version...", and a show "Download
  more...", so neither is downloaded again by mistake (MickMarch/medialab#241).
- What to search for (all titles, movies, shows or people) is one choice inside
  the search bar (MickMarch/medialab#241).

## [0.37.0] - 2026-12-23

### Added

- Search offers names while you type, of the kind chosen; one press opens the title or person (MickMarch/medialab#237).
- Settings, Discord: a Messages switch beside each approved person (MickMarch/medialab#237).

### Changed

- Settings are in groups, chosen at the top: Appearance, Discord, Downloads, Auto-download, System. Each setting has a plain name (MickMarch/medialab#237).
- Search asks for Titles or People first; All, Movies and Shows are a second choice under Titles (MickMarch/medialab#237).
- What is chosen has a colour of its own in every theme (MickMarch/medialab#237).

## [0.36.0] - 2026-12-23

### Added

- Settings has a Discord people section: approve, remove or forget the people who write to the bot (MickMarch/medialab#213).

## [0.35.0] - 2026-12-22

### Added

- **Auto-download** for movies as well as shows, with the quality (home release, or cam until then) and the resolution. The Watchlist is one list with a Movies / Shows / All toggle; a movie's card says where it stands, and **Start all** starts the paused ones (MickMarch/medialab#205).
- **Download** picks the best release by itself, and **Choose** opens the list. Download asks before it takes a lower resolution (MickMarch/medialab#215).
- Downloading a movie that is in the library already asks to keep both or replace the old one, which goes once the new one is in (MickMarch/medialab#205).

### Changed

- Save and Follow are one button, **Auto-download**; the badges say Auto or Paused (MickMarch/medialab#205).

## [0.34.0] - 2026-12-22

### Added

- Clean up, from the Library page: lists folders without a video, text files from torrent sites, samples, programs, forgotten downloads and dead torrents, each with its reason, and deletes the ticked ones. What may be the only copy is not ticked (MickMarch/medialab#219).

## [0.33.0] - 2026-12-22

### Added

- Tidy names, from the Library page: shows every file and folder that giving the library Jellyfin's documented names would change, renames the ticked titles with progress, and can undo the last run (MickMarch/medialab#216).

## [0.32.0] - 2026-12-22

### Added

- A Library page lists every movie and show in Jellyfin with its quality, size and date added, and deletes a title, a season or an episode after showing every file (MickMarch/medialab#187).

## [0.31.0] - 2026-12-22

### Added

- Settings lists every media-ready Discord message as waiting, sent or failed with the reason, with Send again and Send test message. The warning banner shows when one was refused, is overdue, or the bot has gone quiet (MickMarch/medialab#206).
- A banner says when the gateway is not answering.
- A start page choice in Settings, kept per browser (MickMarch/medialab#211).

### Changed

- The web UI opens on Search instead of Jobs, and Jobs sits near the end of the menu at `/jobs` (MickMarch/medialab#211).

### Fixed

- When the session ends while a page is open, the login page opens instead of appearing inside a part of the page.

## [0.30.0] - 2026-12-22

### Added

- An app icon, in the browser tab, on a phone's home screen and beside the name (MickMarch/medialab#209).
- `APP_NAME` sets the name people see; Medialab by default (MickMarch/medialab#209).

## [0.29.0] - 2026-12-22

### Added

- Search has Movies and Shows beside Titles and People; picking one searches again right away (MickMarch/medialab#204).

### Changed

- On a phone, Discover's Movies / Shows toggle has its own row above the genre list (MickMarch/medialab#204).

## [0.28.0] - 2026-12-22

### Changed

- Search and Discover list titles one per line, in the same rows as a person's movies and shows, and every title says whether it is a movie or a show (MickMarch/medialab#203).
- On a title card, Open page and Browse episodes (was Browse) are separate buttons (MickMarch/medialab#203).
- A swipe along the cast row runs its full distance, then glides to the nearest column (MickMarch/medialab#203).

## [0.27.0] - 2026-12-22

### Added

- Five themes, each light and dark: Slate, Catppuccin, Rose Pine, Gruvbox and Flexoki. Chosen under Settings, Appearance, and kept per browser; light or dark follows the device by default (MickMarch/medialab#199).

### Changed

- Messages that need attention open in a dialog on the page (MickMarch/medialab#201): the result of a download or redo, with Okay and Go to Jobs; bulk delete, bulk dismiss and stop seeding results; and any action that failed. Confirmation questions use the same dialog instead of the browser's own.
- Title and person pages are laid out for phones first (MickMarch/medialab#199).
  - People are compact badges: small photo, name, and the role on one line. "See all" lists everyone with roles in full.
  - The title page leads with the backdrop, title and Download; crew is grouped by job.
  - A person's titles are rows with the role. A click still opens the detail card.
  - Navigation is one row on a phone, and Sign out moved to Settings.
- Torrent results for the picked title come first; releases of anything else are folded under "Other results", which opens by itself when nothing matches. Results keep the downloader's order, so exact season and episode matches stay on top (MickMarch/medialab#197).

### Fixed

- A failed Retry, Dismiss or Follow no longer replaces the row or buttons it was pressed on (MickMarch/medialab#201).
- A long release name no longer makes the page scroll sideways (MickMarch/medialab#201).

## [0.26.1] - 2026-12-22

### Fixed

- The stylesheet link carries a hash of its content, so a browser no longer shows new pages with an old stylesheet after an update (MickMarch/medialab#198).

## [0.26.0] - 2026-12-21

### Added

- Title and person pages (MickMarch/medialab#191).
  - Every title card gets an "Open page" link and a horizontally scrollable cast row: photo, name, and character in smaller italic text.
  - `/titles/{media_type}/{tmdb_id}` shows the backdrop, facts, download, save and trailer actions, key crew plus the top five billed cast, the full cast and crew by department, and details.
  - `/people/{id}` shows the biography and the person's movies and shows, filtered by kind, sorted by popularity or newest, 10, 20 or 50 per page. Each title opens the same detail card, so it can be downloaded from there.
- A Titles | People toggle beside the search bar. People results open the person page. The chosen mode is remembered.

## [0.25.0] - 2026-11-05

### Added

- Follow form: a Numbering select (Auto, which names the episode group it
  resolves to, TMDB, or one TMDB episode group) when the show has episode
  groups, and a "Prefer dual audio" checkbox (MickMarch/medialab#162).
- Episode lists show the release code beside the TMDB code when the show's
  numbering maps an episode (`S01E48 · S03E01`).
- A mapped show's page groups episodes by release season (Season 1/2/3 for
  a TMDB single-season anime), matching its pack states and decisions; a
  season's Find torrents searches that release season.

### Changed

- medialab-contracts pinned to v1.7.0.

## [0.24.0] - 2026-11-03

### Changed

- The follow form's resolutions come from `medialab-contracts`
  `PICK_RESOLUTIONS` (MickMarch/medialab#153).

## [0.23.0] - 2026-10-07

### Added

- Credential banner on every signed-in page: each key the gateway reports as
  `invalid`, with its detail and the `setup.cmd --fix` command; the Services
  card lists every credential's state (MickMarch/medialab#136).

### Changed

- medialab-contracts pin moved to the release carrying the credential models.

## [0.22.0] - 2026-10-05

### Added

- The searching bar shows real progress: patterns done out of total and
  results so far, polled once a second from the gateway while a search runs.
  The fill advances with those numbers; the timed fill stays as the fallback
  when progress cannot be read.

### Changed

- medialab-contracts pinned to the tag that carries `TorrentSearchProgress`.

## [0.21.0] - 2026-10-05

### Changed

- A download or redo the gateway refuses with a retryable code
  (`SOURCE_UNREACHABLE`, `TMDB_UNAVAILABLE`) shows the gateway's own detail
  instead of the generic failure message. The client returns a `GatewayError`
  for a parsed error envelope; other codes keep the generic message.

## [0.20.0] - 2026-10-04

### Added

- Dismiss on flagged job rows and `Dismiss selected` in the bulk bar: close a
  `FAILED` or `NEEDS_ATTENTION` job without touching files. Dismissed rows stay
  listed, muted, and the status filter offers `DISMISSED`.
- Flagged rows offer the action that resolves them from the gateway's
  `attention_cause`: Redo when the torrent vanished with nothing placed, Retry
  otherwise.

## [0.19.0] - 2026-10-03

### Added

- The Services card shows whether qBittorrent is bound to an accepted VPN
  interface, from the gateway's `vpn_interface_bound` health flag
  (MickMarch/medialab#114).

## [0.18.0] - 2026-10-02

### Added

- Season rows on the Following card and the show page show the follow's
  season-pack state: a Season pack badge linking to the pack job, Retrying
  pack, Episode by episode, or, when no pack was found, the three choices
  (retry with a longer search, retry with fewer seeders, episode by
  episode) that post the decision and re-render the list
  (MickMarch/medialab#104).
- medialab-contracts pinned to v1.1.0 for the season follow models.

## [0.17.0] - 2026-10-02

### Added

- Select mode on the Jobs page: a checkbox per row, a sticky bar with the
  count and Delete selected, one combined deletion plan and one
  confirmation for every checked job. Jobs the single delete would refuse
  are listed and skipped; the rest are removed in one gateway call
  (MickMarch/medialab#105).

## [0.16.0] - 2026-10-02

### Changed

- The trailer list is a grid of YouTube thumbnails with the name clamped
  to two lines, so a title with many videos fits a phone
  (MickMarch/medialab#102).

## [0.15.0] - 2026-10-02

### Changed

- Search results are poster cards that open the same detail card as
  Discover, so a title found by either page has the same Download, Save /
  Follow and Watch trailer actions (MickMarch/medialab#101).
- The detail card opens in place, spanning the grid under the poster that
  opened it, and the download flow (season scope, torrent table, started
  notice) renders in a slot inside the card instead of at the top of the
  page. The show, jobs and watchlist pages keep their page-level stage
  (MickMarch/medialab#103).
- The step strip on the Search page is gone; the card is the flow.

## [0.14.0] - 2026-09-27

### Changed

- Breaking: the wishlist is the watchlist. `/wishlist` redirects permanently
  to `/watchlist`, the nav reads "Watchlist", the "Wishlisted" badge is now
  "Saved" or "Following", and the detail card's Add to / Remove from wishlist
  is Save / Unsave. Client methods, card fields and the search result fields
  follow the medialab-contracts rename (`on_watchlist`, `watchlist_kind`)
  (MickMarch/medialab#24).
- medialab-contracts pinned to v1.0.0 for the watchlist and follow models.
- Search result cards carry Save and, for shows, Follow beside the download
  step.

### Added

- Watchlist page with Saved and Following tabs (`?kind=`). A Following card
  shows the start point ("New episodes", "From S02E03", "From the
  beginning"), resolution, last check and last submitted episode, with
  Pause / Resume, Check now (reports what was submitted), Unfollow and an
  Episodes panel that loads the show's seasons on first open with the extra
  Submitted, Ignored and Wanted badges and Retry on submitted or ignored
  episodes (MickMarch/medialab#24).
- Follow on show cards (discover detail, search results, the Saved tab) and
  in the show page header. It opens a picker: "New episodes only", "From
  season and episode" (season and episode selects, seeded from the page data
  on the show page and from the show browser elsewhere) or "From the
  beginning", plus a resolution select defaulting to 1080p. A show not yet
  saved is saved first, then followed; from the Saved tab the page moves to
  the Following tab (MickMarch/medialab#24).
- The show page of a followed show reads its episodes from the watchlist
  view, so the follow badges and Retry appear there too.
- Client `list_watchlist(kind=)`, `follow_show`, `unfollow_show`,
  `pause_follow`, `resume_follow`, `check_follow`, `watchlist_episodes` and
  `retry_episode` for the gateway's follow routes.

## [0.13.0] - 2026-09-27

### Added

- Watch trailer on the discover and search detail card and on every season
  row of the show page. Nothing is fetched until the button is pressed; then
  the title's (or season's) YouTube trailers and teasers are listed, official
  first, and picking one plays it in an embedded privacy-enhanced YouTube
  player that fills the card width. A single video plays at once; no video
  shows "No trailer on TMDB"; a gateway failure shows the error fragment.
  Close empties the player and only one player is open per page
  (MickMarch/medialab#96).
- Client `videos(media_type, tmdb_id, season=None)` for the gateway's
  `/search/tmdb/{media_type}/{id}/videos` route (MickMarch/medialab#96).

### Changed

- medialab-contracts pinned to v0.12.0 for `Video`, `VideosResponse` and
  `youtube_embed_url`.

## [0.12.0] - 2026-09-27

### Fixed

- Error notices (failed delete, retry, redo, download, wishlist toggle) now
  render: htmx is configured to swap 4xx and 5xx responses.

### Added

- Redo on a finished job: the jobs page opens the torrent step above the
  table with the job's title, year, media type and scope (episode, season or
  whole series) preset, under the notice "Picking a torrent replaces the
  original download". Replace on a row confirms, posts to the gateway's redo
  route (one action: delete the original, submit the replacement as a job
  linked to it) and re-renders the whole table. A refused or failed redo
  leaves the original untouched. The replaced row shows `Replaced by <id>`
  and the replacement `Redo of <id>`, each linking the other row
  (MickMarch/medialab#92).
- `JobView.redo_of` and `JobView.redone_by`; client `redo` beside `download`
  (MickMarch/medialab#92).

## [0.11.0] - 2026-09-27

### Added

- Show page (`/shows/{tmdb_id}`): poster, title, year, status, overview and
  badges, then every season as a collapsible row with its episodes (still,
  `S02E05 Title`, air date, clamped overview, and "In Jellyfin", "Queued"
  linking to the job, or "Unaired"). The latest season opens on load. Find
  torrents at the series, season and episode level enters the existing
  torrent step with that scope preset. A gateway failure renders a friendly
  message with a link back to Discover (MickMarch/medialab#91).
- Show poster cards in Discover, title search results and the wishlist carry
  a Browse link to the show page; a show's title in the jobs table links
  there too (MickMarch/medialab#91).
- Download forwards the searched season and episode to the gateway so the
  job records its scope; a whole-series download sends neither
  (MickMarch/medialab#91).

### Changed

- medialab-contracts pin bumped to v0.11.0 for `ShowBrowseResponse` and
  `still_url`.

## [0.10.0] - 2026-09-27

### Added

- Jobs table: downloading jobs show a progress bar under the status badge
  with percent, speed and ETA (`42% - 3.1 MB/s - ETA 12m`; ETA reads `-` when
  unknown). The table refreshes every 5 seconds while anything is
  downloading and every 30 seconds otherwise, and pauses while a deletion
  plan is open (MickMarch/medialab#86).
- Poster cards show a "Wishlisted" badge for titles on the wishlist, and
  title search results now carry both the "Wishlisted" and "In Jellyfin"
  badges (MickMarch/medialab#88).

### Changed

- medialab-contracts pin bumped to v0.10.0 for `JobProgress`.
- The jobs table poll keeps the chosen status filter instead of falling
  back to the filter the page was opened with.

## [0.9.0] - 2026-09-27

### Added

- Discover page: trending movies or shows as a poster grid, narrowed by
  genre, with More for the next page. A poster opens a detail card with
  Download (into the existing torrent or season step) and Add to / Remove
  from wishlist. Titles already in Jellyfin carry an "In Jellyfin" badge.
  The page carries the TMDB attribution notice (MickMarch/medialab#81).
- Wishlist page: the shared wishlist as a poster grid with Download and
  Remove per title (MickMarch/medialab#81).
- Discover and Wishlist links in the navigation of every page.
- Title search results show each title's poster, with a text card when
  there is none or it fails to load (MickMarch/medialab#84).

### Changed

- medialab-contracts pin bumped to v0.9.0 for the discover and wishlist
  models and the TMDB poster URL helper.

## [0.8.1] - 2026-09-27

### Fixed

- Torrent results give the release name the remaining width instead of a
  narrow column, and release names in both tables wrap at their separators
  rather than mid-word. Torrent results stack on narrow screens.

## [0.8.0] - 2026-09-26

### Added

- A searching panel with a progress bar bounded by the downloader's
  configured search timeout while torrents are being searched.

## [0.7.0] - 2026-09-26

### Added

- Settings page: every service's runtime settings with save and reset per
  row and when each change applies.

## [0.6.0] - 2026-09-26

### Changed

- Download sends the picked torrent's name, so the jobs table shows it while
  the download runs.

## [0.5.0] - 2026-09-26

### Changed

- The torrent search also searches what you typed plus the picked year, for
  titles TMDB spells differently from release names.

## [0.4.0] - 2026-09-26

### Added

- Clear search cache button on the search page.

## [0.3.0] - 2026-09-26

### Changed

- Search is a single stage that each step replaces, with a step indicator,
  back links, and a scroll to the top on every swap, so a phone always shows
  the current step.

## [0.2.0] - 2026-09-26

### Added

- Search page: TMDB title cards, season/episode scope for shows, torrent
  table grouped by resolution with seeders, size and audio languages, and a
  confirmed Download button per row.

## [0.1.0] - 2026-09-26

### Added

- Password login with a signed session cookie.
- Jobs page: every pipeline job with title, year, release name, status and
  age; filter by status; Retry for FAILED and NEEDS_ATTENTION; Stop seeding;
  storage panel; auto-refresh.
- Delete flow: the gateway's deletion plan shown inline, confirmed with a
  second click.
