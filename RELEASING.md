# Releasing Mobix to PyPI

Releases are published by `.github/workflows/release.yml` with PyPI
**Trusted Publishing**: no API token is stored in GitHub.

## One-time setup (project owner)

1. Sign in to https://pypi.org (turn on two-factor authentication).
2. Account → **Publishing** → **Add a new pending publisher** → GitHub, with:
   - PyPI project name: `mobix`
   - Owner: `xudikk`
   - Repository name: `mobix`
   - Workflow name: `release.yml`
   - Environment name: `pypi`
3. In GitHub: repository **Settings → Environments → New environment** named `pypi`
   (optionally require your approval before each publish).

## Each release

1. Set the new version in `pyproject.toml` and `mobix/__init__.py`.
2. Commit to `main`, then tag and push the tag:

   ```bash
   git tag v0.3.1
   git push origin v0.3.1
   ```

3. The workflow checks that the tag matches the version, runs the tests,
   builds the wheel and sdist, checks them, installs the wheel in a clean
   environment, and publishes to PyPI.

**Since 0.7, publish a GitHub Release** (not only the tag): Releases → Draft a new release →
tag `vX.Y.Z` on `main` → Publish release. Publishing it runs `client.yml`, which attaches
Mobix's preview window for Linux, Windows and macOS and `mobix-preview.apk` to the release.
`mobix runserver` downloads the window from there, so a version without them has no preview.
A version number can be uploaded to PyPI only once, so every release needs a new version.
