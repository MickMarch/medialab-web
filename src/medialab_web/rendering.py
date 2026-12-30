"""Jinja2 environment and the one render helper every route uses."""

import hashlib
from enum import StrEnum
from pathlib import Path
from typing import Any

from fastapi import Request, status
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates
from medialab_contracts import (
    LIBRARY_PLANS_MAX,
    BotPersonState,
    ExistingCopy,
    FollowLevel,
    FollowStartMode,
    ImageSize,
    MediaType,
    MovieStage,
    NoticeState,
    SeasonFollowMode,
    SubmissionState,
    image_url,
    still_url,
    youtube_embed_url,
)

from medialab_web import format as fmt
from medialab_web import releases
from medialab_web.constants import (
    ACTION_FAILED_TITLE,
    ALREADY_IN_LIBRARY_NOTE,
    ANOTHER_VERSION_LABEL,
    APP_ICON,
    APPEARANCE_PATH,
    BELL_MOST,
    BELL_PARTIAL_PATH,
    BEST_DOWNLOAD_PATH,
    BIOGRAPHY_PREVIEW_CHARS,
    BOT_PEOPLE_PARTIAL_PATH,
    BOT_PEOPLE_SECTION_ID,
    BROWSE_LABEL,
    BULK_BAR_ID,
    BULK_PLAN_ID,
    CANCEL_LABEL,
    CAST_PARTIAL_PATH,
    CAUSE_TORRENT_GONE,
    CHECK_NOW_LABEL,
    CHOOSE_FROM_LIST_LABEL,
    CHOOSE_LABEL,
    CONFIRM_DIALOG_ID,
    CONFIRM_VALUE,
    CREDENTIAL_BANNER_REFRESH_SECONDS,
    DEFAULT_RESOLUTION,
    DEFAULT_START_PAGE,
    DEFAULT_THEME,
    DEFAULT_THEME_MODE,
    DELETE_SELECTED_ID,
    DELETE_SELECTED_LABEL,
    DIALOG_DISMISS_LABEL,
    DIALOG_SLOT_ID,
    DISCOVER_LIST_LABELS,
    DISCOVER_PATH,
    DISMISS_LABEL,
    DISMISS_SELECTED_ID,
    DISMISS_SELECTED_LABEL,
    DOWNLOAD_LABEL,
    DOWNLOAD_MORE_LABEL,
    DOWNLOAD_SLOT_CLASS,
    DOWNLOADS_PATH,
    EPISODE_BY_EPISODE_LABEL,
    EPISODES_LABEL,
    EPISODES_SLOT_CLASS,
    FOLLOW_BUTTON_PARTIAL_PATH,
    FOLLOW_LABEL,
    FOLLOW_LEVEL_HINTS,
    FOLLOW_LEVEL_LABELS,
    FOLLOW_LEVEL_PARTIAL_PATH,
    FOLLOW_NEW_EPISODES_LABEL,
    FOLLOW_NOTICE_CLASS,
    FOLLOW_NOW_PARTIAL_PATH,
    FOLLOW_PARTIAL_PATH,
    FOLLOW_RESOLUTIONS,
    FOLLOW_START_LABELS,
    FOLLOW_WHEN_OUT_LABEL,
    FOLLOWING_LABEL,
    FOLLOWING_PATH,
    GATEWAY_DOWN_TEXT,
    GO_TO_JOBS_LABEL,
    IGNORED_LABEL,
    IN_LIBRARY_LABEL,
    JOB_ROW_ID_PREFIX,
    JOBS_POLL_ELEMENT_ID,
    JOBS_REFRESH_SECONDS,
    JOBS_SELECTED_TEXT,
    KEEP_BOTH_LABEL,
    LEFTOVERS_LABEL,
    LEFTOVERS_PATH,
    LIBRARY_DELETE_PATH,
    LIBRARY_KINDS,
    LIBRARY_PARTIAL_PATH,
    LIBRARY_PATH,
    LIBRARY_PLAN_PATH,
    LIBRARY_PLANS_PATH,
    MANIFEST_PATH,
    MEDIA_KIND_LABELS,
    MEDIA_TYPE_LABELS,
    MESSAGES_PARTIAL_PATH,
    MESSAGES_REFRESH_SECONDS,
    MESSAGES_SECTION_ID,
    MINUTES_PER_HOUR,
    MOVIE_QUALITY_HINTS,
    MOVIE_QUALITY_LABELS,
    NAV_LINKS,
    NEVER_TEXT,
    NOTICE_DETAIL_TEXT,
    NOTICE_STATE_CLASSES,
    NOTICE_STATE_LABELS,
    NOTICE_WARNING_TEXT,
    NOTIFICATION_VIEW_LABELS,
    NOTIFICATIONS_LABEL,
    NOTIFICATIONS_PATH,
    NOTIFICATIONS_SEEN_PATH,
    NUMBERING_CHOICE_AUTO,
    NUMBERING_CHOICE_TMDB,
    NUMBERING_GROUP_PREFIX,
    OFFER_REPLACES_TEXT,
    OFFICIAL_LABEL,
    ONE_TAP_LABEL,
    OPEN_PAGE_LABEL,
    OPTIONS_LABEL,
    OTHER_RESULTS_LABEL,
    PACK_NOT_FOUND_TEXT,
    PEOPLE_CHANGED_EVENT,
    PEOPLE_PATH,
    QUEUED_LABEL,
    READ_LESS_LABEL,
    READ_MORE_LABEL,
    RECIPIENT_TAIL_LENGTH,
    RECIPIENTS_CHANGED_EVENT,
    REDO_LABEL,
    REDO_NOTICE,
    REPLACE_LABEL,
    RETRY_LABEL,
    RETRY_LONGER_LABEL,
    RETRY_SEEDERS_LABEL,
    RETRYING_PACK_LABEL,
    SAVE_OPTIONS_LABEL,
    SEARCH_LABEL,
    SEARCH_PATH,
    SEARCH_PROGRESS_ATTR,
    SEARCH_PROGRESS_PARTIAL_PATH,
    SEARCH_PROGRESS_POLL_SECONDS,
    SEARCHING_CLASS,
    SEARCHING_FALLBACK_TEXT,
    SEASON_PACK_LABEL,
    SEE_ALL_CAST_LABEL,
    SEE_ALL_CREW_LABEL,
    SELECT_LABEL,
    SELECT_MODE_CLASS,
    SERVICES_PARTIAL_PATH,
    SETTINGS_PATH,
    SHOWTIMES_LABEL,
    START_ALL_LABEL,
    START_ALL_PARTIAL_PATH,
    START_PAGE_COOKIE,
    START_PAGE_LABELS,
    STATUS_DISMISSED,
    STATUS_DONE,
    SUBMITTED_LABEL,
    THEME_COOKIE,
    THEME_LABELS,
    THEME_MODE_COOKIE,
    THEME_MODE_LABELS,
    TIDY_CONTINUE_PATH,
    TIDY_LABEL,
    TIDY_PARTIAL_PATH,
    TIDY_PATH,
    TIDY_REFRESH_SECONDS,
    TIDY_UNDO_PATH,
    TITLE_ENDING_TEXT,
    TITLES_PATH,
    TMDB_ATTRIBUTION,
    TOUCH_ICON,
    TRAILER_CLOSE_LABEL,
    TRAILER_PLAY_PATH,
    TRAILER_SLOT_CLASS,
    TRAILERS_PARTIAL_PATH,
    UNAIRED_LABEL,
    UNFOLLOW_LABEL,
    UPCOMING_CINEMAS_LABEL,
    UPCOMING_ENDED_LABEL,
    UPCOMING_UNDATED_LABEL,
    WANTED_LABEL,
    WATCH_TRAILER_LABEL,
    WATCHLIST_ACTIONS_CLASS,
    WATCHLIST_PARTIAL_PATH,
    WHOLE_SERIES,
)
from medialab_web.schemas.discover import CardItem
from medialab_web.schemas.watchlist import FollowView
from medialab_web.settings_groups import (
    SETTING_SOURCE_LABELS,
    SETTINGS_GROUP_LABELS,
    SettingsGroup,
    setting_name,
)

TEMPLATES_DIR = Path(__file__).parent / "templates"
STATIC_DIR = Path(__file__).parent / "static"
STATIC_PATH = "/static"
STYLESHEET_NAME = "app.css"
THEMES_STYLESHEET_NAME = "themes.css"
SUGGEST_SCRIPT_NAME = "suggest.js"
LIBRARY_SCRIPT_NAME = "library.js"
STATIC_VERSION_LENGTH = 12


def static_url(name: str) -> str:
    """A static file's URL, carrying a hash of its content so an update is never
    masked by a browser's cached copy."""
    digest = hashlib.sha256((STATIC_DIR / name).read_bytes()).hexdigest()
    return f"{STATIC_PATH}/{name}?v={digest[:STATIC_VERSION_LENGTH]}"


templates = Jinja2Templates(directory=str(TEMPLATES_DIR))
templates.env.globals["stylesheet_urls"] = [
    static_url(THEMES_STYLESHEET_NAME),
    static_url(STYLESHEET_NAME),
]
templates.env.globals["suggest_script_url"] = static_url(SUGGEST_SCRIPT_NAME)
templates.env.filters["review_links"] = fmt.review_links
templates.env.filters["job_title"] = fmt.job_title
templates.env.filters["short_date"] = fmt.short_date
templates.env.filters["format_size"] = fmt.format_size
templates.env.filters["format_speed"] = fmt.format_speed
templates.env.filters["format_eta"] = fmt.format_eta
templates.env.filters["percent"] = fmt.format_percent
templates.env.filters["breakable"] = fmt.breakable
templates.env.filters["poster_url"] = fmt.poster_src
templates.env.filters["card_vals"] = fmt.card_vals
templates.env.filters["youtube_thumbnail_url"] = fmt.youtube_thumbnail_url
templates.env.filters["still_url"] = still_url
templates.env.filters["show_url"] = fmt.show_url
templates.env.filters["browse_url"] = fmt.browse_url
templates.env.filters["job_url"] = fmt.job_url
templates.env.filters["episode_code"] = fmt.episode_code
templates.env.filters["short_id"] = fmt.short_id
templates.env.filters["redo_vals"] = fmt.redo_vals
templates.env.filters["follow_start"] = fmt.follow_start_text
templates.env.filters["when"] = fmt.when
templates.env.filters["watchlist_card"] = CardItem.from_watchlist
templates.env.globals["jobs_refresh_seconds"] = JOBS_REFRESH_SECONDS
templates.env.globals["icon_url"] = static_url(APP_ICON)
templates.env.globals["touch_icon_url"] = static_url(TOUCH_ICON)
templates.env.globals["manifest_path"] = MANIFEST_PATH
templates.env.globals["jobs_poll_id"] = JOBS_POLL_ELEMENT_ID
templates.env.globals["job_row_id_prefix"] = JOB_ROW_ID_PREFIX
templates.env.globals["select_mode_class"] = SELECT_MODE_CLASS
templates.env.globals["bulk_bar_id"] = BULK_BAR_ID
templates.env.globals["bulk_plan_id"] = BULK_PLAN_ID
templates.env.globals["select_label"] = SELECT_LABEL
templates.env.globals["delete_selected_label"] = DELETE_SELECTED_LABEL
templates.env.globals["jobs_selected_text"] = JOBS_SELECTED_TEXT
templates.env.globals["in_library_label"] = IN_LIBRARY_LABEL
templates.env.globals["already_in_library_note"] = ALREADY_IN_LIBRARY_NOTE
templates.env.globals["another_version_label"] = ANOTHER_VERSION_LABEL
templates.env.globals["download_more_label"] = DOWNLOAD_MORE_LABEL
templates.env.globals["follow_levels"] = FOLLOW_LEVEL_LABELS
templates.env.globals["follow_level_hints"] = FOLLOW_LEVEL_HINTS
templates.env.globals["level_download"] = FollowLevel.DOWNLOAD
templates.env.globals["following_label"] = FOLLOWING_LABEL
templates.env.globals["follow_when_out_label"] = FOLLOW_WHEN_OUT_LABEL
templates.env.globals["follow_new_episodes_label"] = FOLLOW_NEW_EPISODES_LABEL
templates.env.globals["follow_now_partial_path"] = FOLLOW_NOW_PARTIAL_PATH
templates.env.globals["follow_level_partial_path"] = FOLLOW_LEVEL_PARTIAL_PATH
templates.env.globals["one_tap_label"] = ONE_TAP_LABEL
templates.env.globals["showtimes_label"] = SHOWTIMES_LABEL
templates.env.globals["cinemas_label"] = UPCOMING_CINEMAS_LABEL
templates.env.globals["undated_label"] = UPCOMING_UNDATED_LABEL
templates.env.globals["ended_label"] = UPCOMING_ENDED_LABEL
templates.env.globals["ending_text"] = TITLE_ENDING_TEXT
templates.env.filters["showtimes_url"] = releases.showtimes_url
templates.env.filters["release_name"] = releases.release_name
templates.env.filters["release_day"] = releases.release_day
templates.env.filters["home_day"] = releases.home_day
templates.env.filters["awaited"] = releases.awaited
templates.env.filters["followed_buttons"] = releases.followed_buttons
templates.env.filters["follow_actions_id"] = fmt.follow_actions_id
templates.env.filters["follow_badge_id"] = fmt.follow_badge_id
templates.env.globals["never_text"] = NEVER_TEXT
templates.env.globals["options_label"] = OPTIONS_LABEL
templates.env.globals["save_options_label"] = SAVE_OPTIONS_LABEL
templates.env.globals["start_all_label"] = START_ALL_LABEL
templates.env.globals["start_all_path"] = START_ALL_PARTIAL_PATH
templates.env.globals["movie_quality_labels"] = MOVIE_QUALITY_LABELS
templates.env.globals["movie_quality_hints"] = MOVIE_QUALITY_HINTS
templates.env.globals["stage_stopped"] = MovieStage.STOPPED
templates.env.globals["offer_replaces_text"] = OFFER_REPLACES_TEXT
templates.env.globals["existing_copy"] = ExistingCopy
templates.env.globals["downloads_path"] = DOWNLOADS_PATH
templates.env.globals["best_download_path"] = BEST_DOWNLOAD_PATH
templates.env.globals["download_label"] = DOWNLOAD_LABEL
templates.env.globals["choose_label"] = CHOOSE_LABEL
templates.env.globals["choose_from_list_label"] = CHOOSE_FROM_LIST_LABEL
templates.env.globals["keep_both_label"] = KEEP_BOTH_LABEL
templates.env.globals["replace_label"] = REPLACE_LABEL
templates.env.filters["movie_status"] = fmt.movie_status
templates.env.globals["view_inline"] = FollowView.INLINE.value
templates.env.globals["view_card"] = FollowView.CARD.value
templates.env.globals["submission_submitted"] = SubmissionState.SUBMITTED
templates.env.globals["submission_ignored"] = SubmissionState.IGNORED
templates.env.globals["following_path"] = FOLLOWING_PATH
templates.env.globals["watchlist_partial_path"] = WATCHLIST_PARTIAL_PATH
templates.env.globals["follow_partial_path"] = FOLLOW_PARTIAL_PATH
templates.env.globals["follow_button_partial_path"] = FOLLOW_BUTTON_PARTIAL_PATH
templates.env.globals["watchlist_actions_class"] = WATCHLIST_ACTIONS_CLASS
templates.env.globals["episodes_slot_class"] = EPISODES_SLOT_CLASS
templates.env.globals["season_mode"] = SeasonFollowMode
templates.env.globals["season_pack_label"] = SEASON_PACK_LABEL
templates.env.globals["pack_not_found_text"] = PACK_NOT_FOUND_TEXT
templates.env.globals["retry_longer_label"] = RETRY_LONGER_LABEL
templates.env.globals["retry_seeders_label"] = RETRY_SEEDERS_LABEL
templates.env.globals["episode_by_episode_label"] = EPISODE_BY_EPISODE_LABEL
templates.env.globals["retrying_pack_label"] = RETRYING_PACK_LABEL
templates.env.globals["follow_notice_class"] = FOLLOW_NOTICE_CLASS
templates.env.globals["follow_label"] = FOLLOW_LABEL
templates.env.globals["unfollow_label"] = UNFOLLOW_LABEL
templates.env.globals["check_now_label"] = CHECK_NOW_LABEL
templates.env.globals["episodes_label"] = EPISODES_LABEL
templates.env.globals["retry_label"] = RETRY_LABEL
templates.env.globals["cancel_label"] = CANCEL_LABEL
templates.env.globals["submitted_label"] = SUBMITTED_LABEL
templates.env.globals["ignored_label"] = IGNORED_LABEL
templates.env.globals["wanted_label"] = WANTED_LABEL
templates.env.globals["follow_start_labels"] = FOLLOW_START_LABELS
templates.env.globals["follow_start_modes"] = list(FollowStartMode)
templates.env.globals["start_mode_from"] = FollowStartMode.FROM
templates.env.globals["follow_resolutions"] = FOLLOW_RESOLUTIONS
templates.env.globals["numbering_auto"] = NUMBERING_CHOICE_AUTO
templates.env.globals["numbering_tmdb"] = NUMBERING_CHOICE_TMDB
templates.env.globals["numbering_group_prefix"] = NUMBERING_GROUP_PREFIX
templates.env.globals["default_resolution"] = DEFAULT_RESOLUTION
templates.env.globals["queued_label"] = QUEUED_LABEL
templates.env.globals["unaired_label"] = UNAIRED_LABEL
templates.env.globals["browse_label"] = BROWSE_LABEL
templates.env.globals["redo_label"] = REDO_LABEL
templates.env.globals["redo_notice"] = REDO_NOTICE
templates.env.globals["status_done"] = STATUS_DONE
templates.env.globals["status_dismissed"] = STATUS_DISMISSED
templates.env.globals["cause_torrent_gone"] = CAUSE_TORRENT_GONE
templates.env.globals["dismiss_label"] = DISMISS_LABEL
templates.env.globals["dismiss_selected_label"] = DISMISS_SELECTED_LABEL
templates.env.globals["dismiss_selected_id"] = DISMISS_SELECTED_ID
templates.env.globals["delete_selected_id"] = DELETE_SELECTED_ID
templates.env.globals["media_type_show"] = MediaType.SHOW
templates.env.globals["discover_path"] = DISCOVER_PATH
templates.env.globals["whole_series"] = WHOLE_SERIES
templates.env.globals["nav_links"] = NAV_LINKS
templates.env.globals["search_label"] = SEARCH_LABEL
templates.env.globals["search_path"] = SEARCH_PATH
templates.env.globals["discover_list_labels"] = DISCOVER_LIST_LABELS
templates.env.globals["media_type_labels"] = MEDIA_TYPE_LABELS
templates.env.globals["media_kind_labels"] = MEDIA_KIND_LABELS
templates.env.globals["tmdb_attribution"] = TMDB_ATTRIBUTION
templates.env.globals["youtube_embed_url"] = youtube_embed_url
templates.env.globals["trailers_path"] = TRAILERS_PARTIAL_PATH
templates.env.globals["trailer_play_path"] = TRAILER_PLAY_PATH
templates.env.globals["trailer_slot_class"] = TRAILER_SLOT_CLASS
templates.env.globals["download_slot_class"] = DOWNLOAD_SLOT_CLASS
templates.env.globals["dialog_slot_id"] = DIALOG_SLOT_ID
templates.env.globals["confirm_dialog_id"] = CONFIRM_DIALOG_ID
templates.env.globals["confirm_value"] = CONFIRM_VALUE
templates.env.globals["dialog_dismiss_label"] = DIALOG_DISMISS_LABEL
templates.env.globals["go_to_jobs_label"] = GO_TO_JOBS_LABEL
templates.env.globals["searching_class"] = SEARCHING_CLASS
templates.env.globals["search_progress_path"] = SEARCH_PROGRESS_PARTIAL_PATH
templates.env.globals["search_progress_attr"] = SEARCH_PROGRESS_ATTR
templates.env.globals["credential_banner_refresh_seconds"] = CREDENTIAL_BANNER_REFRESH_SECONDS
templates.env.globals["search_progress_poll_seconds"] = SEARCH_PROGRESS_POLL_SECONDS
templates.env.globals["searching_fallback_text"] = SEARCHING_FALLBACK_TEXT
templates.env.globals["watch_trailer_label"] = WATCH_TRAILER_LABEL
templates.env.globals["trailer_close_label"] = TRAILER_CLOSE_LABEL
templates.env.globals["official_label"] = OFFICIAL_LABEL
templates.env.filters["image_url"] = image_url
templates.env.filters["long_date"] = fmt.long_date
templates.env.filters["title_url"] = fmt.title_url
templates.env.filters["person_url"] = fmt.person_url
templates.env.filters["file_code"] = fmt.file_code
templates.env.filters["file_name"] = fmt.file_name
templates.env.globals["library_row_id"] = fmt.library_row_id
templates.env.globals["library_path"] = LIBRARY_PATH
templates.env.globals["library_partial_path"] = LIBRARY_PARTIAL_PATH
templates.env.globals["library_plan_path"] = LIBRARY_PLAN_PATH
templates.env.globals["library_delete_path"] = LIBRARY_DELETE_PATH
templates.env.globals["leftovers_path"] = LEFTOVERS_PATH
templates.env.globals["leftovers_label"] = LEFTOVERS_LABEL
templates.env.filters["file_size"] = fmt.file_size
templates.env.globals["tidy_path"] = TIDY_PATH
templates.env.globals["tidy_continue_path"] = TIDY_CONTINUE_PATH
templates.env.globals["tidy_undo_path"] = TIDY_UNDO_PATH
templates.env.globals["tidy_partial_path"] = TIDY_PARTIAL_PATH
templates.env.globals["tidy_refresh_seconds"] = TIDY_REFRESH_SECONDS
templates.env.globals["tidy_label"] = TIDY_LABEL
templates.env.globals["services_partial_path"] = SERVICES_PARTIAL_PATH
templates.env.globals["maintenance_path"] = (
    f"{SETTINGS_PATH}?group={SettingsGroup.MAINTENANCE.value}"
)
templates.env.globals["library_kinds"] = LIBRARY_KINDS
templates.env.globals["library_plans_path"] = LIBRARY_PLANS_PATH
templates.env.globals["library_plans_max"] = LIBRARY_PLANS_MAX
templates.env.globals["library_script_url"] = static_url(LIBRARY_SCRIPT_NAME)
templates.env.globals["media_type_movie"] = MediaType.MOVIE
templates.env.globals["notifications_path"] = NOTIFICATIONS_PATH
templates.env.globals["notifications_seen_path"] = NOTIFICATIONS_SEEN_PATH
templates.env.globals["notifications_label"] = NOTIFICATIONS_LABEL
templates.env.globals["notification_views"] = NOTIFICATION_VIEW_LABELS
templates.env.globals["bell_path"] = BELL_PARTIAL_PATH
templates.env.globals["bell_most"] = BELL_MOST
templates.env.filters["update_time"] = releases.update_time
templates.env.filters["runtime"] = fmt.runtime_text
templates.env.globals["image_size"] = ImageSize
templates.env.globals["cast_partial_path"] = CAST_PARTIAL_PATH
templates.env.globals["titles_path"] = TITLES_PATH
templates.env.globals["people_path"] = PEOPLE_PATH
templates.env.globals["open_page_label"] = OPEN_PAGE_LABEL
templates.env.globals["other_results_label"] = OTHER_RESULTS_LABEL
templates.env.globals["see_all_cast_label"] = SEE_ALL_CAST_LABEL
templates.env.globals["read_more_label"] = READ_MORE_LABEL
templates.env.globals["read_less_label"] = READ_LESS_LABEL
templates.env.globals["biography_preview_chars"] = BIOGRAPHY_PREVIEW_CHARS
templates.env.globals["see_all_crew_label"] = SEE_ALL_CREW_LABEL
templates.env.globals["appearance_path"] = APPEARANCE_PATH
templates.env.globals["theme_labels"] = THEME_LABELS
templates.env.globals["theme_mode_labels"] = THEME_MODE_LABELS
templates.env.globals["settings_path"] = SETTINGS_PATH
templates.env.globals["settings_group"] = SettingsGroup
templates.env.globals["settings_group_labels"] = SETTINGS_GROUP_LABELS
templates.env.globals["setting_source_labels"] = SETTING_SOURCE_LABELS
templates.env.filters["setting_name"] = setting_name
templates.env.globals["people_changed_event"] = PEOPLE_CHANGED_EVENT
templates.env.globals["recipients_changed_event"] = RECIPIENTS_CHANGED_EVENT
templates.env.globals["bot_people_path"] = BOT_PEOPLE_PARTIAL_PATH
templates.env.globals["bot_people_section_id"] = BOT_PEOPLE_SECTION_ID
templates.env.globals["bot_person_state"] = BotPersonState
templates.env.globals["messages_path"] = MESSAGES_PARTIAL_PATH
templates.env.globals["messages_section_id"] = MESSAGES_SECTION_ID
templates.env.globals["messages_refresh_seconds"] = MESSAGES_REFRESH_SECONDS
templates.env.globals["recipient_tail_length"] = RECIPIENT_TAIL_LENGTH
templates.env.globals["gateway_down_text"] = GATEWAY_DOWN_TEXT
templates.env.globals["notice_state"] = NoticeState
templates.env.globals["notice_state_labels"] = NOTICE_STATE_LABELS
templates.env.globals["notice_state_classes"] = NOTICE_STATE_CLASSES
templates.env.globals["notice_detail_text"] = NOTICE_DETAIL_TEXT
templates.env.globals["notice_warning_text"] = NOTICE_WARNING_TEXT
templates.env.globals["start_page_labels"] = START_PAGE_LABELS
templates.env.globals["minutes_per_hour"] = MINUTES_PER_HOUR


def remembered[Choice: StrEnum](request: Request, cookie: str, default: Choice) -> Choice:
    """The cookie's value, or ``default`` when it is missing or unknown."""
    try:
        return type(default)(request.cookies.get(cookie, default))
    except ValueError:
        return default


def render(
    request: Request,
    name: str,
    context: dict[str, Any],
    status_code: int = status.HTTP_200_OK,
    headers: dict[str, str] | None = None,
) -> HTMLResponse:
    appearance = {
        "theme": remembered(request, THEME_COOKIE, DEFAULT_THEME),
        "theme_mode": remembered(request, THEME_MODE_COOKIE, DEFAULT_THEME_MODE),
        "start_page": remembered(request, START_PAGE_COOKIE, DEFAULT_START_PAGE),
    }
    return templates.TemplateResponse(
        request, name, {**appearance, **context}, status_code=status_code, headers=headers
    )


_DIALOG_TEMPLATE = "partials/dialog.html"


def outcome_dialog(
    request: Request,
    title: str,
    status_code: int = status.HTTP_200_OK,
    template: str = _DIALOG_TEMPLATE,
    **context: Any,
) -> HTMLResponse:
    """A dialog over the page, whatever element the request was aimed at, so
    the outcome never overwrites a row or a set of buttons."""
    headers = {"HX-Retarget": f"#{DIALOG_SLOT_ID}", "HX-Reswap": "innerHTML"}
    return render(request, template, {"title": title, **context}, status_code, headers)


def failure_dialog(
    request: Request,
    message: str,
    status_code: int = status.HTTP_502_BAD_GATEWAY,
    title: str = ACTION_FAILED_TITLE,
) -> HTMLResponse:
    return outcome_dialog(request, title, status_code, message=message)
