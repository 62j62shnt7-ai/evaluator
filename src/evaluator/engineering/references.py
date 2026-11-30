"""Traceable dimensions from the supplied API RP 574 Annex B tables."""
import json
import os
import re
from functools import lru_cache
from pathlib import Path

AMBIENT_TEMPERATURE_F = "77"
AMBIENT_TEMPERATURE_BASIS = "Ambient default (25 °C / 77 °F)"


def reference_data_path(name):
    """Prefer authorized local reference data without packaging it."""
    folder = os.environ.get('UT_EVALUATOR_REFERENCE_DATA')
    if folder:
        override = Path(folder).expanduser() / name
        if override.is_file():
            return override
    return Path(__file__).parents[1] / 'data' / name


@lru_cache(maxsize=1)
def dimensions():
    return json.loads(reference_data_path('pipe_dimensions.json').read_text())


def dimension(family, nps, schedule):
    matches=[r for r in dimensions() if (r['family'],r['nps'],r['schedule'])==(family,nps,schedule)]
    if len(matches)!=1:raise ValueError('No unique API 574 size/schedule entry for this selection')
    row=matches[0]
    if row['issues']:raise ValueError('Reference row has a source discrepancy requiring review: '+', '.join(row['issues']))
    return row

# Source-checked rows. Calculations retain the design temperature separately from the stress-table basis.
@lru_cache(maxsize=1)
def material_stresses():
    return json.loads(reference_data_path('material_stresses.json').read_text())


def material_token(material):
    token = re.sub(r'[^A-Z0-9]', '', str(material or '').upper()).removeprefix('ASTM')
    return token.replace('GRADE', '').replace('GR', '')


def material_stress(material, geometry, code, edition, temperature_F, product_form=None, *,
                    material_thickness_mm=None, material_condition_reference=None):
    from decimal import Decimal, InvalidOperation
    token = material_token(material)
    product='pipe' if geometry=='straight_pipe' else 'fitting' if geometry in {'elbow','tee','reducer','branch'} else None
    if code == 'ASME VIII-1':
        product = product_form if geometry in {'shell', 'cylindrical_shell', 'ellipsoidal_head_2to1', 'standard_torispherical_head', 'nozzle'} else None
    if product is None:
        return None
    try:
        temperature = Decimal(str(temperature_F))
    except InvalidOperation:
        return None
    if not temperature.is_finite() or temperature < 0:
        return None
    matches = {}
    for row in material_stresses():
        maximum_temperature = row.get('maximum_design_temperature_F')
        if (row['material_token'], row['product_form'], row['code_family'], row['code_edition']) == (
                token, product, code, str(edition)) and (
                maximum_temperature is None or temperature <= Decimal(maximum_temperature)
                ) and stress_conditions_match(
                row, material_thickness_mm, material_condition_reference):
            matches.setdefault(Decimal(row['temperature_F']), []).append(row)

    points = sorted(matches)
    lower = next((point for point in reversed(points) if point < temperature), None)
    upper = next((point for point in points if point >= temperature), None)
    if upper is None or len(matches[upper]) != 1:
        return None
    row = matches[upper][0]
    if row.get('flags'):
        return None
    if upper == temperature:
        return row
    # The bundled legacy subset does not establish adjacent temperature
    # columns. Do not infer values absent from that public subset.
    if (reference_data_path('material_stresses.json') == Path(__file__).parents[1] / 'data' / 'material_stresses.json'
            and not (code == 'ASME B31.3' and lower is None and upper == 100)):
        return None
    if code == 'ASME VIII-1':
        column = row.get('temperature_C') or str((upper - 32) * Decimal(5) / Decimal(9))
        return {**row, 'reference': f"{row['reference']} · not exceeding {column} °C column ({temperature} °F input)"}
    if code != 'ASME B31.3':
        return None
    if lower is None:
        if upper != 100:
            return None
        return {**row, 'reference': f"{row['reference']} · up to 100 °F column ({temperature} °F input)"}
    column_step = 100 if lower < 600 else 50
    if len(matches[lower]) != 1 or upper - lower > column_step:
        return None
    lower_row = matches[lower][0]
    if (lower_row.get('flags') or lower_row['reference'] != row['reference']
            or lower_row['source_sha256'] != row['source_sha256']):
        return None
    low_stress, high_stress = Decimal(lower_row['S_allow_psi']), Decimal(row['S_allow_psi'])
    stress = low_stress + (high_stress - low_stress) * (temperature - lower) / (upper - lower)
    return {
        **row, 'S_allow_psi': format(stress.normalize(), 'f'),
        'reference': f"{row['reference']} · linear interpolation at {temperature} °F between {lower} and {upper} °F (B31.3 §302.3.1)",
    }


B313_FITTING_SCREEN_E_BASIS = 'Assumed E = 1 for the straight-pipe screen only; not a verified fitting factor or rating. Replace with a documented value if applicable.'


def b313_reference_factors(material, geometry, code, edition, temperature_f, *, draft_quality_default=False):
    """Use only factors supported by the matched library row and component form."""
    if code != 'ASME B31.3' or str(edition) != '2024':
        return {}
    token = material_token(material)
    if token not in {'A106B', 'A53TYPESB', 'A234WPB', 'A234WPC', 'API5LX52PSL1', 'API5LX52PSL2'}:
        return {}
    product = 'pipe' if geometry == 'straight_pipe' else 'fitting' if geometry in {'elbow','tee','reducer','branch'} else None
    if not any(row['material_token'] == token and row['product_form'] == product
               and row['code_family'] == code and row['code_edition'] == str(edition)
               for row in material_stresses()):
        return {}
    from decimal import Decimal, InvalidOperation
    try:
        temperature = Decimal(str(temperature_f))
    except InvalidOperation:
        return {}
    if not temperature.is_finite() or temperature < Decimal(AMBIENT_TEMPERATURE_F):
        return {}
    result = {}
    if temperature <= 800:
        result['W_reduction'] = ('1', 'B31.3-2024 Table 302.3.5-1, carbon steel')
    if temperature <= 900:
        result['Y_coefficient'] = ('0.4', 'B31.3-2024 Table 304.1.1-1, ferritic steel')
    if geometry == 'straight_pipe' and token in {'A106B', 'A53TYPESB'}:
        result['E_quality'] = ('1', 'B31.3-2024 Table A-3, seamless pipe')
    if draft_quality_default and geometry == 'straight_pipe' and 'E_quality' not in result:
        result['E_quality'] = ('1', 'Draft default E = 1. Confirm the pipe manufacturing and weld basis.')
    return result


def stress_conditions_match(row, thickness, condition_reference):
    from decimal import Decimal, InvalidOperation
    if row.get('material_condition_record_required') and not str(condition_reference or '').strip():
        return False
    maximum = row.get('maximum_thickness_mm')
    minimum = row.get('minimum_thickness_exclusive_mm')
    if maximum is None and minimum is None:
        return True
    try:
        measured = Decimal(str(thickness))
        return (measured.is_finite() and measured > 0 and
                (maximum is None or measured <= Decimal(maximum)) and
                (minimum is None or measured > Decimal(minimum)))
    except InvalidOperation:
        return False


def code_pdf_path(filename):
    folder = os.environ.get('UT_EVALUATOR_CODES')
    if folder:
        return Path(folder).expanduser() / filename
    sources = os.environ.get('UT_EVALUATOR_SOURCES')
    if sources:
        return Path(sources).expanduser() / 'codes' / filename
    checkout = Path(__file__).resolve().parents[3] / 'sources' / 'codes' / filename
    return checkout if checkout.is_file() else Path.home() / 'Desktop' / 'Codes' / filename


@lru_cache(maxsize=1)
def supplementary_tables():
    path = reference_data_path('tank_and_structural_references.json')
    payload = json.loads(path.read_text(encoding='utf-8'))
    if payload.get('schema_version') != 1:
        raise ValueError('Unsupported supplementary reference database version.')
    return payload
