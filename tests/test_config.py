from ventelligence.config import Config


def test_config_defauts_et_surcharges():
    c = Config.depuis_env({"API_URL": "http://api:8000/", "PUSHGATEWAY_URL": ""})
    assert c.api_url == "http://api:8000"
    assert c.pushgateway_url is None
    assert c.schedule_cron == "0 2 * * *"
    assert c.dbt_project_dir.name == "warehouse"
