def test_monthly_report_skill_change_runs_its_contract_tests():
    scope = rvs.resolve_scope(_contract(), ["skills/monthly-market-report/SKILL.md"])
    ids = {t["id"] for t in scope["required_targets"]}
    assert "capability.projection" in ids
    assert "pytest:tests/service/test_monthly_market_report.py" in ids
