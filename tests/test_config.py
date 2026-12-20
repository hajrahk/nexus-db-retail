from nexus_db import config


def test_defaults_are_sane():
    assert config.app.num_shards >= 1
    assert config.postgres.port > 0


def test_safe_summary_hides_password():
    cfg = config.PostgresConfig(password="supersecret")
    assert "supersecret" not in cfg.safe_summary()
    assert "supersecret" not in repr(cfg)
