# public-money-fr

Open data projects on French public money, built on a shared core package.

- Application: <https://public-money-fr.onrender.com>. Its pages are in French. It runs on a free instance: after 15 minutes without a visit, the first page takes
  about a minute to load.
- Source code: <https://github.com/tryph0n/public-money-fr>.
- Datasets, on Hugging Face in the `sam-bot` namespace:
  [public-money-core](https://huggingface.co/datasets/sam-bot/public-money-core),
  [public-money-finance](https://huggingface.co/datasets/sam-bot/public-money-finance),
  [public-money-security](https://huggingface.co/datasets/sam-bot/public-money-security) and
  [public-money-election](https://huggingface.co/datasets/sam-bot/public-money-election).
  The file list of each dataset shows what it holds.

This site holds:

- the [data catalogue](catalogue.md): the producer, licence and date of last update of each
  source of the manifest, with one page for each source;
- the help of each command ([Commands](_generated/cli.md)) and the reference for a developer
  ([Develop](develop.md));
- the [methods](methods.md) of fetch, parse and check;
- the [State budget model](state_budget_model.md): the rules that turn the State budget files
  into shared tables;
- the [Revenue sources](revenue_sources.md): the file of each year and stage of the revenue
  table, or the reason why there is none;
- one page for each project, empty for now;
- the [API reference](api/index.md) of the package `core`.

```{toctree}
:maxdepth: 2
:caption: Contents

catalogue
_generated/cli
develop
add_source
methods
state_budget_model
revenue_sources
public_finance
security_means
election_2027
api/index
```
