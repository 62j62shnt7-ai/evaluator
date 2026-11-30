"""Physical history confirmation and lossless source-reading coverage."""
from decimal import Decimal, InvalidOperation
import re

from evaluator.inspection_time import elapsed_days

SOURCE_ROW_BASIS = 'Previous and current UT are in distinct cells on the same source workbook row.'


def source_row_pair(comparison, pair):
    """Source evidence, not a claim that a reviewer signed off on the pair."""
    if (not comparison.get('selected_ut_only') or comparison.get('stale')
            or comparison.get('cross_sheet') or comparison['baseline'][:2] != comparison['current_selection'][:2]
            or pair.get('kind') not in {'matched', 'lifecycle_mismatch'}):
        return False
    previous, current = pair.get('previous'), pair.get('current')
    if not previous or not current:
        return False
    source = tuple(comparison['current_selection'][:2])
    rows = []
    for reading in (previous, current):
        if (tuple(reading.get(k) for k in ('source_id', 'sheet_name')) != source
                or reading.get('raw_unit') != 'mm' or reading.get('review_status') == 'excluded'):
            return False
        cell = re.fullmatch(r'[A-Z]+([1-9]\d*)', reading.get('cell') or '')
        if cell is None:
            return False
        rows.append(cell.group(1))
        try:
            wall = Decimal(str(reading.get('effective_value', reading.get('raw_value'))))
            if not wall.is_finite() or wall <= 0:
                return False
        except InvalidOperation:
            return False
    if rows[0] != rows[1] or previous['cell'] == current['cell'] or previous.get('campaign') == current.get('campaign'):
        return False
    try:
        return elapsed_days(previous.get('inspection_date'), current.get('inspection_date'), '365') > 0
    except (ValueError, TypeError):
        return False


def confirmed(pair, comparison=None):
    return (pair.get('kind') == 'matched' and pair.get('accepted') is True
            or comparison is not None and source_row_pair(comparison, pair))


def coverage(comparison):
    readings = {}
    for pair in comparison['rows']:
        source_paired = source_row_pair(comparison, pair)
        for side in ('current', 'previous'):
            records = [*(pair.get(side + '_candidates') or ())]
            if pair.get(side):
                records.append(pair[side])
            for record in records:
                identity = (side, record['observation_id'])
                row = dict(side=side, state='source_row' if source_paired else 'confirmed' if confirmed(pair) else pair['kind'],
                           reason=SOURCE_ROW_BASIS if source_paired else pair.get('basis', ''), source=record['source_id'],
                           sheet=record['sheet_name'], cell=record['cell'],
                           date=record.get('inspection_date'), original=record.get('raw_value'),
                           used=record.get('effective_value', record.get('raw_value')),
                           unit=record.get('raw_unit'), observation_id=record['observation_id'])
                if identity not in readings or row['state'] in {'confirmed', 'source_row'}:
                    readings[identity] = row
    return list(readings.values())
