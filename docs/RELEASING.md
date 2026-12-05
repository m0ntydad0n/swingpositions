# Releasing

Releases are published to PyPI by `.github/workflows/release.yml` when a version tag is pushed. The
workflow uses PyPI [trusted publishing](https://docs.pypi.org/trusted-publishers/): GitHub Actions gets a
short-lived token from PyPI over OIDC, so no API token is stored anywhere.

## One-time setup

1. **GitHub environment.** In the repository: Settings, Environments, New environment, name it `pypi`.
   Add yourself under "Required reviewers" so every publish waits for an approval click, and optionally
   restrict deployment to tags matching `v*`.
2. **PyPI trusted publisher.** For the first release the project does not exist yet, so add a *pending*
   publisher: on pypi.org, Your account, Publishing, "Add a new pending publisher", with
   - PyPI project name: `swingpositions`
   - Owner: `m0ntydad0n`
   - Repository name: `swingpositions`
   - Workflow name: `release.yml`
   - Environment name: `pypi`

   After the first upload the publisher becomes a normal one under the project's settings.

## Each release

1. Update the version in both `pyproject.toml` (`version`) and `src/swingpositions/__init__.py`
   (`__version__`), in the agent manifests (`.claude-plugin/plugin.json`, `.claude-plugin/marketplace.json`,
   `.cursor-plugin/plugin.json`, `gemini-extension.json`), and add a section to `CHANGELOG.md`. If an example
   file changes, update its SHA-256 in `src/swingpositions/examples.py` and set `EXAMPLES_FALLBACK_REF` to the
   new tag.
2. Check locally:

   ```sh
   ruff check . && ruff format --check .
   python -m build
   python -m venv /tmp/rel && /tmp/rel/bin/pip install dist/*.whl pytest
   /tmp/rel/bin/python -m pytest -q tests
   node --test tests/viewer/*.test.mjs
   /tmp/rel/bin/swingpositions viewer --demo --out /tmp/demo-site
   ```

3. Commit, then tag and push:

   ```sh
   git tag -a v0.1.0 -m "swingpositions 0.1.0"
   git push origin main v0.1.0
   ```

4. The workflow checks that the tag (without the leading `v`) equals both version strings and the manifests', builds the sdist
   and wheel with `python -m build`, runs the tests against the built wheel and the viewer's node tests,
   then waits for approval in the `pypi` environment and uploads with `pypa/gh-action-pypi-publish`.
5. Create a GitHub release from the tag with the changelog section as notes (optional; the workflow does
   not do this).

Tags containing `-rc` (for example `v0.2.0-rc1`) do not trigger a publish: use them to mark release
candidates. A version that has been uploaded to PyPI can never be uploaded again, even after deleting it,
so a broken release needs a new version number.
