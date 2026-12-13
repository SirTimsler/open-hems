# Contributing to Open HEMS

Read the shared [development rules](AGENTS.md) before working on a change. They apply to contributors and coding assistants.

Use [GitHub Issues](https://github.com/SirTimsler/open-hems/issues/new/choose) for bug reports or suggestions. Include your Home Assistant and Open HEMS versions, source entity types, units and sign conventions where relevant. Use sample values and remove credentials, addresses and private device details.

For code changes, use a branch in your fork and open a pull request with the problem, expected behaviour and how you verified the change. Include a regression test when an existing path can fail. When you change the configuration form, update both translation files.

Home Assistant Core 2025.12.5 and 2026.11.3 are the test targets. Run the suite in a virtual environment with the Home Assistant version you are verifying.

```sh
python -m unittest discover -s tests -v
```

The suite uses simulated Home Assistant entities for PV, battery, grid and utility inputs. See [release preparation](docs/RELEASING.md) for the maintainer workflow.
