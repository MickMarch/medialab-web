from medialab_contracts import (
    API_PREFIX,
    BestDownloadRequest,
    BestDownloadResult,
    ExistingCopy,
    MediaType,
    TorrentSearchProgress,
)

from medialab_web.client._base import _BaseClient
from medialab_web.constants import BEST_DOWNLOAD_TIMEOUT_SECONDS
from medialab_web.schemas.downloads import DownloadResponse
from medialab_web.schemas.errors import GatewayError
from medialab_web.schemas.torrents import TorrentSearchResponse

_DOWNLOAD_ACCEPTED = 202


class _TorrentsMixin(_BaseClient):
    async def search_torrents(
        self,
        query: str,
        media_type: MediaType,
        season: int | None = None,
        episode: int | None = None,
        alt_query: str | None = None,
        title: str | None = None,
        year: int | None = None,
    ) -> TorrentSearchResponse | None:
        # title and year only mark which results are for that title.
        params = _search_params(query, media_type, season, episode, alt_query)
        if title:
            params["title"] = title
        if year is not None:
            params["year"] = year
        data = await self._get(
            f"{API_PREFIX}/search/torrents",
            params=params,
            timeout=self._torrent_search_timeout,
        )
        return self._parse(TorrentSearchResponse, data)

    async def search_progress(
        self,
        query: str,
        media_type: MediaType,
        season: int | None = None,
        episode: int | None = None,
        alt_query: str | None = None,
    ) -> TorrentSearchProgress | None:
        # Same parameters as search_torrents: the downloader reports on the
        # patterns that search runs. Cheap at the gateway; polled once a second.
        data = await self._get(
            f"{API_PREFIX}/search/torrents/progress",
            params=_search_params(query, media_type, season, episode, alt_query),
        )
        return self._parse(TorrentSearchProgress, data)

    async def download(
        self,
        source_url: str,
        media_type: MediaType,
        tmdb_id: int,
        release_name: str = "",
        season: int | None = None,
        episode: int | None = None,
        existing: ExistingCopy = ExistingCopy.ASK,
    ) -> DownloadResponse | GatewayError | None:
        # source_url is whatever the picked result carried - a magnet or an http
        # .torrent URL. The gateway resolves placement and fans out; it requires
        # media_type + tmdb_id (no title guessing). season and episode record
        # the scope the torrent was searched with; a whole-series job sends neither.
        # existing says what to do about a copy of the movie in the library; asking
        # comes back as a refusal the user answers.
        body = _download_body(source_url, media_type, tmdb_id, release_name, season, episode)
        body["existing"] = existing.value
        data = await self._post_or_error(
            f"{API_PREFIX}/download", json=body, expected_status=_DOWNLOAD_ACCEPTED
        )
        return _parse_download(data)

    async def download_best(
        self, request: BestDownloadRequest
    ) -> BestDownloadResult | GatewayError | None:
        """The gateway picks and starts it, or offers a lower resolution."""
        data = await self._post_or_error(
            f"{API_PREFIX}/download/best",
            json=request.model_dump(mode="json"),
            timeout=BEST_DOWNLOAD_TIMEOUT_SECONDS,
        )
        if isinstance(data, GatewayError):
            return data
        return self._parse(BestDownloadResult, data)

    async def redo(
        self,
        job_id: str,
        source_url: str,
        media_type: MediaType,
        tmdb_id: int,
        release_name: str,
        *,
        season: int | None = None,
        episode: int | None = None,
    ) -> DownloadResponse | GatewayError | None:
        # Same body as download, posted to the finished job: the gateway deletes
        # the original and submits the replacement as one action. It refuses a
        # job that is not DONE or whose deletion plan is refused (409), so None
        # means nothing was changed.
        body = _download_body(source_url, media_type, tmdb_id, release_name, season, episode)
        data = await self._post_or_error(
            f"{API_PREFIX}/jobs/{job_id}/redo", json=body, expected_status=_DOWNLOAD_ACCEPTED
        )
        return _parse_download(data)


def _parse_download(data: dict | GatewayError | None) -> DownloadResponse | GatewayError | None:
    if isinstance(data, GatewayError):
        return data
    return _BaseClient._parse(DownloadResponse, data)


def _search_params(
    query: str,
    media_type: MediaType,
    season: int | None,
    episode: int | None,
    alt_query: str | None,
) -> dict[str, str | int]:
    params: dict[str, str | int] = {"query": query, "media_type": media_type.value}
    if alt_query:
        params["alt_query"] = alt_query
    if season is not None:
        params["season"] = season
    if episode is not None:
        params["episode"] = episode
    return params


def _download_body(
    source_url: str,
    media_type: MediaType,
    tmdb_id: int,
    release_name: str,
    season: int | None,
    episode: int | None,
) -> dict[str, str | int]:
    body: dict[str, str | int] = {
        "source_url": source_url,
        "media_type": media_type.value,
        "tmdb_id": tmdb_id,
        "release_name": release_name,
    }
    if season is not None:
        body["season"] = season
    if episode is not None:
        body["episode"] = episode
    return body
