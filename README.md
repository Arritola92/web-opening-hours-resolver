### TL;DR

- Published opening hours need an explicit time zone, interval policy, and dated-exception rule before a program can answer a time query.
- This resolver evaluates an aware instant against a declared schedule and returns open, closed, or review with source evidence.
- A dated exception replaces the entire local date, including overnight carry from the preceding day.
- Unknown rules and ambiguous or nonexistent interval boundaries remain review cases.
- Nstdata Crawl supplies optional HTML acquisition; schedule interpretation and time evaluation belong to the local Python code.

## Evaluate a declared schedule at an explicit instant

An opening-hours result describes the supplied schedule at a particular instant. A page saying “Thursday 22:00–02:00” needs a date and location time zone before that interval has meaning. A Friday closure can change whether Thursday's overnight interval continues after midnight.

This repository makes those decisions inspectable. The pipeline is accepted HTML, explicit schedule parsing, local-date rule selection, UTC interval comparison, and a saved explanation. It produces no live occupancy reading and does not infer holidays from a calendar service.

The original example is a fictional reading room in `America/New_York`. Its source page includes all seven weekdays, multiple windows on Saturday, an unknown Sunday, and a dated closure. Keeping those cases in one small fixture makes the boundary behavior easier to review.

## Install the pinned runtime and reproduce the queries

The local workflow needs Python 3.12, pinned dependencies, and the included fixtures. No service credential is required for the demonstration. The test suite also binds a loopback HTTP port to exercise the installed SDK against fictional responses.

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m unittest discover -s tests -v
python hours.py demo --out runs/demo
```

Use a fresh output directory. Existing directories are refused so a new evaluation cannot replace earlier evidence. The [committed report](examples/demo/report.md) comes from the original fixture: five queries produce two open results, two closed results, and one review result.

Live collection additionally needs your own valid API key, service access, network connectivity, and permission to retrieve the selected public page. Authenticated service collection was not run for this package. Local HTTP tests verify the SDK boundary and do not represent a cloud account run.

## Require an explicit schedule vocabulary

The parser accepts exactly one `section[data-hours]` with a named zone. Each weekday appears once through `data-weekday`, using Monday zero through Sunday six. Every day explicitly declares `open`, `closed`, or `unknown`.

An open day has one to four `HH:MM-HH:MM` windows. A closing time earlier than its opening time means an overnight window. Equal endpoints are rejected because `09:00-09:00` does not clearly distinguish a closure from 24-hour operation. This example supports neither `24:00` nor free-form phrases such as “until late.”

Dated exceptions use ISO calendar dates and the same daily vocabulary. Duplicate dates, repeated weekdays, invalid clock values, and windows attached to a closed day reject the schedule. An unsupported source should lead to an adapter change with new tests, not a guessed interpretation.

The [source HTML](fixtures/hours.html) is deliberately marked for this parser. It demonstrates a contract between a page layout and an application. The manifest binds that page to its URL and observation state. Only one accepted complete schedule observation can enter a resolution run.

## Separate the query instant from local clock time

The query requires a second-precision timestamp with `Z` or an explicit numeric offset. A naive timestamp is rejected. Python's [aware datetime model](https://docs.python.org/3.12/library/datetime.html) provides the distinction between an instant and a local clock reading.

The resolver converts that instant into the schedule's named zone to choose the local date. It constructs candidate opening intervals and compares their UTC endpoints with the query. Intervals are half-open: the opening instant is included and the closing instant is excluded.

Python's [zoneinfo interface](https://docs.python.org/3.12/library/zoneinfo.html) supports IANA zones and repeated-hour distinctions. This project loads zone files directly from pinned `tzdata==2026.6`, avoiding an implicit choice between an operating-system database and a package database. The [tzdata distribution](https://pypi.org/project/tzdata/) supplies those files; the report records the installed version.

For each wall-clock interval boundary, the code checks both fold interpretations and round-trips them through UTC. No valid interpretation means a nonexistent local time. Two distinct valid instants mean an ambiguous boundary. Either case sends that relevant interval to review. The tool never silently chooses an offset to make a query fit.

## Apply exceptions before overnight carry

A dated exception replaces the complete local date in this project's policy. A closed Friday therefore blocks Thursday's overnight carry into Friday. An explicitly open exception supplies its own windows and replaces incoming carry for that date.

Without an exception for the current date, the resolver considers its weekly rule and the preceding date's rule. Only overnight windows can carry from the preceding date. If that date had an exception, its exception supplies the possible carry instead of its weekly schedule.

A known interval covering the query establishes open under the supplied policy. Otherwise, an unknown relevant rule or uncertain boundary yields review. Closed is produced only after the considered rules contain no matching interval and no remaining uncertainty.

This conservative behavior matters when Sunday is unknown. Monday morning before a known opening may require review because Sunday might have carried into Monday. Once Monday's explicit interval covers the query, that interval provides an opening basis. The report records the windows it considered.

## Inspect results together with source limitations

The resolver writes `schedule.json`, `report.json`, and `report.md`. JSON records the requested instant, normalized UTC instant, local time, selected zone, rule evidence, and result reason. The schedule retains its source URL and HTML digest.

The ordinary command uses the same fixture and intentionally exits with code 2 because one query requires review:

```bash
python hours.py resolve --manifest fixtures/manifest.json --queries fixtures/queries.json --out runs/review
```

Exit 0 means the ordinary evaluation contains no review results; exit 1 indicates invalid input or execution failure. Demo mode exits 0 after reproducing its intentional review scenario. Review is useful evidence about uncertainty and should not be converted to closed merely to satisfy a boolean downstream field.

## Acquire a new page through the same boundary

The optional collector uses the [Nstdata Python SDK](https://docs.nstdata.io/docs/sdks/python/overview?utm_source=github-post&utm_content=web-opening-hours-resolver) to retrieve HTML. It requests full returned HTML, preserves task outcome, and reads referenced content while the client remains open.

The local application reads `NSTDATA_API_KEY` from process environment variables. `.env.example` is a template; creating an `.env` file alone does not load it. A body is accepted only after completion, success, a known successful target HTTP status, and an explicitly false truncation flag agree. Failed and uncertain captures cannot become schedule observations.

**Credential gap:** this command requires your own valid key and was not executed against the live service. Replace the fictional URL with an authorized public page matching the explicit layout, or adapt and test the parser first.

```bash
python hours.py collect --url https://guides.example.test/hours --out captures/hours
```

Keep actual captures and operational query histories private when necessary. Store new observations separately and reevaluate them explicitly. Even a technically valid schedule can be stale, incomplete, or superseded by an unrecorded venue notice. The report should travel with the observation that supported it.

## FAQ

**Q: Does open mean the venue is definitely operating now?**

No. Open means the supplied rules cover the supplied instant. It does not establish current staffing, temporary closures, or source accuracy.

**Q: Can a closure block an earlier day's overnight hours?**

Yes. A dated closure replaces the whole local date under this project's policy, including incoming overnight carry.

**Q: Why must all seven weekdays be present?**

An omitted weekday is ambiguous. The parser requires an explicit closed or unknown state instead of interpreting absence as a closure.

**Q: What happens during daylight-saving transitions?**

The resolver checks interval boundaries through UTC round trips. Ambiguous or nonexistent relevant boundaries stay in review rather than receiving an invented offset.

**Q: Can the workflow run without a service key?**

Yes. The original schedule, query evaluation, reports, and local SDK transport tests need no real credentials. Only optional page acquisition requires a key.
