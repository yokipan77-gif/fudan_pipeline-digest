import pytest

from src.common import DigestError
from src.config import Config
from src.studio import Preferences, cloud_credentials


def test_only_ask_cloud_when_needed(monkeypatch):
    def unexpected(host):
        pytest.fail(f"unexpected prompt for {host}")

    for mode in ("local", "extractive", "transcript"):
        cfg = Config({"mode": mode})
        assert cloud_credentials(cfg, unexpected) is cfg
    cloud = Config({"mode": "ai"})
    assert cloud_credentials(cloud, lambda _: None) is None
    hosts = []

    def prompt(host):
        hosts.append(host)
        return " temporary "

    session = cloud_credentials(cloud, prompt)
    assert session.api_key == "temporary"
    assert cloud_credentials(session, unexpected) is session
    with pytest.raises(DigestError):
        _ = cloud.api_key
    monkeypatch.setenv("DEEPSEEK_API_KEY", "from-env")
    assert cloud_credentials(cloud, unexpected).api_key == "from-env"
    custom = cloud.override(deepseek_base_url="https://provider.example.test/v1")
    assert cloud_credentials(custom, prompt).api_key == "temporary"
    assert hosts == ["api.deepseek.com", "provider.example.test"]
    with pytest.raises(DigestError):
        cloud_credentials(cloud.override(deepseek_base_url="http://bad.test"), unexpected)


def test_studio_preferences_do_not_replace_unselected_options():
    cfg = Config({"mode": "local", "whisper_language": "en", "word_timestamps": True})
    updated = Preferences(local_model="test", words="辛普森悖论").apply(cfg)
    assert updated.model == "test" and updated["whisper_hotwords"] == "辛普森悖论"
    assert updated["whisper_language"] == "en" and updated["word_timestamps"]
    assert cfg.model != "test" and cfg["whisper_hotwords"] == ""
    with pytest.raises(DigestError):
        Preferences(limit=-1).apply(cfg)
    with pytest.raises(DigestError):
        Preferences(words="a" * 401).apply(cfg)


def test_doctor_without_asr_fails_for_explicit_cuda(monkeypatch, tmp_path):
    from src import doctor

    monkeypatch.setattr(doctor.importlib.util, "find_spec", lambda target: None)
    monkeypatch.setattr(doctor, "ffmpeg", lambda cfg: "no-such-program")
    assert doctor.diagnose(Config()) == 0
    assert doctor.diagnose(Config({"whisper_device": "cuda"})) == 1
