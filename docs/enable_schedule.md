# Turn the monthly schedule on again

GitHub disables the schedule of the monthly refresh after 60 days with no activity in the
repository, and a run that does not start opens no issue
([Pipeline reference](develop.md#monthly-refresh)). The
[page of the workflow](https://github.com/tryph0n/public-money-fr/actions/workflows/data-refresh.yml)
in the Actions tab shows whether it is enabled.

To turn the schedule on again, open the Actions tab, choose "data-refresh" and click "Enable
workflow" (or run `gh workflow enable data-refresh.yml`).
