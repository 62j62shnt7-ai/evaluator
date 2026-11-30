"""Index source PDF tables for browsing. Never write calculator lookup data.

Run from the repository root with the optional PyMuPDF dependency installed.
"""
import argparse
from collections import defaultdict
from decimal import Decimal
import gzip
import hashlib
import json
from pathlib import Path
import re

import pymupdf


SOURCES = (
    ('b313', 'ASME B31.3-2024', 'B31_3_2024.pdf', (
        ('A', 'Appendix A index and notes', 199, 207),
        ('A-1', 'Allowable stress · metallic piping · SI', 208, 317),
        ('A-1C', 'Allowable stress · metallic piping · U.S. customary', 318, 397),
        ('A-2', 'Basic casting quality factors', 398, 399),
        ('A-3', 'Longitudinal weld quality factors', 400, 403),
        ('A-bolting', 'Bolting table notes', 404, 405),
        ('A-4', 'Design stress · bolting · SI', 406, 421),
        ('A-4C', 'Design stress · bolting · U.S. customary', 422, 431),
    )),
    ('iid', 'ASME BPVC II-D Metric 2025', 'ASME_BPVC_II_D_M-2025.pdf', (
        ('front', 'Introduction, material indexes and instructions', 1, 53),
        ('guide', 'Material table guide', 54, 58),
        ('1A', 'Allowable stress · ferrous materials', 59, 226),
        ('1B', 'Allowable stress · nonferrous materials', 227, 358),
        ('2A', 'Stress intensity and allowable stress · ferrous materials', 359, 452),
        ('2B', 'Stress intensity and allowable stress · nonferrous materials', 453, 480),
        ('3', 'Allowable stress · bolting', 481, 510),
        ('4', 'Stress intensity and allowable stress · bolting', 511, 522),
        ('5A', 'VIII-2 Class 2 allowable stress · ferrous materials', 523, 584),
        ('5B', 'VIII-2 Class 2 allowable stress · nonferrous materials', 585, 610),
        ('6A', 'Section IV allowable stress · ferrous materials', 611, 620),
        ('6B', 'Section IV allowable stress · nonferrous materials', 621, 628),
        ('6C', 'Section IV allowable stress · lined water heaters', 629, 634),
        ('6D', 'Section IV allowable stress · unlined water heaters', 635, 642),
        ('U', 'Tensile strength', 643, 868),
        ('Y-1', 'Yield strength', 869, 1205),
        ('physical', 'Subpart 2 · thermal, elastic, density and other properties', 1206, 1246),
        ('external', 'Subpart 3 · external-pressure charts and tables', 1247, 1376),
        ('criteria', 'Mandatory appendices · stress criteria and material requirements', 1377, 1405),
        ('appendices', 'Nonmandatory appendices · material guidance and supplemental tables', 1406, 1538),
    )),
)
NUMBER = re.compile(r'[−-]?\d+(?:,\d{3})*(?:\.\d+)?')
CELL = re.compile(r'(?:[−-]?\d+(?:,\d{3})*(?:\.\d+)?|…|\.\.\.|—|–|NP|SPT|NA)')


def positioned_lines(page):
    lines = defaultdict(list)
    for block in page.get_text('dict')['blocks']:
        for line in block.get('lines', ()):
            if line['dir'] != (1.0, 0.0):
                continue
            for span in line['spans']:
                x, y = span['origin']
                text = span['text'].strip()
                if text:
                    lines[round(y, 1)].append((x, text))
    return [(y, sorted(items)) for y, items in sorted(lines.items())]


def line_text(cells):
    return ' '.join(text for _, text in cells)


def table_header(lines):
    for i, (y, cells) in enumerate(lines[:-1]):
        if y > 260 or not cells or cells[0][1].strip('.') != 'Line':
            continue
        for offset, (below_y, below) in enumerate(lines[i + 1:i + 4], 1):
            if below_y - y <= 26 and below[0][1].strip('.') == 'No' and abs(below[0][0] - cells[0][0]) < 8:
                return i + offset
    return None


def temperature_columns(cells):
    axis = []
    for x, text in reversed(cells[1:]):
        is_first = text.startswith('to ')
        if is_first:
            text = text[3:]
            x += 8
        if not NUMBER.fullmatch(text):
            break
        axis.append((x, text))
        if is_first:
            break
    axis.reverse()
    if axis:
        first_x, first_label = axis[0]
        prefix = [x for x, text in cells if text == 'to' and 0 < first_x - x < 18]
        if prefix:
            axis[0] = ((first_x + prefix[-1]) / 2, first_label)
    numbers = [Decimal(text.replace('−', '-').replace(',', '')) for _, text in axis]
    if len(numbers) >= 2 and all(a < b for a, b in zip(numbers, numbers[1:])):
        return axis
    return []


def page_rows(lines, header):
    y, headings = lines[header]
    start_x = headings[0][0]
    rows = []
    for _, cells in lines[header + 1:]:
        start = next((i for i, (x, text) in enumerate(cells[:-1])
                      if abs(x - start_x) <= 15 and text.isascii() and text.isdecimal()), None)
        if start is not None:
            rows.append((cells[start][1], cells[start:], []))
        elif rows and not any(word in line_text(cells) for word in ('Copyrighted', 'Printed /', 'ASME BPVC', 'ASME B31.3')):
            rows[-1][2].append(line_text(cells))
    return rows


def values_for_columns(cells, axis):
    cells = [cell for cell in cells if cell[0] <= axis[-1][0] + 15]
    values = [value for _, value in cells[-len(axis):]]
    if len(cells) <= len(axis) or not all(CELL.fullmatch(value) for value in values):
        return None
    # Align each token to its column rather than rely on token count when a cell is missing.
    for i, ((x, _), (header_x, _)) in enumerate(zip(cells[-len(axis):], axis, strict=True)):
        start = axis[max(i - 1, 0)][0]
        stop = axis[min(i + 1, len(axis) - 1)][0]
        spacing = min(v for v in (header_x - start, stop - header_x) if v > 0)
        if abs(x - header_x) > max(8, spacing * 0.48):
            return None
    return values


def possible_outliers(axis, values, unit):
    numbers = [Decimal(v.replace('−', '-').replace(',', '')) if NUMBER.fullmatch(v) else None for v in values]
    for i, (before, value, after) in enumerate(zip(numbers, numbers[1:], numbers[2:]), 1):
        if before and after and value and value > 3 * max(before, after):
            yield (f'Check the source value at {axis[i][1]} {unit}. It exceeds three times both '
                   'adjacent values and may be a printed or extraction discrepancy.')


def extract_document(pdf, key, specifications):
    tables = {}
    for table, label, start, end in specifications:
        pages = {}
        entries = []
        active = {}
        for number in range(start, end + 1):
            page = pdf[number - 1]
            lines = positioned_lines(page)
            # Remove the repeated license footer. Retain the source table headers,
            # headings, notes, and cell text even where a row cannot be mapped.
            text = '\n'.join(line_text(cells) for _, cells in lines
                             if not any(marker in line_text(cells) for marker in
                                        ('Copyrighted material', 'No further reproduction', 'Printed / viewed')))
            pages[str(number)] = dict(text=text)
            if key == 'iid' and table in {'front', 'physical', 'external', 'criteria', 'appendices'}:
                continue
            header = table_header(lines)
            if header is None:
                continue
            rows = page_rows(lines, header)
            if not rows:
                continue
            heading = ' '.join(line_text(cells) for _, cells in lines[:header + 1])
            identity = ('Spec.' in heading or 'Specification No.' in heading) and (
                'Grade' in heading or 'Temper' in heading)
            axis = temperature_columns(lines[header][1]) if not identity else []
            pages[str(number)]['kind'] = 'materials' if identity else 'values' if axis else 'conditions'
            if identity:
                active = {}
            seen = set()
            for line, cells, extra in rows:
                entry = active.get(line)
                # A repeated line number only identifies a row within its
                # facing-page block. Never join across blank/notes pages.
                if identity or entry is None or line in seen or number - entry['anchor'] > 4:
                    entry = dict(line=line, anchor=number, fragments=[], flags=[])
                    if not identity:
                        entry['flags'].append('Material identification requires checking the source page.')
                    active[line] = entry
                    entries.append(entry)
                entry = active[line]
                if identity:
                    entry['material'] = line_text(cells[1:])
                fragment = dict(page=number, text='\n'.join([line_text(cells), *extra]))
                if axis:
                    values = values_for_columns(cells, axis)
                    if values is None:
                        entry['flags'].append('Temperature columns could not be aligned automatically. Compare with the PDF.')
                    else:
                        fragment['temperatures'] = [temperature for _, temperature in axis]
                        fragment['values'] = values
                        customary = key == 'b313' and table.endswith('C')
                        fragment['unit'] = 'ksi' if customary else 'MPa'
                        fragment['temperature_unit'] = '°F' if customary else '°C'
                        entry['flags'].extend(possible_outliers(axis, values, fragment['temperature_unit']))
                if key == 'b313' and table == 'A-1C' and number == 323 and line == '46':
                    entry['flags'].append('Printed discrepancy at 300 °F (201 ksi). Check the source before using this cell.')
                entry['fragments'].append(fragment)
                seen.add(line)
        tables[table] = dict(label=label, pages=pages, entries=entries)
    return tables


def build(root):
    catalog = {'schema_version': 1, 'sources': {}}
    for key, edition, filename, tables in SOURCES:
        file = root / filename
        with pymupdf.open(file) as doc:
            catalog['sources'][key] = dict(
                edition=edition, filename=filename, sha256=hashlib.sha256(file.read_bytes()).hexdigest(),
                tables=extract_document(doc, key, tables),
            )
    return catalog


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--sources', type=Path, default=Path('sources/codes'))
    parser.add_argument('--output', type=Path, default=Path('src/evaluator/data/asme_source_catalog.json.gz'))
    args = parser.parse_args()
    catalog = build(args.sources)
    data = json.dumps(catalog, ensure_ascii=False, separators=(',', ':')).encode('utf-8')
    args.output.write_bytes(gzip.compress(data, mtime=0))
    for source in catalog['sources'].values():
        tables = source['tables'].values()
        entries = [row for table in tables for row in table['entries']]
        print(source['edition'], 'pages', sum(len(t['pages']) for t in tables), 'rows', len(entries),
              'temperature blocks', sum('values' in f for r in entries for f in r['fragments']),
              'flagged', sum(bool(r['flags']) for r in entries))


if __name__ == '__main__':
    main()
