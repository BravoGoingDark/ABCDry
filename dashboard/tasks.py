import logging

from celery import shared_task
from django.core.management import call_command

logger = logging.getLogger(__name__)


@shared_task
def refresh_materialized_views():
    """Refresh TimescaleDB materialized views (Postgres only)."""
    from django.db import connection

    if connection.vendor != 'postgresql':
        return 'No materialized views to refresh (non-Postgres backend).'

    materialized_views = []
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT matviewname FROM pg_matviews")
            materialized_views = [row[0] for row in cursor.fetchall()]
    except Exception as exc:  # pragma: no cover
        logger.warning('Could not list materialized views: %s', exc)
        return 'Could not list materialized views.'

    refreshed = []
    for view in materialized_views:
        try:
            with connection.cursor() as cursor:
                cursor.execute(f'REFRESH MATERIALIZED VIEW CONCURRENTLY "{view}"')
            refreshed.append(view)
        except Exception as exc:  # pragma: no cover
            logger.warning('Refresh failed for %s: %s', view, exc)
    return f'Refreshed: {refreshed}'


@shared_task
def monthly_spei_forecast():
    """Monthly: refresh the satellite rows, then rebuild, re-verify and publish
    the gridded drought forecast (scenario ensemble + ridge), and pre-warm the
    assistant's answers."""
    from django.core.management import call_command

    call_command('backfill_rs_monthly')
    try:
        call_command('build_drought_grid')
    except Exception:
        logger.warning('Gridded drought forecast build failed', exc_info=True)
    try:
        from dashboard.services.farmer_assistant import prewarm_answers
        n = prewarm_answers()
        logger.info('Assistant pre-warm: %s answers cached', n)
    except Exception:
        logger.warning('Assistant pre-warm failed', exc_info=True)
    return 'Monthly drought grid rebuild complete.'


@shared_task
def refresh_drought_grid():
    """Weekly: bring the 29-cell drought forecast up to the newest data.

    ERA5-Land rain (scaled to CHIRPS) fills the months CHIRPS has not published
    yet, and a later run replaces them with the real CHIRPS rain. Reuses the
    last skill table, so it takes a few minutes; the monthly task re-verifies.
    """
    from django.core.management import call_command

    call_command('build_drought_grid', '--no-verify')
    return 'Gridded drought forecast refreshed.'


@shared_task
def sync_smartfarm_probe():
    """Pull new readings from the SmartFarm soil probe (reports ~once a day)."""
    from dashboard.services import smartfarm

    if not smartfarm.configured():
        return 'SmartFarm not configured.'
    out = smartfarm.sync(days=14)
    return f"SmartFarm: {out['added']} new readings."
