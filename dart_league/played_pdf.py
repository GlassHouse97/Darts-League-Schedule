"""Printable results-only PDFs grouped by the week actually played."""

from __future__ import annotations

from collections import defaultdict
from datetime import date
from html import escape
from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import inch
from reportlab.platypus import (
    KeepTogether,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

from .played_matches import PlayedMatch, PlayedMatchSnapshot

INK = colors.HexColor("#1f2933")
ACCENT = colors.HexColor("#8a1c1c")
ZEBRA = colors.HexColor("#f2f4f6")
GRID = colors.HexColor("#c8ced4")
MUTED = colors.HexColor("#52606d")
WINNER = colors.HexColor("#176b3a")


def _styles() -> dict[str, ParagraphStyle]:
    base = getSampleStyleSheet()
    return {
        "title": ParagraphStyle(
            "played-title", parent=base["Title"], fontSize=20,
            textColor=ACCENT, spaceAfter=2,
        ),
        "subtitle": ParagraphStyle(
            "played-subtitle", parent=base["Normal"], fontSize=10,
            leading=13, textColor=MUTED, spaceAfter=9,
        ),
        "week": ParagraphStyle(
            "played-week", parent=base["Heading2"], fontSize=13,
            textColor=INK, spaceBefore=10, spaceAfter=4,
        ),
        "date": ParagraphStyle(
            "played-date", parent=base["Heading3"], fontSize=10.5,
            textColor=ACCENT, spaceBefore=6, spaceAfter=3,
        ),
        "cell": ParagraphStyle(
            "played-cell", parent=base["Normal"], fontSize=9, leading=11,
        ),
        "winner": ParagraphStyle(
            "played-winner", parent=base["Normal"], fontSize=9, leading=11,
            textColor=WINNER,
        ),
    }


def _player_cells(match: PlayedMatch, styles) -> tuple[Paragraph, Paragraph]:
    left_style = styles["winner"] if match.sets_a > match.sets_b else styles["cell"]
    right_style = styles["winner"] if match.sets_b > match.sets_a else styles["cell"]
    left = escape(match.player_a)
    right = escape(match.player_b)
    if match.sets_a > match.sets_b:
        left = f"<b>{left}</b>"
    elif match.sets_b > match.sets_a:
        right = f"<b>{right}</b>"
    return Paragraph(left, left_style), Paragraph(right, right_style)


def _result_table(matches: list[PlayedMatch], styles) -> Table:
    rows: list[list] = [["Time", "Player", "Legs", "Player"]]
    for match in matches:
        player_a, player_b = _player_cells(match, styles)
        rows.append([match.start_time or "-", player_a, match.score, player_b])
    table = Table(rows, colWidths=[70, 185, 55, 185], repeatRows=1)
    commands = [
        ("BACKGROUND", (0, 0), (-1, 0), INK),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, 0), 9),
        ("FONTNAME", (0, 1), (-1, -1), "Helvetica"),
        ("FONTSIZE", (0, 1), (-1, -1), 9),
        ("ALIGN", (0, 0), (0, -1), "CENTER"),
        ("ALIGN", (2, 0), (2, -1), "CENTER"),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("GRID", (0, 0), (-1, -1), 0.5, GRID),
        ("TOPPADDING", (0, 0), (-1, -1), 4),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
        ("LEFTPADDING", (0, 0), (-1, -1), 6),
        ("RIGHTPADDING", (0, 0), (-1, -1), 6),
    ]
    for row in range(2, len(rows), 2):
        commands.append(("BACKGROUND", (0, row), (-1, row), ZEBRA))
    table.setStyle(TableStyle(commands))
    return table


def _footer(canvas, doc) -> None:
    canvas.saveState()
    canvas.setFont("Helvetica", 7.5)
    canvas.setFillColor(MUTED)
    canvas.drawCentredString(letter[0] / 2, 0.34 * inch, f"Page {doc.page}")
    canvas.restoreState()


def _friendly_date(value: date) -> str:
    return f"{value.strftime('%B')} {value.day}, {value.year}"


def render_played_results_pdf(
    division: str,
    snapshot: PlayedMatchSnapshot,
    out_path: Path,
) -> Path:
    matches = snapshot.for_division(division)
    if not matches:
        raise ValueError(f"no played matches for {division}")
    out_path.parent.mkdir(parents=True, exist_ok=True)
    styles = _styles()
    doc = SimpleDocTemplate(
        str(out_path), pagesize=letter,
        topMargin=0.55 * inch, bottomMargin=0.55 * inch,
        leftMargin=0.8 * inch, rightMargin=0.8 * inch,
        title=f"{division} - Played Results",
    )
    story: list = [
        Paragraph(division, styles["title"]),
        Paragraph(
            f"{snapshot.league} - {snapshot.season}<br/>"
            f"Only completed DartConnect match recaps are shown. "
            f"{len(matches)} matches through "
            f"{_friendly_date(date.fromisoformat(snapshot.fetched))}. "
            f"Scores are recap leg totals; green bold text marks the winner.",
            styles["subtitle"],
        ),
    ]
    by_week: dict[int, list[PlayedMatch]] = defaultdict(list)
    for match in matches:
        by_week[snapshot.week_for(match)].append(match)
    for week in sorted(by_week):
        start, end = snapshot.week_range(week)
        story.append(Paragraph(
            f"Week {week} - {start.strftime('%b %d')} to {end.strftime('%b %d')}",
            styles["week"],
        ))
        by_date: dict[str, list[PlayedMatch]] = defaultdict(list)
        for match in by_week[week]:
            by_date[match.played_on].append(match)
        for played_on in sorted(by_date):
            played_date = date.fromisoformat(played_on)
            date_matches = sorted(by_date[played_on], key=lambda match: match.sort_key)
            story.append(KeepTogether([
                Paragraph(
                    f"{played_date.strftime('%A')}, {_friendly_date(played_date)}",
                    styles["date"],
                ),
                _result_table(date_matches, styles),
                Spacer(1, 3),
            ]))
    doc.build(story, onFirstPage=_footer, onLaterPages=_footer)
    return out_path
