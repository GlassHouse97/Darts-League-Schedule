# Dart League Schedule & Standings

Local Python tool for Long Island Elite PDSL schedules, standings, match
results, and make-up planning. The fixed seat-number grid stays independent
from each division's player names.

## Setup

The existing virtual environment already contains ReportLab. From this folder:

```powershell
.venv\Scripts\python.exe -m unittest discover -v
.venv\Scripts\python.exe -m dart_league.generate --division legion-1
```

Generated PDFs are written to the top-level `Finished Schedules/` folder.
Files use readable names such as `Cue Bar 1 Schedule.pdf`.

## Combined non-Legion schedule status

`dart_league/data/played_matches_snapshot.json` contains the actual published
DartConnect recaps for every division except Legion 1. The combined generator
matches those recaps to the canonical 30-game grid and labels every original
slot as played, played early, completed as a late make-up, incomplete, or still
to play.

Rebuild the output folder:

```powershell
.venv\Scripts\python.exe -m dart_league.generate_status --all --clean
```

Each six-player division gets a blocked results-and-schedule PDF modeled after
the Legion 1 reference sheet. Completed weeks are printed strictly in the
order games were actually played, including early games and late make-ups.
Weeks 3-5 retain the original schedule and add missed games in convenient
positions. Added make-ups use `+` in the game-number column and include notes
showing their original week and whether they fill an open slot.

The planner keeps original future games in their assigned week, prefers open
slots created by games already played early, balances the added games across
Weeks 3-5, and normally limits players to three matches in a night. A player
with more than nine remaining games may require one four-game night. The
planner also avoids having the same two players meet twice in one future
night. A hard end-of-season validation rejects any plan unless all 30 games
are accounted for and each of the 15 player pairings appears exactly twice.
The accompanying `Finished Schedules/Schedule Summary.json` records the
inferred seat mapping, actual-week rows, future placements, and player loads
for auditing or later edits.
Because confirmed league numbers have not been supplied, the working seat
mapping is inferred from recap week and play order. It stays separate from
`SEAT_OVERRIDES`; only confirmed league assignments belong in that dictionary.

`Cork and Bull Premier` has 11 players, so the six-seat grid cannot be applied
to it. The same command keeps its actual-recaps-only PDF in the output folder.

To regenerate the raw recap reports without applying schedule logic:

```powershell
.venv\Scripts\python.exe -m dart_league.generate_played --all --clean
```

Different divisions use different match lengths, so imported recap scores are
never forced into Legion 1's best-of-three format.

## Everyday commands

List divisions and recorded Legion 1 results:

```powershell
.venv\Scripts\python.exe -m dart_league.generate --list
.venv\Scripts\python.exe -m dart_league.results list --division legion-1
```

Record a result by its original schedule game number. The score is always in
the grid's `a-b` order, even if player B won:

```powershell
.venv\Scripts\python.exe -m dart_league.results record `
  --division legion-1 --game 10 --score 2-1 `
  --played-week 3 --played-slot 6 --played-on 2026-07-20
```

Use `--replace` to correct an existing game. Regenerating the PDF fills the
Result column and recalculates standings from the local ledger.

## Make-up suggestions

Game 3 is the original Shari-vs-Chris matchup. This example searches Weeks
3-5, limits Shari (seat 1) to two games, and requires her to finish by slot 5:

```powershell
.venv\Scripts\python.exe -m dart_league.reschedule `
  --division legion-1 --game 3 --weeks 3 4 5 `
  --player-limit 1:2 --latest-slot 1:5
```

The solver prefers open original slots left by games played early. It can also
suggest an inserted extra game unless `--no-extra` is supplied. Constraints
are repeatable and use league seat numbers, not player names.

## DartConnect browser refresh (optional)

The schedule, local results, and PDF generator still only require ReportLab.
Automated refresh uses Playwright because DartConnect is JavaScript-rendered:

```powershell
.venv\Scripts\python.exe -m pip install -r requirements-browser.txt
.venv\Scripts\python.exe -m playwright install chromium
.venv\Scripts\python.exe -m dart_league.refresh --division legion-1
```

Use `--results` or `--standings` to refresh only one data source. Published
match cards are connected to their recap pages so the importer gets the actual
2-0 or 2-1 leg total. Existing manual placement fields and notes are preserved.

If Cloudflare blocks headless mode on a machine, retry with `--headful`.

## Result ledger modes

Each division can have `dart_league/data/results/<division>.json`:

- `full`: the ledger contains every published result so standings are computed
  entirely from it. Legion 1 uses this mode.
- `snapshot_delta`: entries are games played after the saved standings
  snapshot. They are added to that snapshot until the next refresh.

The stable key is `game_no` from the original 30-game schedule. Actual
`played_week` and `played_slot` are separate fields, which preserves make-ups
and early games without changing the canonical pairing grid.
