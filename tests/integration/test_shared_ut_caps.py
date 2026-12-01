from decimal import Decimal
from io import BytesIO

from openpyxl import load_workbook
import pytest

from evaluator.app_services import ProjectService
from evaluator.result_export import workbook_bytes
from evaluator.workspace import Workspace
from evaluator.workspace_api import action
from tests.integration.test_synthetic_reports import write_fixture


@pytest.mark.parametrize('overrides, years, due', [
    ({'interval_cap_years': '2'}, Decimal('2'), '2028-11'),
    ({'interval_cap_years': '12', 'interval_fraction': '.04'}, None, None),
    ({'interval_cap_years': '12', 'interval_fraction': '.8'}, Decimal('5'), '2031-11'),
])
def test_fitting_screen_honors_shorter_batch_policy(tmp_path, overrides, years, due):
    path = tmp_path / 'Synthetic.xlsx'
    write_fixture(path, [(11.8, 11.2)] * 2)
    book = load_workbook(path)
    book.active['B8'] = 'S'
    book.active['B9'] = 'E45'
    book.save(path)
    book.close()
    service = ProjectService(tmp_path / 'project')
    source = service.add_source(path).sha256
    service.inspect(source)
    rev = service.workflow.revision
    cid = action(service, 'import', dict(source_id=source, sheet='UT 11-2026', revision=rev()))['comparison_id']
    app = Workspace(service)
    app.apply_code_basis(cid, rev(), 'sheet', [], dict(code_family='ASME B31.3',
        code_asset_type='process_piping', code_evidence='Synthetic', code_owner_confirmed='yes',
        api570_ut_class='1'))
    rows = {r['geometry']: r['current_id'] for r in app.state(cid)['workspace']['rows']}
    for geometry, material in [('straight_pipe', 'ASTM A106 Grade B'), ('elbow', 'A234 WPB')]:
        app.apply(cid, rev(), [rows[geometry]], dict(material=material, P_psi='800',
                  structural_minimum_mm='3'))
    action(service, 'apply', dict(comparison_id=cid, revision=rev(), ids=list(rows.values()),
                                 values=overrides, fill_missing=False))
    result = app.evaluate(cid, rev())
    by_id = {row['current_id']: row for row in result['rows']}
    pipe, elbow = (by_id[rows[key]] for key in ('straight_pipe', 'elbow'))
    assert all(row['input_trace']['overrides']['interval_cap_years'] == overrides['interval_cap_years']
               for row in (pipe, elbow))
    screen = elbow['fitting_progress']['straight_pipe_screen']
    if years is None:
        expected = Decimal(screen['remaining_life_years']) * Decimal(overrides['interval_fraction'])
        assert abs(Decimal(screen['interval_years']) - expected) < Decimal('1e-25')
    else:
        assert Decimal(pipe['inspection_interval_years']) == Decimal(screen['interval_years']) == years
        assert pipe['due_date'] == screen['due_date'] == due
    assert elbow['due_date'] is None
    book = load_workbook(BytesIO(workbook_bytes(result)), read_only=True, data_only=True)
    vals = list(book['Calculations'].values)
    cols = vals[1]
    exported_elbow = next(row for row in vals[2:] if row[cols.index('Component geometry')] == 'elbow')
    assert exported_elbow[cols.index('Screening draft planning date')] == screen['due_date']
    assert exported_elbow[cols.index('Next inspection')] is None
    book.close()
