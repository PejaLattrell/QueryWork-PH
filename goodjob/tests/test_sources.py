import asyncio
import json
from datetime import datetime, timezone
from urllib.parse import urlsplit

import httpx
import pytest

from ingestion.normalize import normalize_job
from ingestion.runner import IngestionRunner
from ingestion.sources import BOARDS, board_source, in_philippines, selected_sources

NOW = datetime(2026, 12, 15, tzinfo=timezone.utc)


def greenhouse_job(job_id, location):
    return dict(id=job_id, title='Senior Python Engineer', company_name='Example PH',
                absolute_url=f'https://job-boards.greenhouse.io/example/jobs/{job_id}',
                first_published='2026-12-01T09:00:00-05:00', updated_at='2026-12-02T09:00:00-05:00',
                location={'name': location}, offices=[],
                content='&lt;p&gt;Build &lt;strong&gt;FastAPI&lt;/strong&gt; services on AWS.&lt;/p&gt;')


def lever_job(job_id, location, country='PH', **extra):
    return dict(id=job_id, text='Data Engineer', hostedUrl=f'https://jobs.lever.co/example/{job_id}',
                createdAt=1_796_000_000_000, workplaceType='hybrid', country=country,
                categories={'location': location, 'allLocations': [location], 'commitment': 'Full-time'},
                description='', lists=[{'text': 'Requirements', 'content': '<li>Airflow and dbt</li>'}],
                additional='', **extra)


def ashby_job(job_id, location, **extra):
    return dict(id=job_id, title='Backend Engineer', jobUrl=f'https://jobs.ashbyhq.com/example/{job_id}',
                publishedAt='2026-12-01T08:53:34.353+00:00', location=location, secondaryLocations=[],
                isRemote=None, workplaceType='OnSite', employmentType='FullTime',
                descriptionPlain='Golang and Kubernetes.', address={}, **extra)


@pytest.mark.parametrize(('locations', 'expected'), [
    (['Manila, Philippines'], True), (['PH - Manila'], True), (['Taguig City'], True),
    (['Singapore'], False), (['Remote - APAC'], False), ([None, 'Phoenix, AZ'], False),
])
def test_philippine_location_matching(locations, expected):
    assert in_philippines(*locations) is expected


def test_greenhouse_keeps_philippine_postings_and_unescapes_content():
    rows, outside = board_source('greenhouse', 'example', 'Fallback').extract(
        {'jobs': [greenhouse_job(1, 'Manila, Philippines'), greenhouse_job(2, 'New York, NY')]})
    assert outside == 1 and len(rows) == 1
    record = normalize_job(rows[0], 'greenhouse-example', now=NOW)
    assert record['company_name'] == 'Example PH' and record['country'] == 'PH'
    assert record['description_snippet'] == 'Build FastAPI services on AWS.'
    assert {'fastapi', 'aws', 'python'} <= set(record['skills'])
    assert record['posted_at'] == '2026-12-01T14:00:00+00:00'


def test_lever_reads_top_level_array_epoch_dates_lists_and_salary():
    salary = {'currency': 'PHP', 'interval': 'per-month-salary', 'min': 80000, 'max': 120000}
    rows, outside = board_source('lever', 'example', 'Example Co').extract(
        [lever_job('a', 'Makati, Philippines', salaryRange=salary), lever_job('b', 'Jakarta', country='ID')])
    assert outside == 1
    record = normalize_job(rows[0], 'lever-example', {'PHP': 0.017}, now=NOW)
    assert record['company_name'] == 'Example Co' and record['work_arrangement'] == 'Hybrid'
    assert record['posted_at'] == '2026-11-30T00:53:20+00:00'
    assert {'airflow', 'dbt'} <= set(record['skills'])
    assert (record['salary_min'], record['salary_max'], record['salary_currency']) == (80000, 120000, 'PHP')
    assert record['salary_annual_usd'] == 20400


def test_lever_country_code_counts_even_when_location_text_is_a_city():
    rows, outside = board_source('lever', 'example', 'Example Co').extract([lever_job('a', 'Cabuyao, Laguna')])
    assert len(rows) == 1 and outside == 0


def test_ashby_maps_employment_type_workplace_and_compensation():
    compensation = {'summaryComponents': [{'compensationType': 'Salary', 'interval': '1 YEAR',
                                           'currencyCode': 'USD', 'minValue': 60000, 'maxValue': 80000}]}
    rows, outside = board_source('ashby', 'example', 'Example Co').extract(
        {'jobs': [ashby_job('x', 'PH - Manila', compensation=compensation), ashby_job('y', 'Sydney')]})
    assert outside == 1
    record = normalize_job(rows[0], 'ashby-example', now=NOW)
    assert record['employment_type'] == 'Full-time' and record['work_arrangement'] == 'On-site'
    assert record['salary_annual_usd'] == 70000


@pytest.mark.parametrize('document', [{'jobs': 'nope'}, {'other': []}, [], 'text'])
def test_unexpected_shapes_raise_instead_of_becoming_empty_feeds(document):
    source = board_source('greenhouse', 'example', 'Example Co')
    with pytest.raises(ValueError, match='expected a job list'):
        source.extract(document)


def test_malformed_postings_are_rejected_not_dropped():
    rows, _ = board_source('lever', 'example', 'Example Co').extract(['not-a-posting'])
    assert rows == [{}] and normalize_job(rows[0], 'lever-example', now=NOW) is None


def test_selected_registry_uses_only_the_three_public_ats_hosts_and_safe_names():
    sources = selected_sources()
    assert len(sources) == len(BOARDS)
    hosts = {urlsplit(source.url).hostname for source in sources.values()}
    assert hosts <= {'boards-api.greenhouse.io', 'api.lever.co', 'api.ashbyhq.com'}
    assert all(name.replace('-', '').isalnum() for name in sources)


def test_runner_archives_everything_but_publishes_only_philippine_postings(tmp_path):
    feed = [lever_job('ph', 'Manila, Philippines'), lever_job('sg', 'Singapore', country='SG')]
    original = json.dumps(feed).encode()
    writes = []

    def database(request):
        if request.url.path.endswith('job_postings'):
            writes.extend(json.loads(request.content))
        return httpx.Response(201)

    async def check():
        runner = IngestionRunner('https://database.invalid', 'sb_secret_example', landing_dir=tmp_path,
                                 sources={'lever-example': board_source('lever', 'example', 'Example Co')},
                                 source_transport=httpx.MockTransport(lambda _: httpx.Response(200, content=original)),
                                 database_transport=httpx.MockTransport(database))
        try:
            result = await runner.run()
            assert result.status == 'completed'
            assert (result.jobs_found, result.out_of_scope, result.jobs_upserted) == (1, 1, 1)
            assert [row['external_id'] for row in writes] == ['ph']
            saved = next(tmp_path.glob('*/lever-example-attempt-1.body')).read_bytes()
            assert saved == original
            replayed = await runner.replay(result.batch_dir)
            assert replayed.status == 'completed' and replayed.jobs_upserted == 1
        finally:
            await runner.close()
    asyncio.run(check())


def test_multi_location_posting_shows_the_philippine_location():
    posting = {'id': 'x1', 'text': 'Analyst', 'country': 'CN',
               'categories': {'location': 'Shanghai', 'allLocations': ['Shanghai', 'Taguig City']}}
    rows, outside = board_source('lever', 'demo', 'Demo').extract([posting])
    assert outside == 0
    assert rows[0]['location_raw'] == 'Taguig City'
