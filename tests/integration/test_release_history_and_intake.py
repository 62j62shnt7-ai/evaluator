from io import BytesIO

from openpyxl import Workbook, load_workbook
import pytest

from evaluator.app_services import ProjectService
from evaluator.importing.detect import extract
from evaluator.inspection_time import elapsed_days
from evaluator.result_export import workbook_bytes
from evaluator.workspace import Workspace


def test_generic_same_sheet_and_formula_exclusion(tmp_path):
    book = Workbook()
    sheet = book.active
    sheet.title = 'UT'
    sheet.append(['CML', 'Component', 'Prior UT (2023-01-01) mm', 'Current UT (2026-01-01) mm'])
    sheet.append(['A', 'elbow', 12, 11])
    sheet.append(['B', 'tee', 10, '=10-1'])
    sheet.append(['C', 'pipe', None, 8])
    path = tmp_path / 'generic.xlsx'
    book.save(path)
    result = extract(path, 'UT')
    assert {obs.source.cell for obs in result.observations} == {'C2', 'D2', 'C3', 'D4'}
    assert any('D3' in reason for reason in result.unresolved)


def test_compare_confirm_reconcile_export(tmp_path):
    book = Workbook()
    book.active.title = 'Previous'
    current_sheet = book.create_sheet('Current')
    book.create_sheet('Photos').append(['Not a measurement table'])
    for sheet, prev, current, rows in (
        (book['Previous'], '2021-01-01', '2023-01-01', [('P-01', 14, 12), ('OLD-ONLY', 13, 12)]),
        (current_sheet, '2024-01-01', '2026-01-01', [('P-01', 12, 10), ('NEW-ONLY', None, 9)]),
    ):
        sheet.append(['CML', 'Line', 'Component', f'Prior UT ({prev}) mm', f'Current UT ({current}) mm'])
        for name, a, b in rows:
            sheet.append([name, 'Test circuit', 'Pipe', a, b])
    path = tmp_path / 'multi.xlsx'
    book.save(path)
    service = ProjectService(tmp_path / 'project')
    source = service.add_source(path)
    service.inspect(source.sha256)
    app = Workspace(service)
    rev = service.workflow.revision
    scan = {entry['sheet']: entry for entry in app.scan_workbook(source.sha256)}
    assert set(scan) == {'Previous', 'Current', 'Photos'}
    assert scan['Photos']['readings'] == 0
    cid = app.compare_sheets(source.sha256, rev(), ['Previous', '2023-01-01'],
                             ['Current', '2026-01-01'])['comparison_id']
    w = app.state(cid)['workspace']
    oid = next(r['current_id'] for r in w['rows'] if 'P-01' in r['location'])
    first = next(row for row in w['rows'] if row['current_id'] == oid)
    assert not first['history_confirmed'] and first['apparent_rate_mm_year'] is None
    assert {record['state'] for record in w['coverage']} >= {'previous_only', 'current_only', 'lifecycle_mismatch'}
    with pytest.raises(ValueError, match='document'):
        app.confirm_history(cid, rev(), [oid], '')
    app.confirm_history(cid, rev(), [oid], 'Synthetic inspection map confirms continuous physical point')
    result = app.evaluate(cid, rev())
    changed = next(row for row in result['rows'] if row['current_id'] == oid)
    assert changed['history_confirmed'] and 0.65 < float(changed['apparent_rate_mm_year']) < 0.68
    assert changed['mawp_MPa'] is None and changed['due_date'] is None  # no design approval or policy
    exported = load_workbook(BytesIO(workbook_bytes(result)), read_only=True, data_only=True)
    coverage = list(exported['Reading coverage'].values)
    assert len(coverage) == 5 and any(row[1] == 'previous_only' for row in coverage[1:])
    assert 'Calculation trace' in exported.sheetnames


def test_mixed_precision_does_not_invent_day():
    with pytest.raises(ValueError, match='mixed precision'):
        elapsed_days('2024-04', '2026-04-01', 365)
    assert elapsed_days('2024-04', '2026-04', 365) == 730
    with pytest.raises(ValueError):
        elapsed_days('2024-13', '2026-04', 365)


def test_manual_mapping_keeps_source_and_blocks_replacement(tmp_path):
    from hashlib import sha256
    from evaluator.workspace_api import action
    book = Workbook()
    sheet = book.active
    sheet.title = 'Unsupported'
    sheet.append(['Label', 'Earlier checkpoint', 'Later checkpoint', 'Shape'])
    sheet.append(['F1', 12, 11, 'Elbow'])
    path = tmp_path / 'manual.xlsx'
    book.save(path)
    original = sha256(path.read_bytes()).hexdigest()
    service = ProjectService(tmp_path / 'project')
    source = service.add_source(path)
    service.inspect(source.sha256)
    rev = service.workflow.revision
    inputs = dict(source_id=source.sha256, sheet='Unsupported', revision=rev(), mapping=dict(
        scope='Circuit X', first_row=2, last_row=2, cml_column='A', previous_column='B',
        current_column='C', component_column='D', previous_date='2023-01-01', current_date='2026-01-01',
        unit='mm', confirmed=True))
    assert Workspace(service).scan_workbook(source.sha256)[0]['readings'] == 0
    mapped = action(service, 'map_sheet', inputs)
    cid = mapped['comparison_id']
    w = Workspace(service).state(cid)['workspace']
    assert w['rows'][0]['geometry'] == 'elbow'
    assert w['rows'][0]['source_row_history'] and float(w['rows'][0]['apparent_rate_mm_year']) > 0
    assert sha256(path.read_bytes()).hexdigest() == original
    assert Workspace(service).scan_workbook(source.sha256)[0]['readings'] == 2
    with pytest.raises(ValueError, match='already has measurement records'):
        action(service, 'map_sheet', dict(inputs, revision=rev()))


def test_compare_single_campaign_in_separate_workbooks(tmp_path):
    """Same-named tabs in distinct files are not the same source."""
    from evaluator.workspace_api import action

    service = ProjectService(tmp_path / 'project')
    sources = []
    for index, (day, values) in enumerate((
        ('2023-01-01', [('A', 12), ('OLD', 13)]),
        ('2026-01-01', [('A', 11), ('NEW', 9)]),
    )):
        book = Workbook()
        book.active.title = 'UT'
        book.active.append(['CML', 'Circuit', 'Component', f'Current UT ({day}) mm'])
        for tag, wall in values:
            book.active.append([tag, 'L1', 'Pipe', wall])
        path = tmp_path / f'campaign-{index}.xlsx'
        book.save(path)
        source = service.add_source(path)
        service.inspect(source.sha256)
        sources.append(source.sha256)
    old, new = sources
    app = Workspace(service)
    rev = service.workflow.revision
    assert app.scan_workbook(old)[0]['campaigns'][0]['date'] == '2023-01-01'
    assert app.scan_workbook(new)[0]['campaigns'][0]['date'] == '2026-01-01'
    payload = dict(source_id=new, previous_source_id=old, revision=rev(),
                   previous=['UT', '2023-01-01'], current=['UT', '2026-01-01'])
    with pytest.raises(ValueError, match='selected imported workbook'):
        action(service, 'compare_sheets', dict(payload, previous_source_id='not-a-workbook'))
    with pytest.raises(ValueError, match='earlier'):
        action(service, 'compare_sheets', dict(payload, source_id=old, previous_source_id=new,
              previous=payload['current'], current=payload['previous']))
    assert service.workflow.comparisons() == []
    cid = action(service, 'compare_sheets', payload)['comparison_id']
    initial = app.state(cid)['workspace']
    assert {(r['side'], r['source']) for r in initial['coverage']} == {('previous', old), ('current', new)}
    assert {r['state'] for r in initial['coverage']} == {'lifecycle_mismatch', 'current_only', 'previous_only'}
    row = next(r for r in initial['rows'] if r['previous_id'])
    assert not row['history_confirmed'] and row['apparent_rate_mm_year'] is None
    with pytest.raises(ValueError, match='document'):
        app.rematch(cid, rev(), row['current_id'], previous_id=row['previous_id'])
    app.campaign_dates(cid, rev(), {'2023-01-01': '2023-01-02'})
    assert {r['date'] for r in app.state(cid)['workspace']['coverage'] if r['side']=='previous'} == {'2023-01-02'}
    app.confirm_history(cid, rev(), [row['current_id']], 'Synthetic continuity register A')
    result = app.evaluate(cid, rev())
    matched = next(r for r in result['rows'] if r['current_id'] == row['current_id'])
    assert float(matched['apparent_rate_mm_year']) == pytest.approx(.33325, abs=.001)
    assert matched['due_date'] is None and matched['mawp_MPa'] is None
    saved = service.batch.result_by_id(result['id'])
    assert saved and not saved['stale']
    app.correct(cid, rev(), row['previous_id'], '11.9')
    assert service.batch.result_by_id(result['id'])['stale']
    updated = next(r for r in app.state(cid)['workspace']['rows'] if r['current_id'] == row['current_id'])
    assert not updated['history_confirmed'] and updated['apparent_rate_mm_year'] is None
    assert app.state(cid)['workspace']['comparison']['cross_sheet']


def test_scan_uses_explicit_date_resolution(tmp_path):
    from evaluator.quick_workflow import single_sheet_campaigns

    p = tmp_path / 'months.xlsx'
    book = Workbook()
    book.active.title = 'UT'
    book.active.append(['CML', 'Circuit', 'Component', 'Prior UT (2023-01) mm', 'Current UT (2026-01) mm'])
    book.active.append(['P1', 'L1', 'Pipe', 12, 11])
    book.save(p)
    service = ProjectService(tmp_path / 'project')
    sid = service.add_source(p).sha256
    service.inspect(sid)
    app = Workspace(service)
    cid = app.open_sheet(sid, 'UT', service.workflow.revision(), ut_only=True)['comparison_id']
    app.campaign_dates(cid, service.workflow.revision(), {'2023-01': '2023-01-12', '2026-01': '2026-01-16'})
    assert {item['date'] for item in app.scan_workbook(sid)[0]['campaigns']} == {'2023-01-12', '2026-01-16'}
    assert {item['date_rank'] for item in single_sheet_campaigns(service, sid, 'UT')} == {'2023-01-12', '2026-01-16'}


def test_three_inputs_autofill_reference_values_and_keep_real_fitting_identity(tmp_path):
    from tests.integration.test_synthetic_reports import write_fixture
    from evaluator.workspace_api import action
    from evaluator.result_export import review_rows

    path = tmp_path / 'minimal.xlsx'
    write_fixture(path, [(11.8, 11.2)] * 2)
    book = load_workbook(path)
    book.active['B8'] = 'S'
    book.active['B9'] = 'E45'
    book.save(path)
    book.close()
    service = ProjectService(tmp_path / 'project')
    sid = service.add_source(path).sha256
    service.inspect(sid)
    rev = service.workflow.revision
    cid = action(service, 'import', dict(source_id=sid, sheet='UT 11-2026', revision=rev()))['comparison_id']
    app = Workspace(service)
    app.apply_code_basis(cid, rev(), 'sheet', [], dict(
        code_family='ASME B31.3', code_asset_type='process_piping',
        code_owner_confirmed='yes', code_evidence='Synthetic documented basis'))
    rows = {r['geometry']: r for r in app.state(cid)['workspace']['rows']}
    pipe, elbow = (rows[g]['current_id'] for g in ('straight_pipe','elbow'))
    assert all(r['source_row_history'] for r in rows.values())
    assert not any(pair['accepted'] for pair in service.workflow.comparison(cid)['rows'])
    app.apply(cid, rev(), [pipe], dict(material='ASTM A106 Grade B', P_psi='800',
                                      structural_minimum_mm='3'))
    app.apply(cid, rev(), [elbow], dict(material='A234 WPB', P_psi='800',
                                       structural_minimum_mm='3'))
    unclassified = {r['geometry']: r for r in app.state(cid)['workspace']['rows']}
    assert unclassified['straight_pipe']['due_date'] is None
    assert unclassified['elbow']['fitting_progress']['straight_pipe_screen']['due_date'] is None
    base = dict(code_family='ASME B31.3', code_asset_type='process_piping',
                code_owner_confirmed='yes', code_evidence='Synthetic documented basis')
    app.apply_code_basis(cid, rev(), 'sheet', [], dict(base, api570_ut_class='2'))
    app.apply_code_basis(cid, rev(), 'selected', [elbow], dict(base, api570_ut_class='1'))
    report = app.evaluate(cid, rev())
    by_id = {r['current_id']: r for r in report['rows']}
    r = by_id[pipe]
    assert r['pressure_thickness_mm'] and r['mawp_MPa'] and r['remaining_life_years']
    assert 'same source workbook row' in r['input_trace']['history']['pairing_basis']
    assert {entry['state'] for entry in report['coverage']} == {'source_row'}
    assert r['due_date'] == '2036-11' and r['input_trace']['interval_policy']['service_class'] == '2'
    assert r['profile']['fields']['S_allow_psi']['value'] == '20000'
    assert r['profile']['fields']['temperature_F']['kind'] == 'assumption'
    assert r['input_trace']['design_inputs']['E_quality'] == '1'
    assert r['input_trace']['design_inputs']['D_outside_mm'] == '219.0750'
    live = action(service, 'location_preview', dict(comparison_id=cid, revision=rev(), id=pipe))
    assert live['required_mm'] == r['required_thickness_mm']
    assert live['current_pressure_psi'] and live['life_years'] == r['remaining_life_years']
    assert live['date'] == r['due_date']
    default = by_id[elbow]['fitting_progress']['straight_pipe_screen']
    assert 'Quality factor E' not in by_id[elbow]['fitting_progress']['screening_missing']
    assert default['assumed_quality_factor'] and default['quality_factor'] == '1' and 'Assumed E = 1' in default['quality_factor_basis']
    assert default['remaining_life_years'] and default['rate_basis'] == 'Calculated from same-row UT history'
    assert float(default['interval_years']) == 5
    assert default['due_date'] == '2031-11'
    assert default['inspection_class'] == '1'
    assert default['schedule_trace']['rounding'] == 'floor whole months'
    assert 'draft screening only' in default['schedule_basis']
    fitting_live = action(service, 'location_preview', dict(comparison_id=cid, revision=rev(), id=elbow))
    assert fitting_live['date'] is None
    assert fitting_live['fitting_progress']['straight_pipe_screen']['due_date'] == default['due_date']
    assert all(by_id[elbow][k] is None for k in ('due_date','mawp_MPa','forecast_mawp_MPa'))
    reference = action(service, 'reference_preview', dict(straight_pipe_fitting_screen=True, values=dict(
        code_family='ASME B31.3', code_edition='2024', geometry='elbow', material='A234 WPB')))
    assert any(x['key'] == 'E_quality' and 'Assumed E = 1' in x['reference'] for x in reference['entries'])
    app.apply(cid, rev(), [elbow], dict(E_quality='.85',W_reduction='1',Y_coefficient='.4'))
    report = app.evaluate(cid, rev())
    r = next(item for item in report['rows'] if item['current_id'] == elbow)
    assert r['routing']['geometry'] == 'elbow' and not r.get('fitting_check')
    assert not r['fitting_progress']['screening_missing'], r['fitting_progress']['screening_missing']
    assert r['fitting_progress']['straight_pipe_screen']['pressure_psi']
    assert r['fitting_progress']['straight_pipe_screen']['quality_factor'] == '.85'
    assert r['fitting_progress']['straight_pipe_screen']['quality_factor_basis'] == 'Entered screening override'
    assert all(r[k] is None for k in ('due_date','mawp_MPa','forecast_mawp_MPa'))
    output = review_rows(report)
    headers = [c['label'] for c in output['columns']]
    row = next(row for row in output['rows'] if row[headers.index('Component geometry')] == 'elbow')
    assert output['row_ids'][output['rows'].index(row)] == r['id']
    from evaluator.calculation_trace_ui import page
    trace = page(report, r)
    assert 'Draft straight-pipe screening' in trace and 'Entered screening override' in trace
    assert row[headers.index('Forecast MAWP (psi)')] is None
    assert row[headers.index('Screening draft current pressure psi')]
    assert row[headers.index('Next inspection')] is None
    assert row[headers.index('Screening draft planning date')] == default['due_date']
    assert row[headers.index('Screening draft interval years')]
    thin = action(service, 'location_preview', dict(comparison_id=cid, revision=rev(), id=elbow,
                                                    values={'structural_minimum_mm': '11.2'}))
    assert thin['fitting_progress']['straight_pipe_screen']['due_date'] is None
    assert any('no draft planning date' in issue for issue in thin['fitting_progress']['screening_missing'])
    app.apply_code_basis(cid, rev(), 'selected', [elbow], dict(base, api570_ut_class='4'))
    plan = next(r for r in app.state(cid)['workspace']['rows'] if r['current_id'] == elbow)
    assert plan['fitting_progress']['straight_pipe_screen']['due_date'] is None
    assert any('owner-operator' in issue for issue in plan['fitting_progress']['screening_missing'])
    with pytest.raises(ValueError, match='API 570 service class'):
        app.apply_code_basis(cid, rev(), 'sheet', [], dict(base, api570_ut_class='5'))


def test_review_defaults_use_only_current_ut_literal_and_reuse_confirmed_basis(tmp_path):
    from evaluator.workspace_api import action
    from tests.integration.test_synthetic_reports import write_fixture
    import json

    path = tmp_path / 'default-rows.xlsx'
    write_fixture(path, [(12, 11)] * 4)
    book = load_workbook(path)
    sheet = book.active
    sheet['I7'] = 'Material grade'
    sheet['I8'] = 'ASTM A106 Grade B'
    sheet['I9'] = '="A106 B"'
    sheet['I10'] = 'N/A'
    sheet['I11'] = 'ASTM A106 Grade B'
    sheet['J7'] = 'Material'
    sheet['J11'] = 'ASTM A53 Grade B'
    for no in range(8, 12):
        sheet[f'B{no}'] = 'S'
    book.create_sheet('Historical design')['A1'] = 'API 5L X52'
    book.save(path)
    book.close()

    service = ProjectService(tmp_path / 'project')
    sid = service.add_source(path).sha256
    service.inspect(sid)
    rev = service.workflow.revision
    app = Workspace(service)
    opening = action(service, 'import', dict(source_id=sid, sheet=sheet.title, revision=rev()))
    cid = opening['comparison_id']
    rows = lambda comparison: {r['current_cell']: r for r in app.state(comparison)['workspace']['rows']}
    assert rows(cid)['E8']['ut_material']['cell'] == 'UT 11-2026!I8'
    assert all(rows(cid)[cell].get('ut_material') is None for cell in ('E9', 'E10', 'E11'))
    basis = dict(code_asset_type='process_piping', code_family='ASME B31.3',
                 code_evidence='Synthetic current-sheet line list', code_owner_confirmed='yes')
    app.apply_code_basis(cid, rev(), 'sheet', [], basis)
    selected = rows(cid)['E8']
    assert selected['profile']['fields']['material']['kind'] == 'literal'
    assert selected['profile']['fields']['material']['basis'] == 'UT 11-2026!I8'
    assert selected['profile']['fields']['S_allow_psi']['value'] == '20000'
    assert 'material' not in selected['input_trace']['overrides']
    assert all(r['code_owner_confirmed'] for r in rows(cid).values())
    assert all(rows(cid)[cell]['material'] is None for cell in ('E9', 'E10', 'E11'))
    app.apply(cid, rev(), [selected['current_id']], dict(material='A53 B'))
    assert rows(cid)['E8']['material'] == 'A53 B'
    assert rows(cid)['E8']['profile']['fields']['material']['kind'] == 'manual_override'
    assert all('material' not in json.loads(r['input_trace']['overrides'].get('source_config_reference') or '{}')
               for r in rows(cid).values())

    campaigns = opening['campaigns']
    previous = min((c for c in campaigns if c['date_rank']), key=lambda c: c['date_rank'])['campaign']
    other = action(service, 'import', dict(source_id=sid, sheet=sheet.title, revision=rev(), previous=previous))
    assert cid != other['comparison_id']
    assert app.prior_code_bases(other['comparison_id'])[0]['code_family'] == 'ASME B31.3'
    assert not any(r['code_owner_confirmed'] for r in rows(other['comparison_id']).values())

    refs = action(service, 'reference_preview', {'values': dict(
        code_family='ASME B31.8', code_edition='2025', material='API 5L X52', product_form='SMLS',
        geometry='straight_pipe', gas_basic_class='2', temperature_F='77',
    )})
    assert {e['key'] for e in refs['entries']} >= {'SMYS_psi', 'T_temp', 'F_class'}


def test_open_sheet_distinguishes_single_campaign_from_no_dated_readings(tmp_path):
    from evaluator.workspace_api import action

    p = tmp_path / 'switching.xlsx'
    book = Workbook()
    photos = book.active
    photos.title = 'Photos'
    photos.append(['Image notes'])
    single = book.create_sheet('Current only')
    single.append(['CML', 'Circuit', 'Component', 'Current UT (2025-03-03) mm'])
    single.append(['P-1', 'Test circuit', 'Pipe', 11.2])
    paired = book.create_sheet('Previous and current')
    paired.append(['CML', 'Circuit', 'Component', 'Prior UT (2023-01-01) mm', 'Current UT (2025-03-03) mm'])
    paired.append(['P-1', 'Test circuit', 'Pipe', 12, 11.2])
    book.save(p)
    book.close()
    service = ProjectService(tmp_path / 'project')
    sid = service.add_source(p).sha256
    service.inspect(sid)

    def open_tab(title):
        return action(service, 'import', dict(source_id=sid, sheet=title, revision=service.workflow.revision()))

    saved = open_tab(paired.title)
    assert saved['comparison_id']
    missing = open_tab(photos.title)
    assert missing['comparison_id'] is None and missing['sheet_outcome'] == 'no_dated_campaigns'
    assert 'No dated UT readings' in missing['message']
    one = open_tab(single.title)
    assert one['comparison_id'] is None and one['sheet_outcome'] == 'single_campaign'
    assert 'pair it with a different dated sheet' in one['message']
    reopened = open_tab(paired.title)
    assert reopened['comparison_id'] == saved['comparison_id'] and reopened['reused']
    assert not service.workflow.comparison(saved['comparison_id'])['stale']
    service.extract(sid, paired.title, _expected_revision=service.workflow.revision())
    assert service.workflow.comparison(saved['comparison_id'])['stale']


@pytest.mark.parametrize('change', [
    {'cell': 'D3'}, {'cell': 'C2'}, {'source_id': 'another'}, {'sheet_name': 'Other'},
    {'inspection_date': None}, {'inspection_date': '2023-01-01'}, {'inspection_date': '2026-01'},
    {'raw_unit': 'in'}, {'raw_value': 'bogus'}, {'review_status': 'excluded'}, {'campaign': 'old'},
])
def test_automatic_same_row_basis_rejects_ineligible_readings(change):
    from evaluator.history_coverage import source_row_pair

    comp = dict(selected_ut_only=True, baseline=['hash', 'UT', 'old'], current_selection=['hash', 'UT', 'new'])
    previous = dict(source_id='hash', sheet_name='UT', cell='C2', raw_unit='mm',
                    raw_value='12', inspection_date='2023-01-01', campaign='old')
    current = dict(previous, cell='D2', raw_value='11', inspection_date='2026-01-01', campaign='new')
    pair = dict(kind='lifecycle_mismatch', previous=previous, current=current, accepted=False)
    assert source_row_pair(comp, pair)
    assert not source_row_pair(dict(comp, stale=True), pair)
    assert not source_row_pair(comp, dict(pair, current=dict(current, **change)))
