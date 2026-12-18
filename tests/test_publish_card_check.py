from unittest.mock import create_autospec

import httpx2
import pytest
from huggingface_hub.errors import HfHubHTTPError

from core.publish import card_check
from core.publish.card_check import CardRejectedError, check_card

URL = "https://huggingface.co/api/validate-yaml"


def session_answering(
    monkeypatch: pytest.MonkeyPatch, status: int, text: str = ""
) -> httpx2.Client:
    session = create_autospec(httpx2.Client, instance=True)
    session.post.return_value = httpx2.Response(
        status, text=text, request=httpx2.Request("POST", URL)
    )
    monkeypatch.setattr(card_check, "get_session", lambda: session)
    return session


def test_the_check_posts_the_exact_text_with_a_timeout_and_no_token(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    session = session_answering(monkeypatch, 200)
    check_card("sam-bot/public-money-core", "---\npretty_name: X\n---\n# X\n")
    session.post.assert_called_once()
    (url,), sent = session.post.call_args
    assert url == URL
    assert sent["json"] == {"repoType": "dataset", "content": "---\npretty_name: X\n---\n# X\n"}
    assert sent["headers"] == {"Accept": "text/plain"}
    assert sent["timeout"] == card_check.TIMEOUT_SECONDS


def test_a_rejection_names_the_dataset_and_holds_the_message_of_the_hub(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    session_answering(
        monkeypatch, 400, '{"errors":[{"message":"\\"pretty_nam\\" is not allowed"}]}'
    )
    with pytest.raises(CardRejectedError) as error:
        check_card("sam-bot/public-money-core", "x")
    assert str(error.value) == (
        'sam-bot/public-money-core: the Hub rejects the card: {"errors":[{"message":'
        '"\\"pretty_nam\\" is not allowed"}]}'
    )


def test_another_http_error_is_not_turned_into_a_rejection(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    session_answering(monkeypatch, 503, "down")
    with pytest.raises(HfHubHTTPError):
        check_card("sam-bot/public-money-core", "x")


def test_a_timeout_is_not_caught(monkeypatch: pytest.MonkeyPatch) -> None:
    session = session_answering(monkeypatch, 200)
    session.post.side_effect = httpx2.ReadTimeout("slow")
    with pytest.raises(httpx2.ReadTimeout):
        check_card("sam-bot/public-money-core", "x")
