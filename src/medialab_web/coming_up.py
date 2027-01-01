"""How the cards of Coming Up read. See "Part 2" in ``docs/specs/household.md``."""

from collections import Counter

from medialab_contracts import (
    AttentionAction,
    AttentionCause,
    AttentionItem,
    AttentionKind,
    ComingUpCard,
    ComingUpPart,
    ComingUpResponse,
    FollowedTitle,
    FollowLevel,
    MediaType,
    PartState,
    ReleaseKind,
)

from medialab_web.constants import (
    ALMOST_READY_LABEL,
    COMING_UP_ID_PREFIX,
    DELAYED_LABEL,
    IN_LIBRARY_LABEL,
    LOOKING_LABEL,
    NEXT_EPISODE_TEXT,
    RELEASE_KIND_TEXT,
    WAITS_FOR_ADMIN_LABEL,
    WHOLE_SHOW_TEXT,
)
from medialab_web.format import (
    coming_up_id,
    format_eta,
    format_percent,
    job_url,
    title_url,
)
from medialab_web.releases import by_nearness, day_text, listed_name

TitleKey = tuple[MediaType, int]

_WAITING_TURN_TEXT = "Waiting for its turn"
_NO_PROGRESS_TEXT = "Downloading"
_PROBLEM_KINDS = frozenset({AttentionKind.STUCK_DOWNLOAD, AttentionKind.MOVIE_STOPPED})
_ASKED_FIRST = {
    AttentionAction.GIVE_UP: "Give up on {title}? It is not looked for anymore.",
    AttentionAction.DECLINE: "Do not add {title}?",
    AttentionAction.APPROVE_ADMIN: "Let {title} in as an admin? An admin can change and delete"
    " everything.",
    AttentionAction.REFUSE: "Do not let {title} in?",
    AttentionAction.WRONG_SHOW: "Delete this download? It is never picked for {title} again.",
}
_STATE_COUNT_TEXT = {
    PartState.DOWNLOADING: "{count} downloading",
    PartState.FINISHING: "{count} almost ready",
    PartState.WAITING: "{count} waiting",
    PartState.READY: "{count} ready",
}
# The part of a movie with two copies that its card shows.
_NEWS_FIRST = list(_STATE_COUNT_TEXT)


def card_id(card: ComingUpCard | FollowedTitle) -> str:
    """Stable, so that the page can draw itself again around an open card."""
    if isinstance(card, FollowedTitle) or card.tmdb_id or not card.parts:
        return coming_up_id(card)
    return f"{COMING_UP_ID_PREFIX}{card.parts[0].job_id}"


def has_something_ready(card: ComingUpCard) -> bool:
    return any(part.state is PartState.READY for part in card.parts)


def scope_text(scope: ComingUpPart) -> str:
    """``Season 2, episode 6``, ``Season 2`` or ``The whole show``."""
    if scope.season is None:
        return WHOLE_SHOW_TEXT
    episode = "" if scope.episode is None else f", episode {scope.episode}"
    return f"Season {scope.season}{episode}"


def part_text(part: ComingUpPart) -> str:
    if part.state is PartState.READY:
        return IN_LIBRARY_LABEL
    if part.state is PartState.FINISHING:
        return ALMOST_READY_LABEL
    if part.state is PartState.WAITING:
        return _WAITING_TURN_TEXT
    if part.progress is None:
        return _NO_PROGRESS_TEXT
    text = format_percent(part.progress.progress)
    if part.progress.eta_seconds is None:
        return text
    return f"{text}, {format_eta(part.progress.eta_seconds)} left"


def movie_part(card: ComingUpCard) -> ComingUpPart | None:
    """What the card of a movie shows; ``None`` while a copy is looked for."""
    if card.looking_for:
        return None
    return min(card.parts, key=lambda part: _NEWS_FIRST.index(part.state), default=None)


def counts_text(card: ComingUpCard) -> str:
    """``2 downloading, 5 ready, looking for 1 more`` of a show."""
    states = Counter(part.state for part in card.parts)
    texts = [
        text.format(count=states[state])
        for state, text in _STATE_COUNT_TEXT.items()
        if states[state]
    ]
    if card.looking_for:
        more = " more" if card.parts else f" episode{'' if card.looking_for == 1 else 's'}"
        texts.append(f"looking for {card.looking_for}{more}")
    text = ", ".join(texts)
    return text[:1].upper() + text[1:]


def card_text(card: ComingUpCard) -> str:
    if card.media_type is MediaType.SHOW:
        return counts_text(card)
    part = movie_part(card)
    if part is None:
        return LOOKING_LABEL
    # The heading above it says that it is ready.
    return "" if part.state is PartState.READY else part_text(part)


def next_text(card: ComingUpCard) -> str:
    """The next date of a title that has something now."""
    release = card.next_release
    if release is None:
        return ""
    day = day_text(release.day)
    if release.kind is ReleaseKind.SEASON_START:
        return f"Season {release.season} starts {day}."
    if release.kind is ReleaseKind.EPISODE:
        return NEXT_EPISODE_TEXT.format(day=day)
    return f"{RELEASE_KIND_TEXT[release.kind]} {day}."


def hold_text(card: ComingUpCard) -> str:
    """What keeps the title from going on."""
    if card.waits_for_admin:
        return WAITS_FOR_ADMIN_LABEL
    return DELAYED_LABEL if card.is_delayed else ""


_DOWNLOADED_CAUSES = frozenset(
    {AttentionCause.RENAME, AttentionCause.SCAN, AttentionCause.MAY_BE_WRONG}
)


def choice_url(item: AttentionItem) -> str:
    """Where another version of it is chosen."""
    return title_url(item) if item.job_id is None else job_url(item.job_id)


def can_be_called_off(item: AttentionItem) -> bool:
    """Whether its owner can still drop it. What was downloaded is for an admin."""
    return bool(item.tmdb_id) and item.cause not in _DOWNLOADED_CAUSES


def question(item: AttentionItem, action: AttentionAction) -> str:
    """What is asked before the action; empty when it can be made up for."""
    return _ASKED_FIRST.get(action, "").format(title=item.title)


def _posted_movies(page: ComingUpResponse) -> int:
    """The movies on the list for news only."""
    not_out = page.not_out
    titles: list[FollowedTitle | ComingUpCard] = [
        *page.downloading,
        *page.waiting,
        *page.ready,
        *page.out_now,
        *not_out.releases,
        *not_out.in_cinemas,
        *not_out.undated,
        *not_out.ended,
    ]
    return len(
        {
            title.tmdb_id
            for title in titles
            if title.media_type is MediaType.MOVIE and title.level is FollowLevel.UPDATES
        }
    )


def page_context(page: ComingUpResponse) -> dict[str, object]:
    not_out = page.not_out
    return {
        "page": page,
        "problems": Counter(
            (item.media_type, item.tmdb_id)
            for item in page.attention
            if item.tmdb_id and item.kind in _PROBLEM_KINDS
        ),
        "attention_count": len(page.attention),
        "problem_titles": list(dict.fromkeys(listed_name(item) for item in page.attention)),
        "dated": by_nearness(not_out.releases),
        "has_not_out": bool(
            not_out.releases or not_out.in_cinemas or not_out.undated or not_out.ended
        ),
        "posted_movies": _posted_movies(page),
    }


def has_progress(page: ComingUpResponse) -> bool:
    return any(part.progress is not None for card in page.downloading for part in card.parts)
