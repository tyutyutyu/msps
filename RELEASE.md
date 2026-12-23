# Release Process

## Branching Model

`main` is the only long-lived branch and is protected: every change, including
version bumps, lands through a pull request from a short-lived branch
(`feature/*`, `fix/*`, `release/*`). Production tags are created on `main`.

## Prerequisites

- All changes committed on the working branch
- `task` (Task runner) and `uv` installed

> `.scripts/start-release.sh <version>` automates the steps below. When started
> on `main`, it creates a `release/<version>` branch for the version bump.

## Dependency vulnerabilities

`task verify` (and `task dev:verify`) runs `task deps:vulnerabilities` after the
`deptry` audit. It runs `uv audit` on every locked dependency, including all
extras, and fails when one of them has a known vulnerability. A newly published
advisory can therefore fail a pull request that did not touch any dependency.
Renovate's lock file maintenance refreshes `uv.lock` regularly to keep this
window small.

To resolve a failure:

- Transitive dependency: run `uv lock --upgrade-package <name>` and commit
  `uv.lock`.
- Direct dependency: raise its version in `pyproject.toml` to a fixed release,
  run `uv lock`, and commit both files.
- No fixed release yet: add `--ignore-until-fixed <ID>` to the command of
  `deps:vulnerabilities` in `Taskfile.yml`. The ignore ends as soon as a fix is
  available. Put a YAML comment on the line above the command with the advisory
  identifier, the reason and the date.

## Changelog

`CHANGELOG.md` (Keep a Changelog format) is the single source of release notes.
Every pull request with a user-visible change adds an entry under
`## [Unreleased]` in the same pull request.

At release time, `.scripts/changelog-release.sh <version>` moves the entries
under `## [Unreleased]` to a new `## [<version>] - <date>` section and leaves a
fresh, empty `## [Unreleased]` above it (the date is today in UTC, or
`CHANGELOG_DATE` when set). It fails and leaves the file unchanged when
`Unreleased` has no entries or the version section already exists.
`.scripts/changelog-section.sh <version>` prints the body of a version section;
the production workflow publishes it as the GitHub Release text. Release
candidates do not touch `CHANGELOG.md`.

## Test Release (TestPyPI)

1. Bump version to an RC identifier (e.g. `1.0.3rc1`):
   ```bash
   task version-bump -- patch   # or minor / major
   # then manually set the rc suffix in pyproject.toml if needed
   ```
2. Verify everything passes:
   ```bash
   task dev:verify
   ```
3. Commit the version change, then tag and push:
   ```bash
   git add pyproject.toml uv.lock && git commit -m "chore: bump version to 1.0.3rc1"
   task release:test VERSION="$(uv version --short)"
   ```
4. The `v1.0.3rc1` tag triggers the **Publish to TestPyPI** workflow.
5. Validate the published package installs and works:
   ```bash
   pip install -i https://test.pypi.org/simple/ msps==1.0.3rc1
   msps --help
   ```

## Production Release (PyPI)

1. Move the `Unreleased` changelog entries to the new version, then bump the
   version to a stable identifier (e.g. `1.0.3`):
   ```bash
   .scripts/changelog-release.sh 1.0.3
   task version-bump -- patch   # or minor / major
   ```
2. Verify everything passes:
   ```bash
   task dev:verify
   ```
3. Commit, merge to `main`, then tag and push:
   ```bash
   git add CHANGELOG.md pyproject.toml uv.lock && git commit -m "chore: bump version to 1.0.3"
   # open and merge PR to main
   task release:prod VERSION=1.0.3
   ```
4. The `v1.0.3` tag triggers the **Publish to PyPI** workflow, which:
   - Extracts the `1.0.3` section of `CHANGELOG.md` to `release-notes.md`
     (a missing or empty section stops the release before anything is published)
   - Generates a CycloneDX SBOM of the runtime dependencies,
     `sbom/msps-1.0.3.cdx.json` (a failure stops the release before anything is
     published)
   - Publishes to PyPI via Trusted Publishing
   - Signs the wheel, the source distribution and the SBOM with Sigstore
   - Creates a GitHub Release with the changelog section as its notes, and
     attaches the signed files, including the SBOM, with their Sigstore bundles

## Tag Format

| Target   | Tag format       | Example       |
|----------|------------------|---------------|
| TestPyPI | `v<X.Y.Z>rc<N>` | `v1.0.3rc1`  |
| PyPI     | `v<X.Y.Z>`      | `v1.0.3`     |

> **Note:** The git tag version (without the `v` prefix) must exactly match `project.version` in `pyproject.toml`. Both release workflows verify this before publishing.
