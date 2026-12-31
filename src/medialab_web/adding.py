"""Putting a title on the list, whichever button asked for it."""

from medialab_contracts import (
    FollowLevel,
    FollowRequest,
    FollowStart,
    FollowStartMode,
    MediaType,
    MovieFollowRequest,
    WatchlistItem,
    WatchlistKind,
)

from medialab_web.client import OrchestratorClient
from medialab_web.schemas.discover import CardItem


def usual_request(item: CardItem, level: FollowLevel) -> FollowRequest | MovieFollowRequest:
    """Without a resolution, so the gateway takes the one from the settings."""
    if item.media_type is MediaType.MOVIE:
        return MovieFollowRequest(level=level)
    return FollowRequest(start=FollowStart(mode=FollowStartMode.NEW_ONLY), level=level)


async def _put_on_list(client: OrchestratorClient, item: CardItem) -> WatchlistItem | None:
    """Its entry, with its options when it is on the list already."""
    return await client.add_to_watchlist(item.media_type, item.tmdb_id, item.watchlist_request())


async def follow_title(
    client: OrchestratorClient, item: CardItem, request: FollowRequest | MovieFollowRequest
) -> WatchlistItem | None:
    """Follow the title with these options, on the list or not. One that could
    not be followed is not left on it."""
    is_new = False
    if not item.on_watchlist:
        added = await _put_on_list(client, item)
        if added is None:
            return None
        # The page may be old: a title that was started since stays.
        is_new = added.kind is WatchlistKind.SAVED
    followed = None
    try:
        if isinstance(request, FollowRequest):
            followed = await client.follow_show(item.tmdb_id, request)
        else:
            followed = await client.follow_movie(item.tmdb_id, request)
    finally:
        if followed is None and is_new:
            await client.remove_from_watchlist(item.media_type, item.tmdb_id)
    return followed


async def follow_as_usual(
    client: OrchestratorClient, item: CardItem, level: FollowLevel, *, is_admin: bool
) -> WatchlistItem | None:
    """A title that is on the list keeps its options and changes its level, also
    when it was put there after the page was drawn. Changing the level is for an
    admin; anybody else adds the title with the usual options."""
    if not item.on_watchlist:
        added = await _put_on_list(client, item)
        if added is None:
            return None
        if added.kind is WatchlistKind.FOLLOWING:
            item = item.as_listed(added)
    if item.following and is_admin:
        change = client.resume_follow if level is FollowLevel.DOWNLOAD else client.pause_follow
        return await change(item.media_type, item.tmdb_id)
    return await follow_title(client, item, usual_request(item, level))
