"""Ask the Hub to check the YAML metadata of a dataset card before the upload.

The Hub rejects a wrong key or a wrong value of the YAML only when the card is uploaded, so a
publish sends the text of the `README.md` to the check of the Hub first. The check sends no
token. It reads the YAML only, not the body of the card, and a value outside the Hub lists gives
a warning with HTTP 200, which does not stop the publish.

It fails closed: a rejection (HTTP 400) raises `CardRejectedError`; a timeout, a network error
or any other HTTP error is not caught, so the publish stops before any write call.
"""

import logging

from huggingface_hub import constants, get_session, hf_raise_for_status

from core.publish.errors import PublishStop

logger = logging.getLogger(__name__)

TIMEOUT_SECONDS = 30.0
_BAD_REQUEST = 400


class CardRejectedError(PublishStop):
    """The Hub rejects the YAML metadata of the card."""


def check_card(repo_id: str, content: str) -> None:
    """Send the text of a card to the YAML check of the Hub.

    `huggingface_hub.RepoCard.validate` is not used: it sends the YAML written again from the
    parsed card, which drops the keys with no value, so it may check a text that differs from
    the upload, and it has no timeout. A timeout, a network error or any other HTTP error ends
    the call with the error of the library.

    Args:
        repo_id: The dataset, for the error message.
        content: The exact text of the `README.md` that the publish uploads.

    Raises:
        CardRejectedError: If the Hub answers HTTP 400; the message names the dataset and holds
            the message of the Hub.
    """
    response = get_session().post(
        f"{constants.ENDPOINT}/api/validate-yaml",
        json={"repoType": "dataset", "content": content},
        headers={"Accept": "text/plain"},
        timeout=TIMEOUT_SECONDS,
    )
    if response.status_code == _BAD_REQUEST:
        raise CardRejectedError(f"{repo_id}: the Hub rejects the card: {response.text}")
    hf_raise_for_status(response)
    logger.info("%s: the Hub accepts the YAML of the card", repo_id)
