"""How the cards of titles read. See "Part 2" in ``docs/specs/title-status.md``."""

from collections.abc import Sequence
from itertools import groupby

from medialab_contracts import (
    STUCK_LABELS,
    AttentionAction,
    AttentionCause,
    AttentionItem,
    AttentionKind,
    ComingUpCard,
    ComingUpPart,
    ComingUpResponse,
    FollowedTitle,
    FollowLevel,
    GroupRun,
    MediaType,
    MissedPart,
    MissReason,
    PartState,
    ReleaseKind,
    SearchOption,
    StuckGroup,
    StuckReason,
    attention_label,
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
_NOT_FOUND_TEXT = "No good copy found"
_CODES_SHOWN = 3
# What a count says, and what it says of one.
_COUNT_TEXTS = (
    ("downloading", "{n} downloading", None),
    ("slow", "{n} slow", None),
    ("starting", "{n} waiting to start", None),
    ("needs_you", "{n} need you", "1 needs you"),
    ("with_admin", "{n} waiting for an admin", None),
    ("not_found", "{n} not found", None),
    ("looking_for", "looking for {n}", None),
    ("gone", "{n} not in the library", None),
)
_MISS_TEXTS = {
    MissReason.FEW_SHARERS: ("{n} have too few sharers", "1 has too few sharers"),
    MissReason.OTHER_QUALITY: (
        "{n} only exist in another quality",
        "1 only exists in another quality",
    ),
    MissReason.FAILED_BEFORE: (
        "{n} only have copies that failed before",
        "1 only has copies that failed before",
    ),
    MissReason.NOT_LISTED: ("{n} were not found at all", "1 was not found at all"),
}
_MOVIE_MISS_TEXT = {
    MissReason.FEW_SHARERS: "too few sharers",
    MissReason.OTHER_QUALITY: "only in another quality",
    MissReason.FAILED_BEFORE: "only copies that failed before",
    MissReason.NOT_LISTED: "not found at all",
}
CARD_KINDS = frozenset(
    {AttentionKind.STUCK_DOWNLOAD, AttentionKind.OVER_LIMIT, AttentionKind.MOVIE_STOPPED}
)
"""Shown on the card of their title; the others stand by themselves."""
# Where the reason alone does not say what is asked.
_EXPLAINED = frozenset({StuckReason.MAY_BE_WRONG, StuckReason.OVER_LIMIT})
_ASKED_FIRST = {
    AttentionAction.GIVE_UP: "Give up on {title}? {what} is not looked for anymore.",
    AttentionAction.DECLINE: "Do not add {title}?",
    AttentionAction.APPROVE_ADMIN: "Let {title} in as an admin? An admin can change and delete"
    " everything.",
    AttentionAction.REFUSE: "Do not let {title} in?",
    AttentionAction.WRONG_SHOW: "Delete this download? It is never picked for {title} again.",
}
# The part of a movie with two copies that its card shows.
_NEWS_FIRST = [
    PartState.DOWNLOADING,
    PartState.FINISHING,
    PartState.SLOW,
    PartState.WAITING,
    PartState.READY,
]


def card_id(card: ComingUpCard | FollowedTitle) -> str:
    """Stable, so that the page can draw itself again around an open card."""
    if isinstance(card, FollowedTitle) or card.tmdb_id or not card.job_id:
        return coming_up_id(card)
    return f"{COMING_UP_ID_PREFIX}{card.job_id}"


def has_something_ready(card: ComingUpCard) -> bool:
    """In the library, however long ago."""
    return card.counts.ready > 0


def scope_text(scope: ComingUpPart | AttentionItem) -> str:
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
    if part.state is PartState.SLOW:
        return f"{text}, no data for an hour"
    if part.progress.eta_seconds is None:
        return text
    return f"{text}, {format_eta(part.progress.eta_seconds)} left"


def movie_part(card: ComingUpCard) -> ComingUpPart | None:
    """What the card of a movie shows; ``None`` while a copy is looked for."""
    if card.looking_for:
        return None
    return min(card.parts, key=lambda part: _NEWS_FIRST.index(part.state), default=None)


def _capitalized(text: str) -> str:
    return text[:1].upper() + text[1:]


def _ready_text(card: ComingUpCard) -> str:
    ready, asked = card.counts.ready, card.counts.asked
    if not asked:
        return f"{ready} ready" if ready else ""
    if ready == asked:
        return f"all {asked} ready"
    return f"{ready} of {asked} ready"


def counts_text(card: ComingUpCard) -> str:
    """``6 of 62 ready, 2 downloading, 15 need you, 29 not found`` of a show."""
    texts = [_ready_text(card)]
    for name, text, of_one in _COUNT_TEXTS:
        count = getattr(card.counts, name)
        if count:
            texts.append(of_one if of_one and count == 1 else text.format(n=count))
    asks = next((g.reason for g in card.groups if any(i.actions for i in g.items)), None)
    if asks is not None and not card.counts.needs_you:
        # Nothing that can be counted, like the rest of a show that is over the limit.
        label = STUCK_LABELS[asks]
        texts.append(label[0].lower() + label[1:])
    return _capitalized(", ".join(text for text in texts if text))


def card_text(card: ComingUpCard) -> str:
    if card.media_type is MediaType.SHOW:
        return counts_text(card)
    if card.groups:
        return STUCK_LABELS[card.groups[0].reason]
    if card.not_found:
        return f"{_NOT_FOUND_TEXT}: {_MOVIE_MISS_TEXT[card.not_found[0].reason]}"
    if card.looking_for:
        return LOOKING_LABEL
    part = movie_part(card)
    # The heading above it says that it is ready.
    return "" if part is None or part.state is PartState.READY else part_text(part)


# What is behind the counts, by reason


def _code(scope: AttentionItem | MissedPart) -> tuple[str, str]:
    """``("S6", "E5")``, the parts of an episode's name."""
    if scope.season is None:
        return WHOLE_SHOW_TEXT, ""
    if scope.episode is None:
        return f"Season {scope.season}", ""
    return f"S{scope.season}", f"E{scope.episode}"


def codes_text(
    scopes: Sequence[AttentionItem] | Sequence[MissedPart], shown: int | None = _CODES_SHOWN
) -> str:
    """``S6 E5, E7, E8 and 10 more``; all of them without ``shown``."""
    codes = [_code(scope) for scope in scopes][:shown]
    seasons = []
    for season, of_season in groupby(codes, key=lambda code: code[0]):
        episodes = ", ".join(episode for _, episode in of_season if episode)
        seasons.append(f"{season} {episodes}".strip())
    left = len(scopes) - len(codes)
    return ", ".join(seasons) + (f" and {left} more" if left else "")


def group_title(group: StuckGroup) -> str:
    """``Nobody shares these, 13 episodes``."""
    label, count = STUCK_LABELS[group.reason], len(group.items)
    if any(item.episode is None for item in group.items):
        return label if count == 1 else f"{label}, {count} downloads"
    return f"{label}, {count} episode{'' if count == 1 else 's'}"


def item_text(item: AttentionItem) -> str:
    """One thing in a group: in full where the reason leaves something to say."""
    if item.reason in _EXPLAINED or not item.actions or item.media_type is MediaType.MOVIE:
        return item.text
    arrived = f", {format_percent(item.progress)}" if item.progress else ""
    return f"{scope_text(item)}{arrived}"


def item_name(item: AttentionItem) -> str:
    """Tells its buttons from those of another episode."""
    if item.media_type is not MediaType.SHOW:
        return item.title
    return f"{item.title}, {scope_text(item)}"


def missed_by_reason(card: ComingUpCard) -> list[tuple[str, str]]:
    """How many are missing for each reason, and which."""
    rows = []
    for reason, (text, of_one) in _MISS_TEXTS.items():
        missed = [part for part in card.not_found if part.reason is reason]
        if missed:
            count = of_one if len(missed) == 1 else text.format(n=len(missed))
            rows.append((count, codes_text(missed, shown=None)))
    return rows


def missed_title(card: ComingUpCard) -> str:
    """``No good copy found, 29 episodes``."""
    count = len(card.not_found)
    return f"{_NOT_FOUND_TEXT}, {count} episode{'' if count == 1 else 's'}"


def has_more(card: ComingUpCard) -> bool:
    """Whether there is something to open the card for."""
    is_show = card.media_type is MediaType.SHOW
    return bool(card.groups or card.search) or (is_show and bool(card.parts or card.not_found))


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


def can_be_called_off(card: ComingUpCard) -> bool:
    """Whether there is something left to drop. What was downloaded is for an admin."""
    items = [item for group in card.groups for item in group.items]
    return (
        bool(card.looking_for)
        or any(part.state is not PartState.READY for part in card.parts)
        or any(item.cause not in _DOWNLOADED_CAUSES for item in items)
    )


def question(item: AttentionItem, action: AttentionAction) -> str:
    """What is asked before the action; empty when it can be made up for."""
    is_part = item.media_type is MediaType.SHOW and item.season is not None
    gives_up_part = is_part and action is AttentionAction.GIVE_UP
    part = "season" if item.episode is None else "episode"
    return _ASKED_FIRST.get(action, "").format(
        title=item_name(item) if gives_up_part else item.title,
        what=f"Only this {part}" if gives_up_part else "It",
    )


def group_actions(group: StuckGroup) -> list[tuple[AttentionAction, list[str]]]:
    """Each answer for several of them, with the ids of those that offer it."""
    return [
        (action, [item.id for item in group.items if action in item.actions])
        for action in group.actions
    ]


def group_question(group: StuckGroup, action: AttentionAction, count: int) -> str:
    """What is asked before an answer for several; empty when it can be made up for."""
    title = group.items[0].title
    if action is AttentionAction.GIVE_UP:
        return f"Give up on {count} downloads of {title}? They are not looked for anymore."
    if action is AttentionAction.TRY_ANOTHER and group.reason is StuckReason.STOPPED_PARTWAY:
        return (
            f"Look for other copies of {count} downloads of {title}?"
            " What arrived of them so far is deleted once another copy is found."
        )
    return ""


def run_text(run: GroupRun | None) -> str:
    """How far an answer for several is, or what came of it."""
    if run is None:
        return ""
    if not run.is_running:
        return run.text
    return f"{attention_label(run.action)}: {run.done} of {run.total} done"


SEARCH_OPTIONS = (
    ("Lower quality", (SearchOption.LOWER_QUALITY,)),
    ("Fewer sharers", (SearchOption.FEWER_SHARERS,)),
    ("Both", tuple(SearchOption)),
)
"""The buttons of Other options."""


def search_target(
    group: StuckGroup | None = None, missed: Sequence[MissedPart] = ()
) -> dict[str, list[str]]:
    """What a search is sent: the stuck downloads that another copy can replace, or the
    episodes that were not found."""
    items = group.items if group is not None else []
    return {
        "item_ids": [i.id for i in items if AttentionAction.TRY_ANOTHER in i.actions],
        "episodes": [f"{part.season}x{part.episode}" for part in missed],
    }


def _posted_movies(page: ComingUpResponse) -> int:
    """The movies on the list for news only."""
    not_out = page.not_out
    titles: list[FollowedTitle | ComingUpCard] = [
        *page.needs_you,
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
    other_items = [item for item in page.attention if item.kind not in CARD_KINDS]
    titles = [*other_items, *page.needs_you]
    return {
        "page": page,
        "other_items": other_items,
        "attention_count": len(titles),
        "problem_titles": list(dict.fromkeys(listed_name(title) for title in titles)),
        "dated": by_nearness(not_out.releases),
        "has_not_out": bool(
            not_out.releases or not_out.in_cinemas or not_out.undated or not_out.ended
        ),
        "posted_movies": _posted_movies(page),
    }


def count_attention(items: Sequence[AttentionItem]) -> int:
    """As many as the page lists: what is about one title counts once."""
    return len(
        {
            (item.media_type, item.tmdb_id) if item.tmdb_id and item.kind in CARD_KINDS else item.id
            for item in items
            if item.actions
        }
    )


def has_progress(page: ComingUpResponse) -> bool:
    cards = [*page.needs_you, *page.downloading]
    if any(part.progress is not None for card in cards for part in card.parts):
        return True
    cards += [*page.waiting, *page.ready]
    return any(
        work is not None and work.is_running
        for work in (*page.other_runs, *(w for card in cards for w in (card.run, card.search)))
    )
