from medialab_web.client._bot_people import _BotPeopleMixin
from medialab_web.client._coming_up import _ComingUpMixin
from medialab_web.client._discover import _DiscoverMixin
from medialab_web.client._household import _HouseholdMixin
from medialab_web.client._jobs import _JobsMixin
from medialab_web.client._library import _LibraryMixin
from medialab_web.client._notices import _NoticesMixin
from medialab_web.client._notifications import _NotificationsMixin
from medialab_web.client._people import _PeopleMixin
from medialab_web.client._settings import _SettingsMixin
from medialab_web.client._shows import _ShowsMixin
from medialab_web.client._status import _StatusMixin
from medialab_web.client._tmdb import _TmdbMixin
from medialab_web.client._torrents import _TorrentsMixin
from medialab_web.client._watchlist import _WatchlistMixin


class OrchestratorClient(
    _TmdbMixin,
    _TorrentsMixin,
    _StatusMixin,
    _JobsMixin,
    _SettingsMixin,
    _DiscoverMixin,
    _ShowsMixin,
    _WatchlistMixin,
    _PeopleMixin,
    _NoticesMixin,
    _NotificationsMixin,
    _BotPeopleMixin,
    _LibraryMixin,
    _ComingUpMixin,
    _HouseholdMixin,
):
    """The web UI's single downstream dependency: the medialab-orchestrator gateway."""
