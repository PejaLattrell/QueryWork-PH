from datetime import datetime, timedelta, timezone
from typing import Annotated
from urllib.parse import urlencode

from fastapi import APIRouter, Depends, Query, Request
from fastapi.templating import Jinja2Templates

from app.config import BASE_DIR
from app.models.schemas import Filters, JobsQuery, ROLES
from app.services.analytics_service import AnalyticsService, get_analytics
from ingestion.sources import BOARDS

router = APIRouter()
templates = Jinja2Templates(directory=BASE_DIR / 'templates')
PHT = timezone(timedelta(hours=8), 'PHT')


def ago(value):
    if value is None:
        return 'Never'
    seconds = max(0, (datetime.now(timezone.utc) - value).total_seconds())
    if seconds < 60:
        return 'just now'
    if seconds < 3600:
        return f'{int(seconds // 60)}m ago'
    if seconds < 86400:
        return f'{int(seconds // 3600)}h ago'
    return f'{int(seconds // 86400)}d ago'


def page_window(page, pages):
    """Page numbers to offer: first, last and the current page's neighbours; None marks a gap."""
    shown = sorted({1, pages} | {number for number in range(page - 1, page + 2) if 1 <= number <= pages})
    window = []
    for previous, number in zip([0] + shown, shown):
        if number - previous > 1:
            window.append(None)
        window.append(number)
    return window


def source_name(source):
    """'lever-coins' is a board on Lever; seed rows are samples."""
    return 'Sample data' if source == 'seed' else source.split('-')[0].capitalize()


def view_url(filters, days):
    values = filters.model_dump(exclude_none=True, exclude={'page', 'limit'}) | {'days': days}
    return '/?' + urlencode(values)


templates.env.filters['ago'] = ago
templates.env.filters['source_name'] = source_name
templates.env.filters['pht_date'] = lambda value: value.astimezone(PHT).strftime('%b %d, %Y')
templates.env.filters['pht_time'] = lambda value: value.astimezone(PHT).strftime('%b %d, %Y · %H:%M PHT') if value else 'never'
templates.env.filters['money'] = lambda value: f'${value:,.0f}' if value is not None else 'Not disclosed'
templates.env.globals['page_url'] = lambda filters, page: '/partials/jobs?' + urlencode(filters.model_dump(exclude_none=True) | {'page': page})
templates.env.globals.update(page_window=page_window, view_url=view_url, board_count=len(BOARDS))
Service = Annotated[AnalyticsService, Depends(get_analytics)]


@router.get('/')
async def dashboard(request: Request, filters: Annotated[JobsQuery, Query()], service: Service):
    context = await service.dashboard(filters)
    context.update(roles=ROLES, token_required=bool(request.app.state.settings.app_trigger_token),
                   collection=request.app.state.ingestion.status())
    return templates.TemplateResponse(request=request, name='dashboard.html', context=context)


@router.get('/partials/dashboard')
async def dashboard_partial(request: Request, filters: Annotated[JobsQuery, Query()], service: Service):
    return templates.TemplateResponse(request=request, name='partials/dashboard_content.html', context=await service.dashboard(filters) | {'oob': True})


@router.get('/partials/metrics')
async def metrics_partial(request: Request, filters: Annotated[Filters, Query()], service: Service):
    return templates.TemplateResponse(request=request, name='partials/kpi_cards.html', context={'summary': await service.summary(filters)})


@router.get('/partials/charts')
async def charts_partial(request: Request, filters: Annotated[Filters, Query()], service: Service):
    return templates.TemplateResponse(request=request, name='partials/charts_section.html', context={'trends': (await service.trends(filters)).model_dump(mode='json'), 'filters': filters})


@router.get('/partials/jobs')
async def jobs_partial(request: Request, filters: Annotated[JobsQuery, Query()], service: Service):
    return templates.TemplateResponse(request=request, name='partials/jobs_table.html', context={'jobs': await service.jobs(filters), 'filters': filters})
