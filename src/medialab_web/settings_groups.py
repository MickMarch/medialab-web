"""Where each gateway setting shows on the Settings page, and its plain name.

The gateway lists settings per service; a person looks for them by what they do.
A setting missing here shows under System by its key, so none can disappear.
"""

from collections.abc import Mapping, Sequence
from enum import StrEnum

from medialab_contracts import SettingSource, SettingView


class SettingsGroup(StrEnum):
    PEOPLE = "people"
    DISCORD = "discord"
    DOWNLOADS = "downloads"
    FOLLOWING = "following"
    SYSTEM = "system"
    MAINTENANCE = "maintenance"


SETTINGS_GROUP_LABELS = {
    SettingsGroup.PEOPLE: "People",
    SettingsGroup.DISCORD: "Discord",
    SettingsGroup.DOWNLOADS: "Downloads",
    SettingsGroup.FOLLOWING: "Coming Up",
    SettingsGroup.SYSTEM: "System",
    SettingsGroup.MAINTENANCE: "Maintenance",
}
SETTING_SOURCE_LABELS = {
    SettingSource.DEFAULT: "default",
    SettingSource.ENV: "from .env",
    SettingSource.OVERRIDE: "changed here",
}
DEFAULT_SETTINGS_GROUP = SettingsGroup.PEOPLE
# These have no settings of the gateway.
GROUPS_WITHOUT_ROWS = frozenset({SettingsGroup.PEOPLE, SettingsGroup.MAINTENANCE})

_NAMES: dict[SettingsGroup, dict[str, str]] = {
    SettingsGroup.DISCORD: {
        "media_notice_detail": "What a message says",
        "web_address": "Address of this page",
        "notice_overdue_minutes": "Warn when a message is late (minutes)",
    },
    SettingsGroup.DOWNLOADS: {
        "preferred_resolution": "Resolution to look for first",
        "pick_resolution_fallback": "When that resolution is missing",
        "target_language": "Language",
        "audio_language_filter": "Releases in other languages",
        "minimum_seeders": "Fewest seeders",
        "search_timeout_seconds": "Longest search (seconds)",
        "unstarted_copy_hours": "Look for another copy of one that never starts after (hours)",
        "dead_copy_hours": "Ask about a download that stopped partway after (hours)",
        "limit_request_gb": "Most a general user may add of one title (GB)",
        "limit_free_disk_gb": "Disk space a general user leaves free (GB)",
    },
    SettingsGroup.FOLLOWING: {
        "follow_delay_hours": "Wait after an episode airs (hours)",
        "follow_minimum_seeders": "Fewest seeders",
        "follow_poll_interval_seconds": "Time between checks (seconds)",
        "follow_max_submissions_per_tick": "Downloads of one show at a time",
        "movie_check_interval_hours": "Time between searches for a movie (hours)",
        "movie_home_fallback_days": "When a movie counts as out at home (days)",
        "follow_pack_minimum_seeders": "Season pack: fewest seeders",
        "follow_pack_timeout_seconds": "Season pack: longest search (seconds)",
        "follow_pack_retry_minimum_seeders": "Season pack, second try: fewest seeders",
        "follow_pack_retry_timeout_seconds": "Season pack, second try: longest search (seconds)",
    },
    SettingsGroup.SYSTEM: {
        "auto_resume_max": "Tries to resume a stalled download",
        "auto_retry_max": "Tries for a failed job",
        "health_poll_interval_seconds": "Time between checks of the jobs (seconds)",
        "credential_check_interval_seconds": "Time between checks of the keys (seconds)",
        "search_concurrency": "Searches at the same time",
        "cache_expiration_seconds": "Keep search results (seconds)",
        "discover_cache_seconds": "Keep Discover lists (seconds)",
        "people_cache_seconds": "Keep people (seconds)",
    },
}
_KEYS = [key for names in _NAMES.values() for key in names]
_GROUP_BY_KEY = {key: group for group, names in _NAMES.items() for key in names}


def setting_name(key: str) -> str:
    return _NAMES[_GROUP_BY_KEY[key]][key] if key in _GROUP_BY_KEY else key


def group_rows(
    services: Mapping[str, Sequence[SettingView]], group: SettingsGroup
) -> list[tuple[str, SettingView]]:
    """The settings of ``group`` with their service, in the order named above."""
    rows = [
        (service, view)
        for service, views in services.items()
        for view in views
        if _GROUP_BY_KEY.get(view.key, SettingsGroup.SYSTEM) is group
    ]
    order = {key: place for place, key in enumerate(_KEYS)}
    return sorted(rows, key=lambda row: order.get(row[1].key, len(order)))
