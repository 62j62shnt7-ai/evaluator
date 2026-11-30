from evaluator.asme_catalog_ui import page, source_catalog


def test_clean_checkout_displays_local_catalog_setup(monkeypatch, tmp_path):
    monkeypatch.setenv('UT_EVALUATOR_ASME_CATALOG', str(tmp_path / 'missing.json.gz'))
    source_catalog.cache_clear()
    try:
        assert not source_catalog()
        assert 'No local source index configured' in page({})
        assert '/codes#lookups' in page({})
    finally:
        source_catalog.cache_clear()
