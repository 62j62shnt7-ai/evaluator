from io import BytesIO

from openpyxl import load_workbook

from evaluator.result_export import workbook_bytes
from tests.integration.test_synthetic_reports import open_fixture


def test_straight_pipe_class4_withholds_retained_interval_and_export(tmp_path):
    service, workspace, cid = open_fixture(tmp_path, 'Synthetic.xlsx', [(11.8, 11.2)])
    rev = service.workflow.revision
    workspace.restrict_to_ut(cid, rev())
    basis = dict(code_family='ASME B31.3', code_asset_type='process_piping',
                 code_owner_confirmed='yes', code_evidence='Synthetic')
    workspace.apply_code_basis(cid, rev(), 'sheet', [], dict(basis, api570_ut_class='1'))
    oid = workspace.state(cid)['workspace']['rows'][0]['current_id']
    workspace.apply(cid, rev(), [oid], dict(material='ASTM A106 Grade B', P_psi='800',
        structural_minimum_mm='3', interval_fraction='.5', interval_cap_years='10',
        selected_interval_years='4'))
    before = workspace.evaluate(cid, rev())['rows'][0]
    assert before['due_date']
    workspace.apply_code_basis(cid, rev(), 'sheet', [], dict(basis, api570_ut_class='4'))
    saved = workspace.evaluate(cid, rev())
    after = saved['rows'][0]
    assert after['remaining_life_years'] == before['remaining_life_years']
    assert after['mawp_MPa'] == before['mawp_MPa']
    assert after['due_date'] is after['inspection_interval_years'] is after['forecast_mawp_MPa'] is None
    assert after['input_trace']['overrides']['selected_interval_years'] == '4'
    assert 'owner-operator' in after['input_trace']['interval_policy']['reference']
    book = load_workbook(BytesIO(workbook_bytes(saved)), read_only=True, data_only=True)
    calc = list(book['Calculations'].values)
    col = calc[1].index('Next inspection')
    assert calc[2][col] is None
    book.close()
