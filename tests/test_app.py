from pathlib import Path

from streamlit.testing.v1 import AppTest

APP = str(Path(__file__).resolve().parents[1] / "app" / "streamlit_app.py")


def test_app_runs_on_bundled_sample():
    at = AppTest.from_file(APP, default_timeout=180).run()
    assert not at.exception
    assert {"Tasks", "Finished", "Evicted at least once"} <= {m.label for m in at.metric}
