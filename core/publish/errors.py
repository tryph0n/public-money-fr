"""The base class of the checks that stop the publish of one dataset."""


class PublishStop(ValueError):
    """A check of the project stopped the publish of one dataset, before any upload of it.

    The command logs `ERROR <message>`, exits with code 2 and goes on with the next dataset. The
    report of a failed refresh (`.github/scripts/report-refresh-failure.sh`) gives the advice
    "fix it in a pull request" for each `ERROR` line of the step `publish` except the missing
    token, the check of `validate` before the first upload (`PUBLISH_REFUSED` of `core/cli.py`,
    which stops every dataset and has its own advice), and a tag that failed after the upload
    (`TagError` of `core/publish/publisher.py`), so a new check that stops a dataset subclasses
    this class and has a case in `tests/test_workflows.py` (a test lists the subclasses and fails
    for a class with no case).
    """
