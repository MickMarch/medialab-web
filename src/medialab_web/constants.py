"""Named values shared across the web UI."""

from enum import StrEnum

from medialab_contracts import (
    CREDENTIAL_DISCORD_TOKEN,
    CREDENTIAL_JELLYFIN_API_KEY,
    CREDENTIAL_QB_API_KEY,
    CREDENTIAL_TMDB_API_KEY,
    DEFAULT_FOLLOW_RESOLUTION,
    PICK_RESOLUTIONS,
    AccessCode,
    DiscoverList,
    FollowLevel,
    FollowStartMode,
    LeftoverKind,
    MediaType,
    MovieQuality,
    MovieStage,
    NoticeDetail,
    NoticeState,
    NoticeWarning,
    ReleaseKind,
    Role,
    TidyState,
    TitleEnding,
)

SESSION_COOKIE_NAME = "medialab_session"
PERSON_SESSION_PREFIX = "person:"
EMERGENCY_SESSION_PREFIX = "emergency:"
CALLER_FRESH_SECONDS = 10.0
"""How long a role is believed before the gateway is asked again."""
CALLERS_MAX = 200
LOGIN_PATH = "/login"
EMERGENCY_LOGIN_PATH = LOGIN_PATH + "/emergency"
LOGOUT_PATH = "/logout"
SIGN_OUT_EVERYWHERE_PATH = LOGOUT_PATH + "/everywhere"
HOME_PATH = "/"
"""Opens the chosen start page."""
JOBS_PATH = "/jobs"
"""The page before Coming Up and All downloads; the actions on a job are below it."""
DEFAULT_SESSION_MAX_AGE_SECONDS = 30 * 24 * 60 * 60
JOBS_REFRESH_SECONDS = 30
JOBS_ACTIVE_REFRESH_SECONDS = 5
JOBS_POLL_ELEMENT_ID = "jobs-poll"
SELECT_MODE_CLASS = "select-mode"
BULK_BAR_ID = "bulk-bar"
BULK_PLAN_ID = "bulk-plan"
SELECT_LABEL = "Select"
DELETE_SELECTED_LABEL = "Delete selected"
JOBS_SELECTED_TEXT = "Jobs selected:"
SECONDS_PER_MINUTE = 60
SECONDS_PER_HOUR = 60 * SECONDS_PER_MINUTE
SECONDS_PER_DAY = 24 * SECONDS_PER_HOUR
ETA_UNKNOWN_TEXT = "-"
ETA_UNDER_A_MINUTE_TEXT = "<1m"
IN_LIBRARY_LABEL = "Ready to watch"
ADD_LABEL = "Add to Library"
COMING_UP_LABEL = "Coming Up"
ADDING_LABEL = "Adding"
ADDING_PERCENT_TEXT = "Adding, {percent}%"
ALMOST_READY_LABEL = "Almost ready"
COMING_ON_TEXT = "Coming {day}"
COMING_UNDATED_LABEL = "Coming, no date yet"
LOOKING_LABEL = "Looking for a good copy"
DELAYED_LABEL = "Delayed"
WAITS_FOR_ADMIN_LABEL = "Waits for an admin"
WAITS_FOR_ADMIN_TITLE = "An admin has to agree first"
WAITS_FOR_ADMIN_MESSAGE = (
    "This is more than can be added without asking. It is on the list of an admin now, "
    "and comes by itself once they agree."
)
CALL_OFF_LABEL = "Don't add it"
NEXT_EPISODE_TEXT = "Next episode {day}."
KEEP_ADDING_LABEL = "Keep adding new episodes"
STOP_REST_LABEL = "Stop adding the rest"
REMOVE_LABEL = "Remove"
KEEP_POSTED_LABEL = "Just keep me posted"
KEEPING_POSTED_LABEL = "Keeping you posted"
STOP_POSTING_LABEL = "Stop keeping me posted"
MORE_OPTIONS_LABEL = "More options"
# The gateway's job statuses, as far as they say how a title is coming along.
JOB_STATUSES_ADDING = frozenset({"DOWNLOAD_SUBMITTED", "DOWNLOADING"})
JOB_STATUSES_FINISHING = frozenset({"STOP_SEEDING", "RESOLVE_META", "RENAME", "SCAN"})
FOLLOW_BADGE_LABELS = {
    FollowLevel.DOWNLOAD: COMING_UP_LABEL,
    FollowLevel.UPDATES: KEEPING_POSTED_LABEL,
}
ADD_WHEN_FOUND_LABEL = "Add it when a good copy appears"
ADDED_TITLE = "{title} is on its way"
ADDED_MESSAGES = {
    MediaType.MOVIE: "It is added by itself as soon as there is a good copy.",
    MediaType.SHOW: "New episodes are added by themselves.",
}
POSTED_TITLE = "Keeping you posted about {title}"
POSTED_MESSAGE = "You hear when its dates change. Nothing is added."
OPTIONS_LABEL = "Options"
SAVE_OPTIONS_LABEL = "Save"
CHANGE_ADDED_LABEL = "Change what is added"
START_ALL_LABEL = "Add them all"
MOVIE_QUALITY_LABELS = {
    MovieQuality.HOME: "Home release",
    MovieQuality.CAM_FIRST: "Cam until then",
}
MOVIE_QUALITY_HINTS = {
    MovieQuality.HOME: "waits for the digital or disc version",
    MovieQuality.CAM_FIRST: "takes a cinema recording first and replaces it later",
}
MOVIE_STAGE_TEXT = {
    MovieStage.WAITING: "Waiting for the home release",
    MovieStage.SEARCHING: LOOKING_LABEL,
    MovieStage.DOWNLOADING: ADDING_LABEL,
    MovieStage.HAS_CAM: "Cinema recording in the library, waiting for the home release",
    MovieStage.REPLACING: "Adding the home release; the recording goes once it is in",
    MovieStage.STOPPED: "Delayed: its copy failed or was deleted",
}
WAITING_FOR_CINEMAS_TEXT = "Waiting for cinemas on {date}"
NOT_CHECKED_TEXT = "Not checked yet"
CHECK_NOW_LABEL = "Check now"
RETRY_LABEL = "Retry"
CANCEL_LABEL = "Cancel"
SUBMITTED_LABEL = "Added"
IGNORED_LABEL = "Skipped"
WANTED_LABEL = "Still to add"
NEVER_TEXT = "never"
FOLLOW_RESOLUTIONS = PICK_RESOLUTIONS
# The follow form's numbering select: auto, TMDB, or one episode group as
# ``group:<id>`` (the form carries one value for the mode and the group).
NUMBERING_CHOICE_AUTO = "auto"
NUMBERING_CHOICE_TMDB = "tmdb"
NUMBERING_GROUP_PREFIX = "group:"
NUMBERING_CHOICE_PATTERN = (
    rf"^({NUMBERING_CHOICE_AUTO}|{NUMBERING_CHOICE_TMDB}|{NUMBERING_GROUP_PREFIX}\S+)$"
)
RELEASE_SEASON_NAME_PREFIX = "Season "
"""A release season row on the show page, named by number (TMDB has no name)."""
RELEASE_CODE_SEPARATOR = " \u00b7 "
"""Between the TMDB code and the release code of a mapped episode."""
DEFAULT_RESOLUTION = DEFAULT_FOLLOW_RESOLUTION


class ShowPart(StrEnum):
    """What to add of a show."""

    WHOLE = "whole"
    SEASONS = "seasons"
    NEW = "new"


SHOW_PART_LABELS = {
    ShowPart.WHOLE: "The whole show",
    ShowPart.SEASONS: "Some seasons",
    ShowPart.NEW: "Only new episodes",
}
WHOLE_SHOW_TEXT = SHOW_PART_LABELS[ShowPart.WHOLE]
SHOW_PART_STARTS = {
    ShowPart.WHOLE: FollowStartMode.BEGINNING,
    ShowPart.SEASONS: FollowStartMode.SEASONS,
    ShowPart.NEW: FollowStartMode.NEW_ONLY,
}
NO_SEASON_CHOSEN_MESSAGE = "Choose at least one season."
ENDED_SHOW_STATUSES = frozenset({"Ended", "Canceled"})
"""TMDB's words for a show without episodes to come."""
NOTHING_SUBMITTED_NOTICE = "Nothing new to add."
CHECK_TIMEOUT_SECONDS = 120.0
DATETIME_FORMAT = "%Y-%m-%d %H:%M"
QUEUED_LABEL = ADDING_LABEL
UNAIRED_LABEL = "Not out yet"
DEFAULT_APP_NAME = "Medialab"
"""The name people see; ``APP_NAME`` overrides it."""
MANIFEST_PATH = "/manifest.webmanifest"
MANIFEST_MEDIA_TYPE = "application/manifest+json"
APP_ICON = "icons/icon.svg"
TOUCH_ICON = "icons/apple-touch-icon.png"
BROWSE_LABEL = "Browse episodes"
CHOOSE_LABEL = "Choose a version"
"""Opens the list of search results."""
CHOOSE_FROM_LIST_LABEL = "Choose from list"
OTHER_RESULTS_LABEL = "Other results"
JOB_ROW_ID_PREFIX = "job-"
LOGIN_RATE_LIMIT = "10/minute"
STATUS_NEEDS_ATTENTION = "NEEDS_ATTENTION"
RETRYABLE_STATUSES = frozenset({"FAILED", STATUS_NEEDS_ATTENTION})
TERMINAL_STATUS_DELETED = "DELETED"
STATUS_DONE = "DONE"
STATUS_DISMISSED = "DISMISSED"
# The gateway's attention_cause for a flagged job whose torrent vanished with
# nothing placed: Redo is the one action that resolves it.
CAUSE_TORRENT_GONE = "TORRENT_GONE"
REDO_LABEL = "Redo"
REDO_NOTICE = "Picking a torrent replaces the original download"
REDO_FAILED_NOTICE = "Picking a torrent replaces the failed download"
DISMISS_LABEL = "Dismiss"
DISMISS_SELECTED_LABEL = "Dismiss selected"
DISMISS_SELECTED_ID = "dismiss-selected"
DELETE_SELECTED_ID = "delete-selected"
SHORT_ID_LENGTH = 8
DATE_LENGTH = len("YYYY-MM-DD")
SEARCH_PATH = "/search"
WHOLE_SERIES = "all"
MIN_TARGETABLE_SEASON = 1
TMDB_RESULTS_MAX = 12
MAGNET_PREFIX = "magnet:"
HTTP_PREFIX = "http"
DOWNLOADER_SERVICE_NAME = "torrent-downloader"
# Gateway error codes whose detail is written for the user and shown as it is.
# Every other code keeps the generic message.
SOURCE_UNREACHABLE_CODE = "SOURCE_UNREACHABLE"
COPY_IN_LIBRARY_CODE = "COPY_IN_LIBRARY"
TMDB_UNAVAILABLE_CODE = "TMDB_UNAVAILABLE"
ALREADY_DOWNLOADED_CODE = "ALREADY_DOWNLOADED"
COPY_NOT_REPLACEABLE_CODE = "COPY_NOT_REPLACEABLE"
SHOWN_ERROR_CODES = frozenset(
    {
        SOURCE_UNREACHABLE_CODE,
        TMDB_UNAVAILABLE_CODE,
        ALREADY_DOWNLOADED_CODE,
        COPY_NOT_REPLACEABLE_CODE,
        AccessCode.ADMIN_ONLY.value,
        AccessCode.NOT_YOURS.value,
    }
)
DOWNLOAD_FAILED_MESSAGE = "It could not be added; nothing was started."
REDO_FAILED_MESSAGE = "Redo failed; the original download is untouched."
SEARCH_TIMEOUT_SETTING = "search_timeout_seconds"
DEFAULT_SEARCH_TIMEOUT_SECONDS = 15
RELEASE_NAME_SEPARATORS = "._- "
SETTINGS_PATH = "/settings"
ALL_DOWNLOADS_PATH = SETTINGS_PATH + "/downloads"
ALL_DOWNLOADS_LABEL = "All downloads"
DISCOVER_PATH = "/discover"
KIDS_SHOWS_GENRE = 10762
"""TMDB's genre behind the Kids list of shows."""
DISCOVER_LIST_LABELS = {
    DiscoverList.TRENDING: "Trending this week",
    DiscoverList.VALENTINES: "Valentine's",
    DiscoverList.SUMMER: "Summer",
    DiscoverList.HALLOWEEN: "Halloween",
    DiscoverList.CHRISTMAS: "Christmas",
    DiscoverList.WINTER: "Winter",
    DiscoverList.KIDS: "Kids",
}
COMING_UP_PATH = "/coming-up"
COMING_UP_CHANGED_EVENT = "coming-up-changed"
"""Sent to the page, which then draws Coming Up again."""
COMING_UP_PARTIAL_PATH = "/partials/coming-up"
COMING_UP_TITLE_PATH = COMING_UP_PARTIAL_PATH + "/{media_type}/{tmdb_id}"
ATTENTION_PATH = COMING_UP_PARTIAL_PATH + "/attention/{item_id}/{action}"
ATTENTION_COUNT_PATH = "/partials/attention-count"
COMING_UP_ID_PREFIX = "coming-"
OLD_COMING_UP_PATHS = (JOBS_PATH, "/following", "/watchlist", "/wishlist")
"""Its earlier addresses, which lead there."""
WATCHLIST_PARTIAL_PATH = "/partials/watchlist"
FOLLOW_PARTIAL_PATH = WATCHLIST_PARTIAL_PATH + "/follow"
FOLLOW_BUTTON_PARTIAL_PATH = FOLLOW_PARTIAL_PATH + "/button"
FOLLOW_NOW_PARTIAL_PATH = FOLLOW_PARTIAL_PATH + "/now"
FOLLOW_LEVEL_PARTIAL_PATH = FOLLOW_PARTIAL_PATH + "/level"
ADD_SHOW_PARTIAL_PATH = WATCHLIST_PARTIAL_PATH + "/add-show"
KEEP_ADDING_PARTIAL_PATH = WATCHLIST_PARTIAL_PATH + "/keep-adding"
WATCHLIST_SHOW_PARTIAL_PATH = WATCHLIST_PARTIAL_PATH + "/{tmdb_id}"
START_ALL_PARTIAL_PATH = WATCHLIST_PARTIAL_PATH + "/start-all"
EPISODES_SLOT_CLASS = "episodes-slot"
SEASON_DECISION_PARTIAL_PATH = WATCHLIST_SHOW_PARTIAL_PATH + "/seasons/{season}/decision"
SEASON_PACK_LABEL = "Whole season"
PACK_NOT_FOUND_TEXT = "This season was not found as one download."
RETRY_LONGER_LABEL = "Retry, longer search"
RETRY_SEEDERS_LABEL = "Retry, rarer copies too"
EPISODE_BY_EPISODE_LABEL = "Episode by episode"
RETRYING_PACK_LABEL = "Searching again"
WATCHLIST_ACTIONS_CLASS = "watchlist-actions"
FOLLOW_ACTIONS_ID_PREFIX = "follow-"
FOLLOW_NOTICE_CLASS = "follow-notice"
SHOWS_PATH = "/shows"
SHOW_PATH = SHOWS_PATH + "/{tmdb_id}"
LIBRARY_PATH = "/library"
SEARCH_LABEL = "Search"
NAV_LINKS = (
    (DISCOVER_PATH, "Discover"),
    (COMING_UP_PATH, COMING_UP_LABEL),
    (LIBRARY_PATH, "Library"),
    (SETTINGS_PATH, "Settings"),
)
SHOWTIMES_LABEL = "Showtimes"
SHOWTIMES_URL = "https://www.google.com/search?q={query}"
SHOWTIMES_QUERY = "{title} showtimes near me"
IMDB_TITLE_URL = "https://www.imdb.com/title/{imdb_id}/"
IMDB_SEARCH_URL = "https://www.imdb.com/find/?q={query}"
ROTTEN_TOMATOES_SEARCH_URL = "https://www.rottentomatoes.com/search?search={query}"
RELEASE_LOOKUP_TIMEOUT_SECONDS = 4.0
"""A card does not wait longer for a movie's dates; it then shows every button."""
UPCOMING_SOON_DAYS = 7
UPCOMING_SOON_LABEL = f"Next {UPCOMING_SOON_DAYS} days"
UPCOMING_LATER_LABEL = "Later"
UPCOMING_CINEMAS_LABEL = "In cinemas now"
UPCOMING_UNDATED_LABEL = "No date yet"
UPCOMING_ENDED_LABEL = "Cancelled or ended"
TITLE_ENDING_TEXT = {TitleEnding.CANCELLED: "Cancelled", TitleEnding.ENDED: "Ended"}
RELEASE_KIND_TEXT = {
    ReleaseKind.CINEMA: "In cinemas",
    ReleaseKind.HOME: "Out at home",
    ReleaseKind.EPISODE: "",
    ReleaseKind.SEASON_START: "Starts",
}
TRAILERS_PARTIAL_PATH = "/partials/trailers"
TRAILER_PLAY_PATH = TRAILERS_PARTIAL_PATH + "/play"
TRAILER_SLOT_CLASS = "trailer-slot"
DOWNLOAD_SLOT_CLASS = "download-slot"
DIALOG_SLOT_ID = "dialog-slot"
GO_TO_JOBS_LABEL = "See how far it is"
DIALOG_DISMISS_LABEL = "Okay"
CONFIRM_DIALOG_ID = "confirm-dialog"
CONFIRM_VALUE = "confirmed"
ACTION_FAILED_TITLE = "That did not work"
CHANGE_SAVED_NOT_SHOWN_MESSAGE = (
    "Your change was saved, but the episodes could not be loaded again. Reload the page."
)
DOWNLOAD_STARTED_TITLE = "Adding it to the library"
DOWNLOADS_PATH = "/downloads"
BEST_DOWNLOAD_PATH = DOWNLOADS_PATH + "/best"
BEST_DOWNLOAD_TIMEOUT_SECONDS = 180.0
"""The gateway searches, and searches again for a lower resolution."""
COPY_IN_LIBRARY_TITLE = "Already in the library"
KEEP_BOTH_LABEL = "Keep both"
REPLACE_LABEL = "Replace"
LOWER_RESOLUTION_TITLE = "No {resolution} found"
NOTHING_FOUND_TITLE = "Nothing found"
NOTHING_FOUND_MESSAGE = "There is no good copy right now."
OFFER_REPLACES_TEXT = "It replaces the copy in the library, once it is in."
SCOPE_NOT_A_NUMBER_MESSAGE = "The season and the episode must be whole numbers."
WHOLE_SERIES_MESSAGE = "Add a whole show from its own page."
DOWNLOAD_FAILED_TITLE = "Not added"
REDO_STARTED_TITLE = "Replacement started"
STOP_SEEDING_TITLE = "Stop seeding"
SEARCHING_CLASS = "searching"
SEARCH_PROGRESS_PARTIAL_PATH = "/partials/search/progress"
# Marks the element that polls progress; the base page's listener copies the
# in-flight search's parameters onto it.
SEARCH_PROGRESS_ATTR = "data-search-progress"
SEARCH_PROGRESS_POLL_SECONDS = 1
SEARCHING_FALLBACK_TEXT = "everywhere medialab can"
LIVE_FILL_CLASS = "live"
PERCENT_MAX = 100
WATCH_TRAILER_LABEL = "Watch trailer"
TRAILER_CLOSE_LABEL = "Close"
OFFICIAL_LABEL = "Official"
NO_TRAILER_NOTICE = "No trailer on TMDB"
# YouTube serves thumbnails without an API key; mqdefault is 320x180.
YOUTUBE_THUMBNAIL_URL_TEMPLATE = "https://img.youtube.com/vi/{key}/mqdefault.jpg"
TRAILERS_UNAVAILABLE_MESSAGE = "Could not load trailers. TMDB or the gateway is not reachable."
FIRST_PAGE = 1
TMDB_ATTRIBUTION = "This product uses the TMDB API but is not endorsed or certified by TMDB."
MEDIA_TYPE_LABELS = {MediaType.MOVIE: "Movies", MediaType.SHOW: "Shows"}
MEDIA_KIND_LABELS = {MediaType.MOVIE: "Movie", MediaType.SHOW: "Show"}
"""One title's kind, as shown on it in every list."""

# Credential health as the operator reads it. Titles mirror the setup tool's guides.
CREDENTIAL_TITLES = {
    CREDENTIAL_TMDB_API_KEY: "TMDB API key",
    CREDENTIAL_QB_API_KEY: "qBittorrent WebUI key",
    CREDENTIAL_JELLYFIN_API_KEY: "Jellyfin API key",
    CREDENTIAL_DISCORD_TOKEN: "Discord bot token",
}
CREDENTIAL_BANNER_REFRESH_SECONDS = 60
CREDENTIAL_FIX_COMMAND = "setup.cmd --fix {name}"
CREDENTIAL_INVALID_STATUS = "invalid"

# Title and person pages, people search (MickMarch/medialab#191).
TITLES_PATH = "/titles"
TITLE_PATH = TITLES_PATH + "/{media_type}/{tmdb_id}"
PEOPLE_PATH = "/people"
PERSON_PATH = PEOPLE_PATH + "/{person_id}"
CAST_PARTIAL_PATH = "/partials" + TITLE_PATH + "/cast"
SEARCH_PARTIAL_PATH = "/partials/search"
SUGGEST_PARTIAL_PATH = SEARCH_PARTIAL_PATH + "/suggest"
SUGGEST_PAUSE_MS = 300
"""How long typing rests before names are looked up."""
CAST_ROW_MAX = 15
OPEN_PAGE_LABEL = "Open page"
SEE_ALL_CAST_LABEL = "See all cast"
READ_MORE_LABEL = "Read more"
READ_LESS_LABEL = "Read less"
BIOGRAPHY_PREVIEW_CHARS = 180
SEE_ALL_CREW_LABEL = "See all crew"
SEARCH_MODE_COOKIE = "search_mode"
HX_REQUEST_HEADER = "HX-Request"
HX_HISTORY_RESTORE_HEADER = "HX-History-Restore-Request"
MINUTES_PER_HOUR = 60
MOVIE_KIND_LABEL = "Movies"
SHOW_KIND_LABEL = "Shows"
ALL_KIND_LABEL = "All"
POPULAR_SORT_LABEL = "Most popular"
NEWEST_SORT_LABEL = "Newest"


class SearchMode(StrEnum):
    """What the search bar looks for; remembered in ``SEARCH_MODE_COOKIE``."""

    TITLES = "titles"
    MOVIES = "movies"
    SHOWS = "shows"
    PEOPLE = "people"


SEARCH_MODE_LABELS = {
    SearchMode.TITLES: "All titles",
    SearchMode.MOVIES: MEDIA_TYPE_LABELS[MediaType.MOVIE],
    SearchMode.SHOWS: MEDIA_TYPE_LABELS[MediaType.SHOW],
    SearchMode.PEOPLE: "People",
}
SEARCH_MODE_MEDIA_TYPES = {
    SearchMode.MOVIES: MediaType.MOVIE,
    SearchMode.SHOWS: MediaType.SHOW,
}
"""The one kind of title a mode keeps; ``TITLES`` keeps both."""

PROFILE_PATH = "/profile"
PROFILE_LABEL = "Profile"
PROFILE_NAME_PATH = PROFILE_PATH + "/name"
PROFILE_PICTURE_PATH = PROFILE_PATH + "/picture"
PROFILE_MESSAGES_PATH = "/partials/profile/messages"
APPEARANCE_PATH = PROFILE_PATH + "/look"
PERSON_PICTURE_PATH = "/household/{person_id}/picture"
AVATAR_COLOURS = 6
"""How many ``.avatar-N`` classes app.css has."""
THEME_COOKIE = "theme"
THEME_MODE_COOKIE = "theme_mode"
APPEARANCE_COOKIE_SECONDS = 365 * 24 * 60 * 60


class Theme(StrEnum):
    """A palette in ``static/themes.css``; remembered in ``THEME_COOKIE``."""

    OCEAN = "ocean"
    FOREST = "forest"
    BERRY = "berry"
    SUNSET = "sunset"
    ROYAL = "royal"
    CHERRY = "cherry"
    SLATE = "slate"
    CATPPUCCIN = "catppuccin"
    ROSE_PINE = "rose-pine"
    GRUVBOX = "gruvbox"
    FLEXOKI = "flexoki"


class ThemeMode(StrEnum):
    """Which side of a palette shows; remembered in ``THEME_MODE_COOKIE``."""

    SYSTEM = "system"
    LIGHT = "light"
    DARK = "dark"


DEFAULT_THEME = Theme.SLATE
DEFAULT_THEME_MODE = ThemeMode.SYSTEM
THEME_LABELS = {
    Theme.OCEAN: "Ocean",
    Theme.FOREST: "Forest",
    Theme.BERRY: "Berry",
    Theme.SUNSET: "Sunset",
    Theme.ROYAL: "Royal",
    Theme.CHERRY: "Cherry",
    Theme.SLATE: "Slate",
    Theme.CATPPUCCIN: "Catppuccin",
    Theme.ROSE_PINE: "Rose Pine",
    Theme.GRUVBOX: "Gruvbox",
    Theme.FLEXOKI: "Flexoki",
}
THEME_MODE_LABELS = {
    ThemeMode.SYSTEM: "Same as device",
    ThemeMode.LIGHT: "Light",
    ThemeMode.DARK: "Dark",
}

HOUSEHOLD_PARTIAL_PATH = "/partials/people"
HOUSEHOLD_PERSON_PATH = HOUSEHOLD_PARTIAL_PATH + "/{person_id}"
HOUSEHOLD_APPROVE_PATH = HOUSEHOLD_PERSON_PATH + "/approve"
PEOPLE_SECTION_ID = "bot-people"
"""Kept from when it listed Discord people only: old links name it."""
ROLE_LABELS = {Role.ADMIN: "Admin", Role.GENERAL: "General"}

BOT_PEOPLE_PARTIAL_PATH = "/partials/bot-people"
BOT_PERSON_PATH = BOT_PEOPLE_PARTIAL_PATH + "/{discord_user_id}"
BOT_PERSON_APPROVE_PATH = BOT_PERSON_PATH + "/approve"
BOT_PERSON_MESSAGES_PATH = BOT_PERSON_PATH + "/messages"

MESSAGES_PARTIAL_PATH = "/partials/messages"
MESSAGES_TEST_PATH = MESSAGES_PARTIAL_PATH + "/test"
MESSAGE_RETRY_PATH = MESSAGES_PARTIAL_PATH + "/{notice_id}/retry"
MESSAGE_RECIPIENT_PATH = MESSAGES_PARTIAL_PATH + "/recipients/{recipient_id}"
MESSAGES_SECTION_ID = "messages"
MESSAGES_REFRESH_SECONDS = 5
"""How often the list reloads while a message is still waiting."""
RECIPIENT_TAIL_LENGTH = 4
NOTICE_STATE_LABELS = {
    NoticeState.WAITING: "Waiting",
    NoticeState.SENT: "Sent",
    NoticeState.FAILED: "Failed",
}
NOTICE_STATE_CLASSES = {
    NoticeState.WAITING: "",
    NoticeState.SENT: "ok",
    NoticeState.FAILED: "bad",
}
NOTICE_DETAIL_TEXT = {
    NoticeDetail.OFF: "Messages are off. Anything already waiting is kept until they are on again.",
    NoticeDetail.DISCREET: "Messages say that new media is ready, without naming it.",
    NoticeDetail.FULL: "Messages name the movie or episode.",
}
NOTICE_WARNING_TEXT = {
    NoticeWarning.FAILED: "A Discord message was refused.",
    NoticeWarning.OVERDUE: "A Discord message has not arrived for a long time.",
    NoticeWarning.BOT_SILENT: "The Discord bot is not collecting messages; it may be stopped.",
}
ADMIN_ONLY_TITLE = "Only for an admin"
ADMIN_ONLY_MESSAGE = "Only an admin of medialab can open or change this."
NOT_ALLOWED_TITLE = "Not changed"
GATEWAY_AWAY_TITLE = "medialab is not answering"
GATEWAY_AWAY_MESSAGE = "It may be starting. Try again in a moment."
FOREIGN_FORM_MESSAGE = "This was sent from another website, so nothing was done."
GATEWAY_DOWN_TEXT = "The gateway is not answering, so problems cannot be checked right now."
HX_REQUEST_HEADER = "HX-Request"
HX_REDIRECT_HEADER = "HX-Redirect"
HX_REFRESH_HEADER = "HX-Refresh"


class StartPage(StrEnum):
    SEARCH = "search"
    DISCOVER = "discover"
    WATCHLIST = "watchlist"
    LIBRARY = "library"

    @classmethod
    def _missing_(cls, value: object) -> "StartPage | None":
        """Who chose the former Jobs page gets the one that replaces it."""
        return cls.WATCHLIST if value == "jobs" else None


# Not the first name it had: every saved look stored the old default under it.
START_PAGE_COOKIE = "medialab_opens_on"
DEFAULT_START_PAGE = StartPage.DISCOVER
START_PAGE_PATHS = {
    StartPage.SEARCH: SEARCH_PATH,
    StartPage.DISCOVER: DISCOVER_PATH,
    StartPage.WATCHLIST: COMING_UP_PATH,
    StartPage.LIBRARY: LIBRARY_PATH,
}
_PAGE_LABELS = {**dict(NAV_LINKS), SEARCH_PATH: SEARCH_LABEL}
START_PAGE_LABELS = {page: _PAGE_LABELS[path] for page, path in START_PAGE_PATHS.items()}


class NotificationView(StrEnum):
    ALL = "all"
    RELEASES = "releases"
    READY = "ready"


NOTIFICATION_VIEW_LABELS = {
    NotificationView.ALL: "All",
    NotificationView.RELEASES: "Releases",
    NotificationView.READY: "Ready to watch",
}
NOTIFICATIONS_PATH = "/notifications"
NOTIFICATIONS_SEEN_PATH = NOTIFICATIONS_PATH + "/seen"
NOTIFICATIONS_LABEL = "Notifications"
BELL_PARTIAL_PATH = "/partials/bell"
BELL_MOST = 9
LIBRARY_KINDS = ((None, "All"), (MediaType.MOVIE, "Movies"), (MediaType.SHOW, "Shows"))
LIBRARY_PARTIAL_PATH = "/partials/library"
LIBRARY_POSTER_PATH = LIBRARY_PATH + "/{item_id}/poster"
LIBRARY_DETAIL_PATH = LIBRARY_PARTIAL_PATH + "/{item_id}"
DONE_WITH_PATH = LIBRARY_DETAIL_PATH + "/done-with"
DONE_WITH_LABEL = "We're done with this"
LIBRARY_PLAN_PATH = LIBRARY_PATH + "/plan"
LIBRARY_PLANS_PATH = LIBRARY_PATH + "/plans"
LIBRARY_DELETE_PATH = LIBRARY_PATH + "/delete"
LEFTOVERS_PATH = LIBRARY_PATH + "/leftovers"
LEFTOVERS_LABEL = "Clean up"
LEFTOVER_KIND_LABELS = {
    LeftoverKind.FOLDER: "Folders without a video",
    LeftoverKind.TEXT: "Text files from torrent sites",
    LeftoverKind.SAMPLE: "Sample videos",
    LeftoverKind.PROGRAM: "Programs",
    LeftoverKind.DOWNLOAD: "Downloads never cleaned up",
    LeftoverKind.TORRENT: "Entries in qBittorrent",
}
TIDY_PATH = LIBRARY_PATH + "/tidy"
TIDY_CONTINUE_PATH = TIDY_PATH + "/continue"
TIDY_UNDO_PATH = TIDY_PATH + "/undo"
TIDY_PARTIAL_PATH = "/partials/tidy"
TIDY_REFRESH_SECONDS = 3
SERVICES_PARTIAL_PATH = "/partials/services"
TIDY_LABEL = "Tidy names"
TIDY_DONE_STATES = frozenset({TidyState.DONE, TidyState.SKIPPED, TidyState.UNDONE})
TIDY_UNFINISHED_STATES = frozenset({TidyState.MOVING, TidyState.CHECKING})
LIBRARY_POSTER_HEADERS = {
    "Cache-Control": "private, max-age=86400",
    "X-Content-Type-Options": "nosniff",
}
# Not SVG, which can run script when opened on its own.
POSTER_TYPES = frozenset({"image/jpeg", "image/png", "image/webp"})
LIBRARY_ROW_ID_PREFIX = "library-"
SORT_IGNORED_ARTICLES = ("the ", "a ", "an ")
