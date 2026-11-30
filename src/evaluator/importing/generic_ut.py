"""Conservative fallback for clearly labelled dated CML thickness tables."""
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
import re

from .regions import ExtractionResult, ObservationDraft, SourceLocator

_CML = re.compile(r"^(?:cml|tml|ut point|monitoring point)(?:\s+(?:no|number|id|tag))?$")
_SIDE = re.compile(r"\b(previous|prior|baseline|historical|current|latest)\b")
_THICKNESS = re.compile(r"\b(ut|thickness|reading|wall|min)\b")
_DATE = re.compile(r"(?<!\d)\d{4}-\d{2}(?:-\d{2})?(?!\d)")
_UNIT = re.compile(r"(?<![a-z])mm(?![a-z])")
_LABELS = {"geometry": {"component", "component type", "geometry", "fitting type"},
           "section": {"section", "circuit", "line", "line number", "segment"},
           "position": {"position", "orientation", "clock position"}}


def _text(value):
    return re.sub(r"[^a-z0-9]+", " ", str(value or "").casefold()).strip()


def _date(value):
    if isinstance(value, datetime):
        return value.date().isoformat()
    if isinstance(value, date):
        return value.isoformat()
    dates = _DATE.findall(str(value or ""))
    if len(dates) != 1:
        return None
    value = dates[0]
    try:
        date.fromisoformat(value if len(value) == 10 else value + "-01")
    except ValueError:
        return None
    return value


def _number(cell):
    if cell.data_type == "f" or isinstance(cell.value, bool) or cell.value is None:
        return None
    try:
        value = Decimal(str(cell.value))
        return str(value) if value.is_finite() and value > 0 else None
    except (ValueError, InvalidOperation):
        return None


def extract(ws, digest):
    observations, issues = [], []
    active = None
    # Bound the header search to columns with meaningful table data; the original
    # sheet evidence remains intact, including anything the adapter cannot read.
    for row in ws.iter_rows(max_col=min(ws.max_column, 160)):
        headers = [_text(c.value) for c in row]
        ids = [i for i, value in enumerate(headers) if _CML.fullmatch(value)]
        if ids:
            active = None
            if len(ids) != 1:
                issues.append(f"Row {row[0].row}: multiple CML columns; mapping required.")
                continue
            columns = []
            incomplete = False
            for i, cell in enumerate(row):
                label = headers[i]
                side = _SIDE.search(label)
                if not side or not _THICKNESS.search(label):
                    continue
                original = str(cell.value or "").casefold()
                when = _date(cell.value)
                if not when or not _UNIT.search(original):
                    issues.append(f"{cell.coordinate}: UT header needs an explicit date and mm units.")
                    incomplete = True
                    continue
                columns.append((i, when, side[1] in {"current", "latest"}))
            old = [when for _, when, is_current in columns if not is_current]
            new = [when for _, when, is_current in columns if is_current]
            dates = [when for _, when, _ in columns]
            if (incomplete or not columns or len(new) > 1 or len(set(dates)) != len(dates)
                    or (new and any(value >= new[0] for value in old))):
                issues.append(f"Row {row[0].row}: no unambiguous, dated UT header set.")
                continue
            extras = {key: next((i for i, value in enumerate(headers) if value in labels), None)
                      for key, labels in _LABELS.items()}
            active = (ids[0], columns, extras, f"{ws.title} table at row {row[0].row}")
            continue
        if active is None:
            continue
        idx, columns, extras, table = active
        if not any(cell.value is not None for cell in row):
            active = None
            continue
        point = row[idx].value
        if point in (None, "") or row[idx].data_type == "f" or isinstance(point, bool):
            if any(row[index].value not in (None, "") for index, _, _ in columns):
                issues.append(f"Row {row[0].row}: UT readings have no usable CML ID.")
            continue
        details = {key: str(row[i].value or "").strip() if i is not None else ""
                   for key, i in extras.items()}
        location = (details["section"] or table, str(point).strip(),
                    details["geometry"] or "CML", details["position"])
        for i, when, _ in columns:
            cell = row[i]
            value = _number(cell)
            if value is None:
                if cell.value not in (None, ""):
                    issues.append(f"{cell.coordinate}: not a positive measured thickness; skipped.")
                continue
            observations.append(ObservationDraft(value, "mm",
                SourceLocator(digest, ws.title, cell.coordinate), when, when, (when,), location))
    if not observations and not issues:
        issues.append("No supported dated CML measurement layout recognized; original worksheet preserved.")
    return ExtractionResult(digest, ws.title, tuple(observations), tuple(issues))


def mapped(ws, digest, mapping):
    """Use an explicit, reviewable rectangular mapping without modifying source cells."""
    from openpyxl.utils.cell import column_index_from_string
    if not isinstance(mapping, dict) or mapping.get('confirmed') is not True:
        raise ValueError('Confirm the workbook column mapping first.')
    def column(name, required=True):
        label = str(mapping.get(name, '') or '').strip().upper()
        if not label and not required:
            return None
        if not re.fullmatch(r'[A-Z]{1,3}', label):
            raise ValueError(f'Enter a column letter for {name}.')
        index = column_index_from_string(label)
        if index > ws.max_column:
            raise ValueError(f'{name} falls outside the chosen worksheet.')
        return index
    cml = column('cml_column')
    geometry = column('component_column', False)
    current = column('current_column')
    previous = column('previous_column', False)
    all_columns = [v for v in (cml, geometry, current, previous) if v]
    if len(set(all_columns)) != len(all_columns):
        raise ValueError('Choose distinct columns for identity, component and readings.')
    unit = mapping.get('unit')
    if unit != 'mm':
        raise ValueError('This mapping accepts explicitly confirmed millimetre readings only.')
    scope = str(mapping.get('scope', '')).strip()
    if not scope or len(scope) > 200:
        raise ValueError('Enter the circuit/section ID so location labels cannot match across unrelated groups.')
    start, end = int(mapping.get('first_row') or 0), int(mapping.get('last_row') or 0)
    if not (1 <= start <= end <= ws.max_row) or end - start > 50000:
        raise ValueError('Choose a valid row range of at most 50,001 rows.')
    def chosen_date(key):
        original = str(mapping.get(key, '') or '').strip()
        value = _date(original)
        if value != original:
            raise ValueError(f'Enter a valid ISO inspection date for {key}.')
        return value
    current_date = chosen_date('current_date')
    pairs = [(current, current_date)]
    if previous:
        previous_date = chosen_date('previous_date')
        from evaluator.inspection_time import elapsed_days
        if elapsed_days(previous_date, current_date, '365') <= 0:
            raise ValueError('Previous inspection must be earlier than current inspection.')
        pairs.insert(0, (previous, previous_date))
    observations, issues = [], []
    for row in range(start, end + 1):
        cell = ws.cell(row, cml)
        values = [ws.cell(row, index) for index, _ in pairs]
        point = str(cell.value).strip() if cell.value is not None and cell.data_type != 'f' and not isinstance(cell.value, bool) else ''
        if not point:
            if any(value.value not in (None, '') for value in values):
                issues.append(f'{cell.coordinate}: no usable CML identity; check this row.')
            continue
        component = ws.cell(row, geometry) if geometry else None
        band = str(component.value).strip() if component and component.value is not None and component.data_type != 'f' else 'CML'
        for (_, when), value in zip(pairs, values, strict=True):
            number = _number(value)
            if number is None:
                if value.value not in (None, ''):
                    issues.append(f'{value.coordinate}: not a positive measured thickness; kept as source evidence only.')
                continue
            observations.append(ObservationDraft(number, 'mm', SourceLocator(digest, ws.title, value.coordinate),
                                                  when, when, (when,), (scope, point, band or 'CML', '')))
    if not observations:
        raise ValueError('No positive measured readings were found in the confirmed mapping.')
    return ExtractionResult(digest, ws.title, tuple(observations), tuple(issues))
