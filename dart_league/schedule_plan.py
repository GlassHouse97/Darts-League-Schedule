"""Build an as-played history and a balanced plan for the remaining games."""

from __future__ import annotations

import itertools
from collections import Counter, defaultdict
from dataclasses import dataclass
from math import ceil

from .schedule_status import DivisionScheduleStatus, ScheduledGameStatus


@dataclass(frozen=True)
class AddedGame:
    """A missed or incomplete game added to a later week's schedule."""

    item: ScheduledGameStatus
    planned_week: int
    after_slot: int
    vacancy_slot: int | None

    @property
    def uses_vacancy(self) -> bool:
        return self.vacancy_slot is not None


@dataclass(frozen=True)
class FutureWeekPlan:
    week: int
    original_rows: list[ScheduledGameStatus]
    additions: list[AddedGame]
    player_counts: dict[int, int]


@dataclass(frozen=True)
class DivisionSchedulePlan:
    status: DivisionScheduleStatus
    latest_actual_week: int
    actual_weeks: dict[int, list[ScheduledGameStatus]]
    future_weeks: list[FutureWeekPlan]
    player_limits: dict[int, int]


def _needs_future(item: ScheduledGameStatus) -> bool:
    return item.state in ("remaining", "incomplete")


def _assignment_score(
    assignment: tuple[int, ...],
    backlog: list[ScheduledGameStatus],
    fixed_counts: dict[int, Counter],
    fixed_games: Counter,
    fixed_pairs: dict[int, Counter],
    limits: dict[int, int],
    vacancies: Counter,
    future_weeks: tuple[int, ...],
) -> tuple | None:
    counts = {week: Counter(fixed_counts[week]) for week in future_weeks}
    game_counts = Counter(fixed_games)
    pair_counts = {week: Counter(fixed_pairs[week]) for week in future_weeks}
    additions = Counter()
    for item, week in zip(backlog, assignment, strict=True):
        counts[week][item.game.a] += 1
        counts[week][item.game.b] += 1
        game_counts[week] += 1
        additions[week] += 1
        pair_counts[week][frozenset((item.game.a, item.game.b))] += 1
    if any(
        counts[week][seat] > limits[seat]
        for week in future_weeks
        for seat in range(1, 7)
    ):
        return None
    # Nine games is already a long league night. Player-specific limits can
    # force a higher theoretical capacity later in a season, but not in the
    # current Week 3-5 planning window.
    week_cap = max(9, ceil(sum(game_counts.values()) / len(future_weeks)) + 1)
    if any(game_counts[week] > week_cap for week in future_weeks):
        return None

    max_player_night = max(
        counts[week][seat] for week in future_weeks for seat in range(1, 7)
    )
    four_game_excess = sum(
        max(0, counts[week][seat] - 3)
        for week in future_weeks
        for seat in range(1, 7)
    )
    repeated_opponent_nights = sum(
        max(0, pair_count - 1)
        for week in future_weeks
        for pair_count in pair_counts[week].values()
    )
    extra_rows = sum(
        max(0, additions[week] - vacancies[week]) for week in future_weeks
    )
    max_week_games = max(game_counts.values())
    player_balance = sum(
        counts[week][seat] ** 2
        for week in future_weeks
        for seat in range(1, 7)
    )
    week_balance = sum(game_counts[week] ** 2 for week in future_weeks)
    make_up_delay = sum(
        week - future_weeks[0] for week in assignment
    )
    return (
        four_game_excess,
        repeated_opponent_nights,
        max_player_night,
        extra_rows,
        max_week_games,
        player_balance,
        week_balance,
        make_up_delay,
        assignment,
    )


def _choose_added_positions(
    week: int,
    original_rows: list[ScheduledGameStatus],
    additions: list[ScheduledGameStatus],
) -> list[AddedGame]:
    active_slots: dict[int, list[float]] = defaultdict(list)
    vacancies = [
        item.game.slot for item in original_rows if item.state != "remaining"
    ]
    for item in original_rows:
        if item.state != "remaining":
            continue
        active_slots[item.game.a].append(float(item.game.slot))
        active_slots[item.game.b].append(float(item.game.slot))

    placements: list[AddedGame] = []
    used_after: Counter = Counter()
    for item in sorted(additions, key=lambda row: (row.game.week, row.game.game_no)):
        if vacancies:
            candidates = vacancies
            is_vacancy = True
        else:
            candidates = list(range(0, 7))
            is_vacancy = False

        def proximity(slot: int) -> tuple:
            distances = []
            for seat in (item.game.a, item.game.b):
                existing = active_slots[seat]
                distances.append(
                    min((abs(slot - other) for other in existing), default=0)
                )
            return (
                sum(distances),
                max(distances),
                slot == 6,
                used_after[slot],
                slot,
            )

        after_slot = min(candidates, key=proximity)
        vacancy_slot = after_slot if is_vacancy else None
        if is_vacancy:
            vacancies.remove(after_slot)
        used_after[after_slot] += 1
        display_position = after_slot + used_after[after_slot] / 10
        active_slots[item.game.a].append(display_position)
        active_slots[item.game.b].append(display_position)
        placements.append(AddedGame(
            item=item,
            planned_week=week,
            after_slot=after_slot,
            vacancy_slot=vacancy_slot,
        ))
    return placements


def build_schedule_plan(status: DivisionScheduleStatus) -> DivisionSchedulePlan:
    """Prioritize recaps, then place every unfinished game in a future week.

    Original future games stay in their canonical week. Games skipped in an
    earlier week, plus incomplete recaps, are distributed across the remaining
    weeks while minimizing player load, favoring open slots created by games
    that were already played early, and keeping league nights to nine games or
    fewer whenever possible.
    """
    actual = [item for item in status.games if item.match is not None]
    latest_actual_week = max((item.actual_week or 0 for item in actual), default=0)
    actual_weeks: dict[int, list[ScheduledGameStatus]] = {}
    for week in range(1, latest_actual_week + 1):
        actual_weeks[week] = sorted(
            (item for item in actual if item.actual_week == week),
            key=lambda item: item.match.sort_key if item.match else ("", 0, ""),
        )

    future_week_numbers = tuple(range(latest_actual_week + 1, 6))
    if not future_week_numbers:
        return DivisionSchedulePlan(
            status=status,
            latest_actual_week=latest_actual_week,
            actual_weeks=actual_weeks,
            future_weeks=[],
            player_limits={seat: 0 for seat in range(1, 7)},
        )

    needs = [item for item in status.games if _needs_future(item)]
    fixed = [
        item
        for item in needs
        if item.state == "remaining" and item.game.week in future_week_numbers
    ]
    backlog = [item for item in needs if item not in fixed]
    remaining_by_player = Counter()
    for item in needs:
        remaining_by_player[item.game.a] += 1
        remaining_by_player[item.game.b] += 1
    limits = {
        seat: max(3, ceil(remaining_by_player[seat] / len(future_week_numbers)))
        for seat in range(1, 7)
    }

    fixed_counts = {week: Counter() for week in future_week_numbers}
    fixed_games = Counter()
    fixed_pairs = {week: Counter() for week in future_week_numbers}
    for item in fixed:
        fixed_counts[item.game.week][item.game.a] += 1
        fixed_counts[item.game.week][item.game.b] += 1
        fixed_games[item.game.week] += 1
        fixed_pairs[item.game.week][frozenset((item.game.a, item.game.b))] += 1
    vacancies = Counter({
        week: sum(
            item.game.week == week and item.state != "remaining"
            for item in status.games
        )
        for week in future_week_numbers
    })

    best_score: tuple | None = None
    best_assignment: tuple[int, ...] | None = None
    for assignment in itertools.product(future_week_numbers, repeat=len(backlog)):
        score = _assignment_score(
            assignment,
            backlog,
            fixed_counts,
            fixed_games,
            fixed_pairs,
            limits,
            vacancies,
            future_week_numbers,
        )
        if score is not None and (best_score is None or score < best_score):
            best_score = score
            best_assignment = assignment
    if best_assignment is None:
        raise ValueError(f"no convenient remaining-game plan found for {status.division}")

    assigned_by_week: dict[int, list[ScheduledGameStatus]] = defaultdict(list)
    for item, week in zip(backlog, best_assignment, strict=True):
        assigned_by_week[week].append(item)

    future_plans: list[FutureWeekPlan] = []
    for week in future_week_numbers:
        originals = sorted(
            (item for item in status.games if item.game.week == week),
            key=lambda item: item.game.slot,
        )
        additions = _choose_added_positions(
            week, originals, assigned_by_week[week]
        )
        counts = Counter()
        for item in originals:
            if item.state == "remaining":
                counts[item.game.a] += 1
                counts[item.game.b] += 1
        for addition in additions:
            counts[addition.item.game.a] += 1
            counts[addition.item.game.b] += 1
        future_plans.append(FutureWeekPlan(
            week=week,
            original_rows=originals,
            additions=additions,
            player_counts={seat: counts[seat] for seat in range(1, 7)},
        ))

    plan = DivisionSchedulePlan(
        status=status,
        latest_actual_week=latest_actual_week,
        actual_weeks=actual_weeks,
        future_weeks=future_plans,
        player_limits=limits,
    )
    issues = season_completion_issues(plan)
    if issues:
        raise AssertionError(
            f"invalid end-of-season plan for {status.division}: " + "; ".join(issues)
        )
    return plan


def season_completion_issues(plan: DivisionSchedulePlan) -> list[str]:
    """Verify that the finished plan contains every canonical game once.

    An incomplete recap is not counted as a finished game; its later ``+``
    completion row represents that same schedule game and counts once.
    """
    completed = {
        item.game.game_no
        for item in plan.status.games
        if item.state not in ("remaining", "incomplete")
    }
    future = set()
    duplicate_future: list[int] = []
    for week in plan.future_weeks:
        for item in week.original_rows:
            if item.state != "remaining":
                continue
            if item.game.game_no in future:
                duplicate_future.append(item.game.game_no)
            future.add(item.game.game_no)
        for addition in week.additions:
            game_no = addition.item.game.game_no
            if game_no in future:
                duplicate_future.append(game_no)
            future.add(game_no)

    issues: list[str] = []
    if duplicate_future:
        issues.append(f"future games duplicated: {sorted(set(duplicate_future))}")
    all_games = completed | future
    expected = set(range(1, 31))
    if all_games != expected:
        missing = sorted(expected - all_games)
        extra = sorted(all_games - expected)
        issues.append(f"game coverage mismatch; missing={missing}, extra={extra}")
    if completed & future:
        issues.append(f"completed games rescheduled: {sorted(completed & future)}")

    pair_counts = Counter()
    for item in plan.status.games:
        if item.game.game_no in all_games:
            pair_counts[frozenset((item.game.a, item.game.b))] += 1
    wrong_pairs = {
        tuple(sorted(pair)): count
        for pair, count in pair_counts.items()
        if count != 2
    }
    if len(pair_counts) != 15 or wrong_pairs:
        issues.append(
            f"pair coverage is not twice each; pairs={len(pair_counts)}, "
            f"wrong={wrong_pairs}"
        )
    return issues


def plan_dict(plan: DivisionSchedulePlan) -> dict:
    """JSON-ready audit record for the as-played and future plan."""
    return {
        "season_completion_check": (
            "passed" if not season_completion_issues(plan) else "failed"
        ),
        "latest_actual_week": plan.latest_actual_week,
        "player_limits": {
            str(seat): limit for seat, limit in sorted(plan.player_limits.items())
        },
        "actual_weeks": {
            str(week): [item.game.game_no for item in rows]
            for week, rows in plan.actual_weeks.items()
        },
        "future_weeks": [
            {
                "week": week.week,
                "player_counts": {
                    str(seat): count
                    for seat, count in sorted(week.player_counts.items())
                },
                "original_rows": [
                    {
                        "game_no": item.game.game_no,
                        "slot": item.game.slot,
                        "state": item.state,
                    }
                    for item in week.original_rows
                ],
                "added_games": [
                    {
                        "game_no": addition.item.game.game_no,
                        "original_week": addition.item.game.week,
                        "after_slot": addition.after_slot,
                        "uses_vacancy": addition.uses_vacancy,
                        "resume_incomplete": addition.item.state == "incomplete",
                    }
                    for addition in week.additions
                ],
            }
            for week in plan.future_weeks
        ],
    }
