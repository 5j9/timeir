__version__ = '0.1.2.dev1'
from datetime import (
    UTC as _UTC,
    datetime as _datetime,
    timedelta as _timedelta,
)
from functools import cache as _cache
from json import JSONDecoder as _JSONDecoder, dumps as _dumps, loads as _loads
from pathlib import Path as _Path
lazy import re as _re
lazy from urllib.parse import urljoin as _urljoin

lazy from httpx import Client as _Client


def _extract_year_data(body: str, sh_year: int) -> dict:
    marker = '{"status_code":'
    pos = body.find(marker)
    if pos == -1:
        raise ValueError('Yearly calendar result not found in Flight response')

    result, _ = _JSONDecoder().raw_decode(body, pos)

    data = result.get('data')
    if (
        result.get('status_code') != 200
        or result.get('object_type') != 'list'
        or result.get('error') is not None
        or not isinstance(data, list)
        or len(data) != 12
        or any(
            not isinstance(month, dict)
            or month.get('year') != sh_year
            or not isinstance(month.get('event_list'), list)
            for month in data
        )
    ):
        raise ValueError('Unexpected yearly calendar response structure')

    return result


def _get_action_id(client: _Client, html: str) -> str:
    """Find the Next.js Server Action ID for the yearly calendar."""
    base_url = 'https://www.time.ir/'
    action_name = 'fetchEventYearlyCalendarAction'

    chunk_pattern = _re.compile(
        r'<script\b[^>]*\bsrc=["\']([^"\']+\.js(?:\?[^"\']*)?)["\']',
        _re.IGNORECASE,
    )

    for chunk_url in dict.fromkeys(chunk_pattern.findall(html)):
        response = client.get(_urljoin(base_url, chunk_url))
        response.raise_for_status()
        js = response.text

        name_pos = js.find(action_name)
        if name_pos == -1:
            continue

        call_pos = js.rfind('createServerReference', 0, name_pos)
        if call_pos == -1:
            continue

        opening_quote = js.find('"', call_pos)
        closing_quote = js.find('"', opening_quote + 1)

        if opening_quote == -1 or closing_quote == -1:
            continue

        action_id = js[opening_quote + 1 : closing_quote]

        return action_id

    raise RuntimeError(
        f'Could not find Server Action {action_name!r} in page chunks'
    )


def get_year_data(sh_year: int, expire_days: int = 30 * 3) -> dict:
    """Get time.ir data for the given solar hijri year.

    The retrieved data will be cached and reused on subsequent calls if it
    is not older than expire_days (defaults to 90 days).
    """

    path = _Path(__file__).parent / f'~{sh_year}.json'

    try:
        j = _loads(path.read_text())
    except FileNotFoundError:
        j = None
    else:
        if (
            _datetime.now(tz=_UTC)
            - _datetime.fromisoformat(j['creation_date'])
        ) < _timedelta(days=expire_days):
            return j

    try:
        page_url = 'https://www.time.ir/event-year'

        with _Client(
            timeout=20,
            follow_redirects=True,
            headers={'User-Agent': 'Mozilla/5.0'},
        ) as client:
            page = client.get(page_url)
            page.raise_for_status()

            action_id = _get_action_id(client, page.text)

            deployment_match = _re.search(
                r'data-dpl-id="([^"]+)"',
                page.text,
            )
            if deployment_match is None:
                raise RuntimeError('Could not find deployment ID in page HTML')

            response = client.post(
                page_url,
                headers={
                    'accept': 'text/x-component',
                    'content-type': 'text/plain;charset=UTF-8',
                    'next-action': action_id,
                    'x-deployment-id': deployment_match.group(1),
                    'origin': 'https://www.time.ir',
                    'referer': page_url,
                },
                content=f'[{sh_year}]',
            )
            response.raise_for_status()

        j = _extract_year_data(response.text, sh_year)

    except Exception as e:
        if j is not None:
            from logging import getLogger

            getLogger(__name__).warning(
                'Returning old cache; could not retrieve time.ir data: %r', e
            )
            return j
        raise

    path.write_text(
        _dumps(
            j,
            ensure_ascii=False,
            check_circular=False,
            indent='\t',
        )
    )
    return j


@_cache
def get_holidays(sh_year: int) -> list[dict[int, str] | None]:
    """Return a list of mappings of day int to holiday title for each month.

    The first element of the list is always None.
    There will be 12 dicts in the list.
    """
    holidays: list[dict | None] = [None]
    append = holidays.append
    j = get_year_data(sh_year)
    for month_data in j['data']:
        month_holidays = {}
        append(month_holidays)
        for event in month_data['event_list']:
            if event['is_holiday'] is not True:
                continue
            month_holidays[event['jalali_day']] = event['title']
    return holidays


def holiday_occasion(sh_year, sh_month, sh_day) -> str | None:
    return get_holidays(sh_year)[sh_month].get(sh_day)
