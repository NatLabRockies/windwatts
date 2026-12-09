# Contributing to WindWatts

We welcome contributions! Please follow these guidelines to ensure a smooth process.

## Getting Started

See the [Quickstart Guide](docs/02-quickstart.md) to set up your development environment.

## Pull Request Process

1. Create a short-lived branch from `develop`, using a descriptive name such as `feat/add-map-layer` or `fix/api-timeout`.
2. Make your changes and use clear [Conventional Commit](https://www.conventionalcommits.org/) messages.
3. Run `make format` and `make verify`.
4. Open a Pull Request targeting `develop` and describe the changes and validation.
5. After review and CI pass, squash-merge the PR. The PR title becomes the commit message on `develop`.

## Branch Naming

Use a type prefix and a short description. Include an issue number when applicable:

- `feat/add-map-layer`
- `fix/api-timeout-123`
- `docs/update-quickstart`
- `chore/update-dependencies`

## Releases

`develop` is the integration branch and `main` contains released code. Release by fast-forwarding `main` to a verified commit on `develop`; do not squash-merge `develop` into `main` to maintain linear history.

1. Ensure every change on `develop` is ready to release and CI passes.
2. Review the commits that will be released:

   ```bash
   git fetch origin
   git log --oneline origin/main..origin/develop
   ```

3. Open a release Pull Request from `develop` to `main` titled `release: vX.Y.Z` for review. Do not merge it with the GitHub merge button.
4. After approval, a release maintainer fast-forwards `main` to `develop`. GitHub then marks the release Pull Request as merged. This push succeeds only if it can advance `main` without rewriting history:

   ```bash
   git push origin origin/develop:main
   ```

5. Create and push an annotated semantic-version tag on the released `main` commit:

   ```bash
   git tag -a vX.Y.Z -m "vX.Y.Z" origin/main
   git push origin vX.Y.Z
   ```

6. Create a GitHub Release from the tag and generate its release notes.

Use semantic versioning: increment the major version for breaking changes, the minor version for new features, and the patch version for fixes.

### Hotfixes

If everything on `develop` is ready to release, squash-merge the fix into `develop` and release it as above.

Otherwise, release the fix from the latest tag without changing `main` or rewriting `develop`:

```bash
git fetch origin --tags
git switch -c hotfix/vX.Y.Z <latest-tag>
# commit the fix, then:
git tag -a vX.Y.Z -m "vX.Y.Z"
git push origin hotfix/vX.Y.Z vX.Y.Z
```

Deploy from the tag, then add the fix to `develop` through a normal squash-merged Pull Request (for example with `git cherry-pick -x`). The next release fast-forwards `main` and includes it.

## Standards

- **Commits**: Use clear, descriptive commit messages. We encourage [Conventional Commits](https://www.conventionalcommits.org/).
  - `feat: add new map layer`
  - `fix: resolve api timeout`
  - `docs: update quickstart guide`
- **Code Style**: Follow the existing patterns in the codebase.
  - **Frontend**: Prettier & ESLint are configured. Run `npm run format` before committing.
  - **Backend**: PEP 8 compliance is expected.
- **Tests**: Add tests for new features or bug fixes.
- **CI**: The `verify` GitHub Actions check runs `make verify` for Pull Requests targeting `develop` and pushes to `develop`.
