# Import boundary

A project under `projects/` imports `core` and never another project, and `core` imports no
project. A project can then move to its own repository later, by moving its folder and its
dataset.

The test `tests/test_import_boundaries.py` enforces the rule in CI. It reads every `.py` and
`.pyi` file under `core/` and under each folder of `projects/`, so a new project is covered with
no change to the test. It is a static scan: an import built at run time (from a computed string
or through `getattr`) is out of its reach, as the docstring of the test says.
