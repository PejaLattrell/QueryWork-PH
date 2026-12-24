"""Selected public job-board sources and their response adapters.

Each source is one employer's public applicant-tracking-system (ATS) job board:
Greenhouse Job Board API, Lever Postings API, or Ashby Job Posting API. They
are keyless read endpoints that employers publish for their career pages.

Adapters run *after* the original response bytes are archived. They map each
posting into the canonical record accepted by ``ingestion.normalize`` and keep
only postings located in the Philippines for serving. The raw archive still
holds every posting the board returned.

The board list and Philippine counts come from the source evaluation recorded
in ``docs/SOURCE_SELECTION.md``. Add a board only after checking that it lists
Philippine roles; each board costs one request per collection.
"""

import html
import re
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Callable

# Location text that places a posting in the Philippines. Applied to location
# fields only, never to titles or descriptions.
_PHILIPPINES = re.compile(
    r'philippines|manila|makati|cebu|taguig|quezon city|pasig|davao|mandaluyong|ortigas|'
    r'\bbgc\b|\bPH\b', re.I)

_EMPLOYMENT = {'FullTime': 'Full-time', 'PartTime': 'Part-time', 'Intern': 'Internship',
               'Contract': 'Contract', 'Temporary': 'Temporary'}
_LEVER_INTERVALS = {'per-year-salary': 'per year', 'per-month-salary': 'per month',
                    'per-week-salary': 'per week', 'per-day-wage': 'per day',
                    'per-hour-wage': 'per hour'}
_ASHBY_INTERVALS = {'1 YEAR': 'per year', '1 MONTH': 'per month', '1 WEEK': 'per week',
                    '1 DAY': 'per day', '1 HOUR': 'per hour'}


@dataclass(frozen=True)
class Source:
    """A collectable feed: where to fetch it and how to read its saved response."""
    url: str
    extract: Callable[[object], tuple[list[dict], int]]


def in_philippines(*locations) -> bool:
    return any(isinstance(text, str) and _PHILIPPINES.search(text) for text in locations)


def _text(value) -> str:
    return value.strip() if isinstance(value, str) else ''


def _amount(value) -> str:
    number = float(value)
    return str(int(number)) if number.is_integer() else str(number)


def _salary(currency, low, high, period) -> str | None:
    """Render a structured range as text that ``parse_salary`` already understands."""
    try:
        if not currency or low is None or not period:
            return None
        high = low if high is None else high
        return f'{currency} {_amount(low)} - {_amount(high)} {period}'
    except (TypeError, ValueError):
        return None


def _arrangement(value) -> str:
    key = re.sub(r'[^a-z]', '', _text(value).lower())
    return {'remote': 'Remote', 'hybrid': 'Hybrid', 'onsite': 'On-site'}.get(key, 'Unspecified')


def _list_of(document, key: str | None) -> list:
    rows = document if key is None else (document.get(key) if isinstance(document, dict) else None)
    if not isinstance(rows, list):
        raise ValueError('expected a job list')
    return rows


def _greenhouse_job(row: dict, company: str) -> dict:
    location = _text((row.get('location') or {}).get('name'))
    lowered = location.lower()
    arrangement = 'Remote' if 'remote' in lowered else 'Hybrid' if 'hybrid' in lowered else 'Unspecified'
    return dict(
        external_id=row.get('id'), title=row.get('title'),
        company_name=_text(row.get('company_name')) or company,
        job_url=row.get('absolute_url'),
        posted_at=row.get('first_published') or row.get('updated_at'),
        # Greenhouse returns the description HTML entity-escaped.
        description=html.unescape(_text(row.get('content'))),
        location_raw=location, country='PH', work_arrangement=arrangement,
        employment_type='Unspecified')


def _greenhouse_locations(row: dict) -> list:
    offices = row.get('offices') if isinstance(row.get('offices'), list) else []
    return [(row.get('location') or {}).get('name'),
            *[office.get('location') or office.get('name') for office in offices if isinstance(office, dict)]]


def _lever_job(row: dict, company: str) -> dict:
    categories = row.get('categories') if isinstance(row.get('categories'), dict) else {}
    created = row.get('createdAt')
    try:
        posted = datetime.fromtimestamp(created / 1000, tz=timezone.utc).isoformat()
    except (TypeError, ValueError, OverflowError, OSError):
        posted = None
    lists = row.get('lists') if isinstance(row.get('lists'), list) else []
    sections = [' '.join([_text(item.get('text')), _text(item.get('content'))])
                for item in lists if isinstance(item, dict)]
    salary = row.get('salaryRange') if isinstance(row.get('salaryRange'), dict) else {}
    return dict(
        external_id=row.get('id'), title=row.get('text'), company_name=company,
        job_url=row.get('hostedUrl'), posted_at=posted,
        description=' '.join([_text(row.get('description')), *sections, _text(row.get('additional'))]),
        location_raw=_text(categories.get('location')), country='PH',
        work_arrangement=_arrangement(row.get('workplaceType')),
        employment_type=_text(categories.get('commitment')) or 'Unspecified',
        salary=_salary(salary.get('currency'), salary.get('min'), salary.get('max'),
                       _LEVER_INTERVALS.get(salary.get('interval'))))


def _lever_locations(row: dict) -> list:
    categories = row.get('categories') if isinstance(row.get('categories'), dict) else {}
    every = categories.get('allLocations') if isinstance(categories.get('allLocations'), list) else []
    return [categories.get('location'), *every] + (['Philippines'] if row.get('country') == 'PH' else [])


def _ashby_salary(row: dict) -> str | None:
    compensation = row.get('compensation') if isinstance(row.get('compensation'), dict) else {}
    parts = compensation.get('summaryComponents') if isinstance(compensation.get('summaryComponents'), list) else []
    for part in parts:
        if isinstance(part, dict) and part.get('compensationType') == 'Salary':
            return _salary(part.get('currencyCode'), part.get('minValue'), part.get('maxValue'),
                           _ASHBY_INTERVALS.get(part.get('interval')))
    return None


def _ashby_job(row: dict, company: str) -> dict:
    arrangement = 'Remote' if row.get('isRemote') is True else _arrangement(row.get('workplaceType'))
    return dict(
        external_id=row.get('id'), title=row.get('title'), company_name=company,
        job_url=row.get('jobUrl'), posted_at=row.get('publishedAt'),
        description=_text(row.get('descriptionPlain')) or _text(row.get('descriptionHtml')),
        location_raw=_text(row.get('location')), country='PH', work_arrangement=arrangement,
        employment_type=_EMPLOYMENT.get(row.get('employmentType'), 'Unspecified'),
        salary=_ashby_salary(row))


def _ashby_locations(row: dict) -> list:
    secondary = row.get('secondaryLocations') if isinstance(row.get('secondaryLocations'), list) else []
    address = ((row.get('address') or {}).get('postalAddress') or {}) if isinstance(row.get('address'), dict) else {}
    return [row.get('location'), *[item.get('location') for item in secondary if isinstance(item, dict)],
            address.get('addressCountry') if isinstance(address, dict) else None]


_PLATFORMS = {
    'greenhouse': ('https://boards-api.greenhouse.io/v1/boards/{board}/jobs?content=true', 'jobs',
                   _greenhouse_locations, _greenhouse_job),
    'lever': ('https://api.lever.co/v0/postings/{board}?mode=json', None, _lever_locations, _lever_job),
    'ashby': ('https://api.ashbyhq.com/posting-api/job-board/{board}?includeCompensation=true', 'jobs',
              _ashby_locations, _ashby_job),
}


def board_source(platform: str, board: str, company: str) -> Source:
    url, key, locations, adapt = _PLATFORMS[platform]

    def extract(document) -> tuple[list[dict], int]:
        """Return Philippine postings as canonical records, plus the count left out."""
        rows, outside = [], 0
        for row in _list_of(document, key):
            if not isinstance(row, dict):
                rows.append({})  # Counted as rejected by normalization.
            elif in_philippines(*(places := locations(row))):
                job = adapt(row, company)
                if not in_philippines(job['location_raw']):
                    # The primary location is elsewhere; show the one that qualified.
                    job['location_raw'] = next(place for place in places if in_philippines(place))
                rows.append(job)
            else:
                outside += 1
        return rows, outside

    return Source(url=url.format(board=board), extract=extract)


# (platform, board token, employer name). Chosen on 15 December 2026 because
# each board listed Philippine roles; see docs/SOURCE_SELECTION.md.
BOARDS: list[tuple[str, str, str]] = [
    ('lever', 'coins', 'Coins.ph'),
    ('lever', 'ninjavan', 'Ninja Van'),
    ('lever', 'lalamove', 'Lalamove'),
    ('lever', 'tala', 'Tala'),
    ('lever', 'crypto', 'Crypto.com'),
    ('greenhouse', 'coinbase', 'Coinbase'),
    ('greenhouse', 'xendit', 'Xendit'),
    ('greenhouse', 'agoda', 'Agoda'),
    ('greenhouse', 'thunes', 'Thunes'),
    ('ashby', 'airwallex', 'Airwallex'),
]


def selected_sources() -> dict[str, Source]:
    """Source names double as archive filename prefixes, so they stay filesystem-safe."""
    return {f'{platform}-{board}': board_source(platform, board, company)
            for platform, board, company in BOARDS}
