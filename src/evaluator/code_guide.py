"""Read-only onboarding for calculation methods and reference coverage."""
from decimal import Decimal

from evaluator.engineering.draft import FORMULAS, INPUT_DETAILS, REFERENCES, REQUIRED, evaluate
from evaluator.engineering.references import b313_reference_factors, dimension, dimensions, material_stresses, supplementary_tables
from evaluator.desk_ui import shell
from evaluator.workflow_ui import E


GUIDES = (
    ('b313', 'ASME B31.3 · 2024', 'Straight process piping', (
        'Select the construction code and confirm the service boundary. The assigned-code calculation uses design pressure, outside diameter, allowable stress S, quality factor E, weld strength reduction factor W and coefficient Y.',
        'Use NPS and schedule to retrieve outside diameter and nominal wall from API RP 574. The limited B31.3 lookup lists supported pipe and fitting grades below. The selected-sheet workspace defaults to 25 °C (77 °F) and allows an override. A fitting stress lookup does not make the straight-pipe equation applicable to a fitting.',
        'The assigned-code result is pressure thickness. A separately supplied structural minimum can govern required thickness. The workspace’s pipe calculation is a separate simplified workflow, with fixed E = 1, W = 1 and Y = 0.4 implicit in its pressure equation. Its forecast uses the selected wall-loss rate and its built-in interval policy.',
    ), ('B31_3_304_1_2',)),
    ('b314', 'ASME B31.4 · 2025', 'Straight liquid pipeline', (
        'Enter design pressure, outside diameter, specified minimum yield strength (SMYS), design factor F and weld factor E. These factors and SMYS must come from reviewed line records or applicable code sources.',
        'The method calculates the pressure wall component. Review required allowances separately. The inverse calculation is a component pressure candidate. System operating limits, transient pressure and corrosion disposition need separate checks.',
    ), ('B31_4_403_2_1',)),
    ('b318', 'ASME B31.8 · 2025', 'Straight gas pipeline', (
        'Enter design pressure, outside diameter and SMYS, together with the applicable class, weld and temperature factors. For B31.8-2025, the app can derive T from the steel-pipe temperature table and retrieve SMYS for selected API 5L grades and manufacturing types. Enter the applicable design and weld factors.',
        'The method calculates a design wall candidate. Qualifying pressure tests, operating history, other components and applicable restrictions are needed to establish system MAOP.',
    ), ('B31_8_841_1_1',)),
    ('vessel', 'ASME VIII-1 / II-D Metric · 2025', 'Vessel shell and heads', (
        'For a cylindrical shell, enter inside diameter, design pressure, allowable stress S and joint efficiency E. The app derives inside radius. It calculates both hoop and longitudinal thickness, and the larger thickness governs. For inverse pressure the lower result governs.',
        'A 2:1 ellipsoidal head uses its inside diameter and its own equation. For a standard torispherical head, enter the inside crown radius from the head drawing. The Inspection grid supports both head paths.',
        'The embedded vessel lookup lists supported grades, forms, and temperature points below. Confirm product form, metal temperature, edition and applicability of the cited notes. Other grades, forms or temperatures need a reviewed stress value.',
    ), ('VIII_UG27_HOOP', 'VIII_UG27_LONG', 'VIII_UG32_ELLIP', 'VIII_UG32_TORI')),
    ('history', 'API 570 / API 510', 'Inspection history and remaining life', (
        'Match the previous and current UT values by physical measurement location. The app keeps the source cells and inspection dates. Observed corrosion rate uses the thickness change divided by elapsed time. If wall loss is zero or readings increase, review the cause and rate basis before forecasting.',
        'Remaining life uses current thickness, the governing required thickness and an adopted positive rate. Pressure thickness and structural thickness serve different purposes. The component review and inspection policy determine which inputs can be used.',
    ), ('CR_ST', 'REMAINING_LIFE', 'API570_T_REQUIRED')),
    ('api650', 'API 650 · 14th edition, 2025', 'Tank shell design', (
        'Open Tank assessments. The SI one-foot method uses tank diameter, product and hydrotest heights above the course bottom, specific gravity, separate product and hydrotest stresses, and corrosion allowance. The method is limited to diameters up to 61 m.',
        'The app compares the product and hydrotest thicknesses with the reviewed nominal plate minimum. The app looks up the SI minimum by diameter and course position. Enter any higher project minimum and both stresses from applicable records. Other design loads require their own checks.',
    ), ('API650_ONE_FOOT_PRODUCT', 'API650_ONE_FOOT_HYDRO')),
    ('api653', 'API 653 · 5th edition through July 2025', 'In-service tanks', (
        'Map literal workbook cells to a course minimum, the reviewed local profile, or bottom-side and product-side minima. The saved assessment retains the worksheet, cells, inspection date and workbook hash. Manual entry is also available.',
        'Shell §4.3.3.1 uses diameter, liquid height, gravity, plate strengths and joint efficiency. The app takes the lower allowable stress limit from yield and tensile strength and applies the course-specific factors. Whole-course and local methods use different height datums. The liquid height candidate is capped at the original design height.',
        'For a local area (§4.3.2.1), compare the reviewed profile average with the shell minimum and the least thickness excluding pits with 60% of that minimum, accounting for future corrosion. The scattered-pit screen (§4.3.2.2) checks remaining wall under each pit and accumulated pit extent in sliding 200 mm windows.',
        'Bottom §4.4.5.1 projects the lesser side thickness forward using both corrosion rates. Critical-zone and nonseismic annular checks also show the outside weld toe thickness and projection margins. The annular path requires a reviewed API 653 Table 4.5a or API 650 Table 5.1a value, selected by product gravity.',
    ), ()),
)

RULE_LABELS = {
    'VIII_UG27_HOOP': 'Cylindrical shell, hoop stress',
    'VIII_UG27_LONG': 'Cylindrical shell, longitudinal stress',
    'VIII_UG32_ELLIP': '2:1 ellipsoidal head',
    'VIII_UG32_TORI': 'Standard torispherical head',
    'CR_ST': 'Observed short-term corrosion rate',
    'REMAINING_LIFE': 'Remaining life with an adopted rate',
    'API570_T_REQUIRED': 'Compare supplied pressure and structural minima',
    'API650_ONE_FOOT_PRODUCT': 'Product design thickness',
    'API650_ONE_FOOT_HYDRO': 'Hydrotest thickness',
}


def _number(value):
    return format(Decimal(str(value)), '.2f')


def _filterable_table(table_id, columns, rows, filters):
    controls = ''.join(f'<label>{E(label)}<select name="{E(key)}"><option value="">All</option></select></label>'
                       for key, label in filters)
    body = []
    for facets, values in rows:
        attributes = ''.join(f' data-{key}="{E(value)}"' for key, value in facets.items())
        cells = ''.join(f'<td>{E(value)}</td>' for value in values)
        body.append(f'<tr{attributes}>{cells}</tr>')
    headers = ''.join(f'<th scope="col">{E(label)}</th>' for label in columns)
    return (f'<div class="reference-filters" data-table="{E(table_id)}" hidden>'
            '<label>Search entries<input type="search"></label>' + controls + '<p role="status"></p></div>'
            f'<div class="scroll dimension-scroll"><table id="{E(table_id)}"><thead><tr>{headers}</tr></thead>'
            '<tbody>' + ''.join(body) + '</tbody></table></div>')


def _lookup_table():
    rows = []
    for row in sorted(material_stresses(), key=lambda r: (r['code_family'], r['material'], Decimal(r['temperature_F']))):
        edition = f"{row['code_family']} {row['code_edition']}"
        value = _number(row['S_allow_psi']) + ' psi'
        if row.get('S_allow_MPa'):
            value += ' / ' + row['S_allow_MPa'] + ' MPa'
        temperature = row['temperature_F'].removesuffix('.0') + ' °F'
        if row.get('temperature_C'):
            temperature += ' / ' + row['temperature_C'] + ' °C'
        notes = list(row.get('notes', []))
        if row.get('minimum_thickness_exclusive_mm') is not None:
            notes.append(f"Section thickness > {row['minimum_thickness_exclusive_mm']} mm")
        if row.get('maximum_thickness_mm') is not None:
            notes.append(f"Section thickness ≤ {row['maximum_thickness_mm']} mm")
        if row.get('material_condition_record_required'):
            notes.append('Material condition record required')
        rows.append((dict(code=edition, material=row['material'], product=row['product_form'], temperature=temperature),
                     (edition, row['material'], row['product_form'], temperature, value,
                      ' · '.join(notes), row['reference'])))
    return _filterable_table(
        'materials-reference-table',
        ('Code edition', 'Material', 'Product form', 'Table temperature', 'Allowable stress S', 'Applicability and notes', 'Source'),
        rows, (('code', 'Code edition'), ('material', 'Material'), ('product', 'Product form'), ('temperature', 'Table temperature')),
    )


def _related_reference_database():
    from evaluator.code_sample_ui import GAS_TEST_FACTORS
    from evaluator.engineering import reference_rules as rules
    from evaluator.engineering.structural_reference import structural_tables

    rows = []

    def add(code, category, entry, value, reference):
        rows.append((dict(code=code, category=category), (code, category, entry, value, reference)))

    gas = 'ASME B31.8-2025'
    for grade, strength in rules.GAS_5L_SMYS_PSI.items():
        forms = ', '.join(rules.GAS_5L_GRADE_FORMS[grade])
        add(gas, 'SMYS', f'API 5L {grade} · {forms}', f'{strength:,} psi', rules.GAS_SMYS_REFERENCE['reference'])
    for location, factor in rules.GAS_BASIC_CLASS_F.items():
        add(gas, 'Basic design factor F', f'Class {location}', factor, rules.GAS_CLASS_REFERENCE['reference'])
    for point in (250, 300, 350, 400, 450):
        temperature = f'≤ {point} °F' if point == 250 else f'{point} °F'
        add(gas, 'Temperature factor T', temperature, rules.gas_temperature_factor(point), rules.GAS_TEMPERATURE_REFERENCE['reference'])

    for basis, factor in GAS_TEST_FACTORS.items():
        test = {'furnace': 'Mill test · furnace butt-welded', 'mill': 'Mill test · other pipe',
                'retest': 'Eligible retest · other pipe'}[basis]
        add(gas, 'Test pressure multiplier', test, factor, 'ASME B31.8-2025 §841.1.3')

    liquid = 'ASME B31.4-2025'
    for grade, (strength, line) in rules.LIQUID_PIPE_SMYS.items():
        add(liquid, 'SMYS', grade, f'{int(strength):,} psi', f'{rules.LIQUID_PIPE_SMYS_REFERENCE}, line {line}')
    for entry, factor in rules.LIQUID_WELD_FACTORS.items():
        add(liquid, 'Weld factor E', entry, factor, rules.LIQUID_WELD_REFERENCE['reference'])

    process = 'ASME B31.3-2024'
    labels = {'E_quality': 'Quality factor E', 'W_reduction': 'Weld reduction factor W', 'Y_coefficient': 'Coefficient Y'}
    materials = {(row['material'], row['product_form']) for row in material_stresses() if row['code_family'] == 'ASME B31.3'}
    for material, product in sorted(materials):
        geometry = 'straight_pipe' if product == 'pipe' else 'elbow'
        for key, (value, reference) in b313_reference_factors(material, geometry, 'ASME B31.3', '2024', '77').items():
            add(process, labels[key], f'{material} · {product} · ambient', value, reference)

    for cls, cap in rules.API570_UT_CAP_YEARS.items():
        add('API 570 5th edition', 'Routine UT interval cap', f'Class {cls}', f'{cap} years', rules.API570_UT_POLICY_REFERENCE)
    for table in structural_tables():
        for size, cells in table['cells'].items():
            for cls, wall in cells.items():
                if wall is not None:
                    add('API RP 574 5th edition', 'Structural wall example',
                        f"{table['material']} · {table['temperature']} °F · NPS {size} · Class {cls}",
                        f'{wall} mm', table['reference'])
    for condition, thickness in rules.BOTTOM_DESIGN_MIN_MM.items():
        add('API 653 5th edition', 'Bottom wall minimum', condition.replace('_', ' ').capitalize(),
            f'{thickness} mm', rules.BOTTOM_DESIGN_REFERENCE)
    for dense, table in supplementary_tables()['annular'].items():
        code = 'API 650 14th edition' if dense == '1' else 'API 653 5th edition'
        source = f"{table['name']} · PDF p. {table['page']}"
        for bound, cells in zip(table['rows'], table['cells'], strict=True):
            for stress, wall in zip(table['columns'], cells, strict=True):
                shell_band = f'≤ {bound} mm' if bound is not None else 'Highest shell thickness band'
                stress_band = f'{"≤" if dense == "1" else "<"} {stress} MPa'
                add(code, 'Annular wall minimum', f'Shell table bound {shell_band} · stress table bound {stress_band}',
                    f'{wall} mm', source)
    for condition, wall in rules.tank_nominal_bands():
        add('API 650 14th edition', 'Nominal shell minimum', condition, f'{wall} mm',
            rules.TANK_NOMINAL_REFERENCE['reference'])

    for item in rules.reviewed_catalog():
        add(*item)

    return ('<section id="reference-values"><h2>Code reference database</h2>'
            '<p>Browse the packaged strengths, factors, interval limits and thickness tables used by the app. '
            'Conflicting values are flagged. Confirm the cited table notes, scope and equipment inputs before adopting a value.</p>'
            + _filterable_table('related-reference-table', ('Code', 'Property', 'Applies to', 'Value', 'Source'),
                                rows, (('code', 'Code'), ('category', 'Property'))) + '</section>')


def _dimension_library():
    body = []
    for row in dimensions():
        family = 'Ferritic' if row['family'] == 'ferritic' else 'Stainless'
        issue = '; '.join(row['issues'])
        cells = [family, row['nps'], row['dn'], row['schedule'], row['od_in'], row['od_mm'],
                 'Withheld' if issue else row['nominal_mm'],
                 f"{row['reference']}, PDF p. {row['pdf_page']}" + (f" · {issue}" if issue else '')]
        body.append(f'<tr data-family="{E(row["family"])}" data-nps="{E(row["nps"])}" '
                    f'data-schedule="{E(row["schedule"])}">'
                    + ''.join(f'<td>{E(cell)}</td>' for cell in cells) + '</tr>')
    return (
        '<section id="pipe-dimensions"><h2>Pipe dimensions library</h2>'
        '<p>Browse the API RP 574 dimensions used by the calculator. Entries flagged for source discrepancies are withheld from its dropdowns.</p>'
        '<div class="dimension-filters" hidden>'
        '<label>Pipe family<select id="library-family"><option value="">All families</option>'
        '<option value="ferritic">Ferritic</option><option value="stainless">Stainless</option></select></label>'
        '<label>Nominal pipe size<select id="library-nps"></select></label>'
        '<label>Schedule<select id="library-schedule"></select></label>'
        '<p id="dimension-count" role="status"></p></div>'
        '<div class="scroll dimension-scroll"><table><thead><tr><th>Family</th><th>NPS</th><th>DN</th>'
        '<th>Schedule</th><th>OD (in)</th><th>OD (mm)</th><th>Nominal wall (mm)</th>'
        '<th>Source and notes</th></tr></thead><tbody>' + ''.join(body) + '</tbody></table></div></section>'
    )


def _pipeline_corrosion_form(submitted):
    from evaluator.engineering.pipeline_corrosion import modified_level_one

    fields = {
        'outside_diameter_in': 'Outside diameter (in)',
        'nominal_wall_mm': 'Nominal wall (mm)',
        'depth_mm': 'Effective defect depth (mm)',
        'length_mm': 'Axial defect length (mm)',
        'flow_stress_psi': 'Reviewed flow stress (psi)',
        'safety_factor': 'Reviewed safety factor',
        'applicability_reference': 'Defect applicability and interaction evidence',
    }
    values = {key: (submitted or {}).get(key, '') for key in fields}
    output = ''
    if submitted and submitted.get('sample') == 'B31G_MODIFIED':
        try:
            result = modified_level_one(**values)
            failure = float(result['estimated_failure_pressure_psi'])
            screening = float(result['defect_screening_pressure_psi'])
            output = (f'<p role="status">Draft estimated failure pressure {failure:,.2f} psi. '
                      f'Defect screening pressure {screening:,.2f} psi.</p>')
        except ValueError as exc:
            output = f'<p role="alert">{E(exc)}</p>'
    controls = ''.join(f'<label>{E(label)}<input name="{key}" value="{E(values[key])}" required></label>'
                       for key, label in fields.items())
    return ('<section id="pipeline-corrosion"><h2>Modified B31G Level 1</h2>'
            '<p>ASME B31G-2023 §2.2(b). Enter a reviewed metal-loss case with effective depth and axial extent.</p>'
            '<form method="post" action="/codes#pipeline-corrosion">'
            '<input type="hidden" name="sample" value="B31G_MODIFIED">' +
            controls + '<button>Calculate screening pressure</button></form>' + output + '</section>')


def page(sample='', submitted=None):
    from evaluator.code_sample_ui import panel
    nav = ' '.join(f'<a class="pill" href="#{key}">{E(title)}</a>' for key, title, *_ in GUIDES)
    parts = [
        '<h1>Codes &amp; Calculations</h1><p>Learn which method applies, where each input comes from, and how to read the result.</p>',
        '<nav class="pills" aria-label="Code library sections">'
        '<a class="pill" href="#sample-calculator">Calculator</a>'
        '<a class="pill" href="#lookups">Materials library</a>'
        '<a class="pill" href="/codes/source-tables">ASME source tables</a>'
        '<a class="pill" href="#pipe-dimensions">Pipe dimensions library</a>'
        '<a class="pill" href="#reference-values">Code reference database</a>'
        '<a class="pill" href="/tanks">API 653 tank calculators</a></nav>',
        panel() if sample == 'B31G_MODIFIED' else panel(sample, submitted),
        '<section><h2>Start with your report</h2><ol>'
        '<li>Import Excel and check the matched previous and current thicknesses, dates and locations.</li>'
        '<li>Assign the governing code, edition, component geometry and source evidence.</li>'
        '<li>Enter missing equipment facts from drawings, material certificates and design records. Apply shared inputs to compatible locations.</li>'
        '<li>Review the values the app retrieved, confirm the inputs, and calculate by assigned code. For tank zones use Tank assessments.</li>'
        '<li>Review the governing check and any withheld outputs before using an assessment.</li></ol>'
        '<p><strong>Workbook</strong> supplies UT readings and dates. <strong>Equipment records</strong> supply facts such as geometry, service, material and pressure. '
        '<strong>Code references</strong> supply verified lookup values. <strong>The app</strong> calculates thickness, rate, life and method-specific candidates.</p>'
        '<p><strong>DRAFT / NOT VALIDATED</strong> applies to calculated results. Each method has its own applicability and input review.</p></section>',
        '<nav class="pills" aria-label="Jump to code">' + nav + '</nav>',
    ]
    for key, title, subtitle, steps, rules in GUIDES:
        parts.append(f'<section id="{key}"><h2>{E(title)}</h2><h3>{E(subtitle)}</h3>')
        parts.extend(f'<p>{E(step)}</p>' for step in steps)
        if key == 'api653':
            parts.append('<h3>Calculation paths</h3><ul>'
                         '<li>Whole shell course: tmin = max(2.5 mm, 4.9 × D × (H − 0.3) × G ÷ (S × E)). '
                         'The local equation uses H without the 0.3 m offset.</li>'
                         '<li>Bottom: projected thickness = min(bottom-side wall, product-side wall) − years × sum of both corrosion rates.</li>'
                         '<li>Critical zone: compare projected thickness with max(2.5 mm, min(3 mm, half the lower shell minimum)).</li>'
                         '<li>Scattered shell pits: at least half the shell minimum under each pit and at most 50 mm of pit extent in each 200 mm window.</li></ul>')
        if rules:
            parts.append('<h3>Equations used</h3><dl>')
            for rule in rules:
                parts.append(f'<dt><strong>{E(RULE_LABELS.get(rule, "Pressure thickness"))}</strong></dt>'
                             f'<dd><code>{E(FORMULAS[rule])}</code><br><small>{E(REFERENCES[rule])}</small><ul>')
                for key in REQUIRED[rule]:
                    symbol, meaning, unit, source = INPUT_DETAILS[key]
                    parts.append(f'<li><strong>{E(symbol)}</strong> · {E(meaning)} ({E(unit)}) · {E(source)}</li>')
                parts.append('</ul></dd>')
            parts.append('</dl>')
        parts.append('</section>')

    size = dimension('ferritic', '8', '80')
    hoop = evaluate('VIII_UG27_HOOP', dict(P_MPa=1, R_inside_mm=600, S_allow_MPa=138, E_joint='.85'))
    longitudinal = evaluate('VIII_UG27_LONG', dict(P_MPa=1, R_inside_mm=600, S_allow_MPa=138, E_joint='.85'))
    parts.extend([
        '<section><h2>Worked examples with assumed equipment data</h2>'
        f'<p><strong>Pipe dimensions.</strong> NPS 8 Schedule 80 ferritic pipe gives {E(size["od_in"])} in outside diameter '
        f'and {E(size["nominal_mm"])} mm nominal wall. <small>{E(size["reference"])} · PDF page {size["pdf_page"]}</small></p>'
        '<p><strong>Observed wall loss.</strong> 11.8 mm to 11.2 mm over two years gives (11.8 − 11.2) ÷ 2 = 0.30 mm/year. '
        'If the reviewed required thickness is 5.0 mm and 0.30 mm/year is adopted, remaining life is (11.2 − 5.0) ÷ 0.30 = 20.67 years.</p>'
        '<p><strong>Vessel shell.</strong> Assume P = 1 MPa, inside diameter = 1,200 mm, E = 0.85 and SA-516 Grade 70 plate at 150 °C, '
        'giving S = 138 MPa from II-D Table 1A. The app derives R = 600 mm.</p>'
        '<ul><li>Hoop: 1 × 600 ÷ (138 × 0.85 − 0.6 × 1) = ' + _number(hoop['value']) + ' mm.</li>'
        '<li>Longitudinal: 1 × 600 ÷ (2 × 138 × 0.85 + 0.4 × 1) = ' + _number(longitudinal['value']) + ' mm.</li></ul>'
        '<p>The hoop result governs pressure thickness in this example. A higher structural minimum would govern required thickness.</p></section>',
        '<section><h2>Symbols and units</h2><p>In the pipe and vessel formulas, P and S are in MPa, '
        'D and R are diameter and radius in mm, L is inside crown radius in mm, and the calculated thickness is in mm. '
        'The screen also accepts values in the displayed imperial units and converts them for the assigned-code calculation. '
        'In the tank equations, D and H are in metres, G is specific gravity, and CA is corrosion allowance in mm. '
        'E, W, Y, F and T are the method-specific factors described in each code section.</p></section>',
        '<section id="lookups"><h2>Materials library</h2>'
        '<p>Allowable stress S uses the applicable code edition, material and product form. B31.3 uses its up-to-100 °F column for ambient service and allows interpolation between tabulated points. II-D uses the applicable not-exceeding temperature column. '
        'Confirm table notes and the actual equipment inputs before use. Pipeline SMYS is a different property.</p>'
        '<p><a href="/codes/source-tables">Browse ASME Appendix A and BPVC II-D source tables</a> for additional materials, temperatures and notes.</p>'
        + _lookup_table() + '</section>',
        _dimension_library(),
        _related_reference_database(),
        '<section><h2>Coverage boundaries</h2><p>System MAOP/MOP and whole-tank approval are outside the current calculation paths. A production flowline needs its construction code assigned from records.</p></section>',
    ])
    parts.append(_pipeline_corrosion_form(submitted))
    return shell('Code reference library', ''.join(parts), active='/codes')
