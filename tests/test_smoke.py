from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import app as news_app


def test_home_page():
    news_app.app.config["TESTING"] = True
    client = news_app.app.test_client()
    response = client.get("/")
    assert response.status_code == 200
    assert "NewsFeed" in response.get_data(as_text=True)


def test_login_page():
    news_app.app.config["TESTING"] = True
    client = news_app.app.test_client()
    response = client.get("/login")
    assert response.status_code == 200
