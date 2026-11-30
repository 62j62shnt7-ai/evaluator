"""Read-only browser for indexed ASME source pages and table rows."""
from functools import lru_cache
import gzip
import json
import os
from pathlib import Path
import re
from urllib.parse import urlencode

from evaluator.desk_ui import shell
from evaluator.workflow_ui import E


PAGE_SIZE = 25
ROUTE = '/codes/source-tables'


@lru_cache(maxsize=1)
def source_catalog():
    configured = os.environ.get('UT_EVALUATOR_ASME_CATALOG')
    path = Path(configured) if configured else Path(__file__).parent / 'data' / 'asme_source_catalog.json.gz'
    if not path.is_file():
        return {}
    with gzip.open(path, 'rt', encoding='utf-8') as stream:
        catalog = json.load(stream)
    if catalog.get('schema_version') != 1:
        raise ValueError('Unsupported ASME source catalog version.')
    return catalog['sources']


def _url(**filters):
    values = {key: value for key, value in filters.items() if value not in ('', None)}
    return ROUTE + (('?' + urlencode(values)) if values else '')


def _matches(query, text):
    words = [term for term in re.findall(r'[\w-]+', query.casefold()) if term not in {'grade', 'spec', 'type'}]
    cleaned = re.sub(r'[^a-z0-9]', '', text.casefold())
    return all(re.sub(r'[^a-z0-9]', '', term) in cleaned for term in words)


def _option(value, label, selected, *, edition=None):
    data = '' if edition is None else f' data-edition="{E(edition)}"'
    chosen = ' selected' if value == selected else ''
    return f'<option value="{E(value)}"{data}{chosen}>{E(label)}</option>'


def _notes_links(code, table_id, table):
    related = {'A-1': 'A', 'A-1C': 'A', 'A-4': 'A-bolting', 'A-4C': 'A-bolting'}
    target = related.get(table_id, table_id)
    if target != table_id:
        table = source_catalog()[code]['tables'][target]
    pages = [number for number, item in table['pages'].items() if
             re.search(r'\bNOTES (?:TO TABLE|FOR TABLES)\b', item['text'], flags=re.I)]
    if not pages and target != table_id:
        pages = list(table['pages'])
    if not pages:
        return ''
    links = ' · '.join(
        f'<a href="{E(_url(code=code, table=target, pdfpage=number))}">PDF p. {E(number)}</a>'
        for number in pages
    )
    return f'<p>Table notes · {links}</p>'


def _fragment(code, table_id, fragment):
    number = fragment['page']
    source = f'<a href="{E(_url(code=code, table=table_id, pdfpage=number))}">PDF p. {number}</a>'
    chart = ''
    if 'values' in fragment:
        temperatures = ''.join(f'<th scope="col">{E(value)}</th>' for value in fragment['temperatures'])
        values = ''.join(f'<td>{E(value)}</td>' for value in fragment['values'])
        chart = (f'<div class="scroll"><table aria-label="Temperature and source values from PDF page {number}">'
                 f'<thead><tr><th scope="col">Temperature ({E(fragment["temperature_unit"])})</th>{temperatures}</tr></thead>'
                 f'<tbody><tr><th scope="row">Value ({E(fragment["unit"])})</th>{values}</tr></tbody></table></div>')
    return f'<p>{source}</p>{chart}<pre class="asme-source-text">{E(fragment["text"])}</pre>'


def _row(code, source, table_id, row):
    notes = ''.join(f'<li>{E(flag)}</li>' for flag in dict.fromkeys(row['flags']))
    heading = row.get('material') or 'Source row requiring identification'
    citation = f'{source["edition"]} · {table_id} · line {row["line"]} · PDF p. {row["anchor"]}'
    label = f'{citation} · {heading}'
    if notes:
        label += ' · Review flag'
    fragments = ''.join(_fragment(code, table_id, item) for item in row['fragments'])
    return (f'<details class="asme-catalog-row"><summary>{E(label)}</summary>'
            + (f'<ul class="warn">{notes}</ul>' if notes else '') + fragments + '</details>')


def page(params):
    def value(name):
        return params.get(name, [''])[0]

    sources = source_catalog()
    if not sources:
        return shell('ASME source tables', '<h1>ASME source tables</h1>'
                     '<p>No local source index configured. Use the reviewed calculation values in the '
                     '<a href="/codes#lookups">Code reference library</a>, or configure a licensed index.</p>',
                     active='/codes')
    code, table_id, query, pdfpage = (value(key) for key in ('code', 'table', 'q', 'pdfpage'))
    if code not in sources:
        code = ''
    selected = sources.get(code)
    if not selected or table_id not in selected['tables']:
        table_id = ''
    table = selected['tables'].get(table_id) if table_id else None
    flags_only = value('flagged') == 'yes'
    raw_page = table['pages'].get(pdfpage) if table and pdfpage else None
    heading = ('<p><a href="/codes#lookups">Back to the Materials Library</a></p>'
               '<h1>ASME source tables</h1>'
               '<p>Search B31.3 Appendix A and BPVC II-D Metric. Indexed material rows include their source line, '
               'PDF pages and aligned temperature columns. Use the source-page matches for notes, other tables '
               'and chart references. Calculator autofill uses the checked Materials Library entries.</p>')
    if raw_page is not None:
        back = _url(code=code, table=table_id)
        body = (f'<p><a href="{E(back)}">Back to {E(table_id)} results</a></p>'
                f'<h2>{E(selected["edition"])} · {E(table_id)} · PDF p. {E(pdfpage)}</h2>'
                f'<p>{E(selected["filename"])}</p>'
                f'<pre class="asme-source-text">{E(raw_page["text"])}</pre>')
        return shell('ASME source page', heading + body, active='/codes')

    edition_options = _option('', 'All editions', code) + ''.join(
        _option(key, src['edition'], code) for key, src in sources.items())
    all_tables = ''.join(
        _option(key, f'{key} · {tab["label"]}', table_id if source_key == code else '', edition=source_key)
        for source_key, src in sources.items() for key, tab in src['tables'].items()
    )
    table_options = _option('', 'All tables', table_id)
    if selected:
        table_options += ''.join(_option(key, f'{key} · {tab["label"]}', table_id)
                                 for key, tab in selected['tables'].items())
    filters = (
        f'<form id="asme-source-filters" action="{ROUTE}" method="get" class="reference-filters">'
        f'<label>Code edition<select name="code">{edition_options}</select></label>'
        f'<label>Table<select name="table">{table_options}</select></label>'
        f'<label>Material, specification, or note<input type="search" name="q" value="{E(query)}"></label>'
        f'<label class="check"><input type="checkbox" name="flagged" value="yes"{" checked" if flags_only else ""}> Review flags only</label>'
        '<button class="primary">Search</button></form>'
        f'<template id="asme-table-options">{all_tables}</template>'
        '<script defer src="/assets/code-sample.js"></script>'
    )

    matches = []
    page_matches = []
    for source_key, source in sources.items():
        if code and code != source_key:
            continue
        for key, candidate in source['tables'].items():
            if table_id and table_id != key:
                continue
            for row in candidate['entries']:
                if flags_only and not row['flags']:
                    continue
                text = ' '.join(fragment['text'] for fragment in row['fragments'])
                if not query or _matches(query, text):
                    matches.append((source_key, source, key, row))
            if not flags_only and (query or table):
                for number, item in candidate['pages'].items():
                    if not query or _matches(query, item['text']):
                        page_matches.append((source_key, source, key, number))
    if query:
        matches.sort(key=lambda item: not _matches(query, item[3].get('material', '')))
    requested = value('offset')
    offset = int(requested) if requested.isascii() and requested.isdecimal() and len(requested) < 8 else 0
    max_offset = ((max(0, len(matches) - 1)) // PAGE_SIZE) * PAGE_SIZE
    offset = min(offset, max_offset)
    batch = matches[offset:offset + PAGE_SIZE]
    controls = []
    for caption, target in (('Previous results', offset - PAGE_SIZE), ('Next results', offset + PAGE_SIZE)):
        if 0 <= target <= max_offset:
            href = _url(code=code, table=table_id, q=query, flagged='yes' if flags_only else '', offset=target)
            controls.append(f'<a class="pill" href="{E(href)}">{caption}</a>')
    notes = _notes_links(code, table_id, table) if table else ''
    rows = ''.join(_row(*item) for item in batch)
    pagination = '<nav class="pills" aria-label="Source results pages">' + ''.join(controls) + '</nav>'
    if batch:
        summary = f'Showing {offset + 1}–{offset + len(batch)} of {len(matches):,} indexed rows'
    else:
        summary = 'No indexed rows match the current filters.'
    pages = ''
    if page_matches:
        links = [
            f'<a href="{E(_url(code=source_key, table=key, pdfpage=number))}">'
            f'{E(src["edition"])} · {E(key)} · PDF p. {E(number)}</a>'
            for source_key, src, key, number in page_matches
        ]
        pages = ('<details><summary>Source page matches · ' + str(len(links)) +
                 '</summary><div class="pills">' + ''.join(f'<span class="pill">{link}</span>' for link in links) +
                 '</div></details>')
    return shell('ASME source tables', heading + filters + notes +
                 f'<p role="status">{E(summary)}</p>' + pagination + rows + pagination + pages, active='/codes')
