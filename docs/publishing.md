# Publishing the Python SDK and CLI

The SDK and CLI ship together as `skillenai`. Only an intentional run of
[Publish to PyPI](../.github/workflows/publish.yml) on `main` can publish through this workflow.
Pushes, merges and tags do not trigger it.

## One-time setup for maintainers

1. In [GitHub Environments](https://github.com/skillenai/skillenai-api-skill/settings/environments),
   create `pypi`. Under **Deployment branches and tags**, select **Selected branches and tags**
   and allow only the branch `main`. Add a required reviewer for releases if available.
   Set these restrictions before granting trust so another branch cannot use the environment
   with a modified workflow.
2. Sign in to the PyPI account that should own the package. Verify your email and enable
   two-factor authentication. In [account publishing settings](https://pypi.org/manage/account/publishing/),
   add a pending GitHub publisher with these values.

   | Field | Value |
   | --- | --- |
   | PyPI project name | `skillenai` |
   | Owner | `skillenai` |
   | Repository name | `skillenai-api-skill` |
   | Workflow name | `publish.yml` |
   | Environment name | `pypi` |

   [A pending publisher](https://docs.pypi.org/trusted-publishers/creating-a-project-through-oidc/)
   does not reserve the name. The first publication creates the project and retains the publisher
   for future releases. If you already own this project, configure the publisher in the
   project's publishing settings instead. No PyPI token or GitHub secret is needed.

## Release

1. Review the release commit on `main` and confirm its version in `pyproject.toml` is unused on PyPI.
2. In GitHub Actions, choose **Publish to PyPI → Run workflow**, select `main` and enter that
   exact version without a `v` prefix. This is a live publication. Without a required reviewer,
   publication follows successful validation automatically.
3. The build job checks the version, runs tests, builds the wheel from the source distribution,
   checks both files and exercises the installed CLI in a clean environment. If approval is
   required, verify the commit and both filenames in the run's artifact before approving.
   Only the separate upload job receives permission to request an OIDC token.
4. On [PyPI](https://pypi.org/project/skillenai/), verify the version and both files.
   Test the release in a new virtual environment with `python -m pip install skillenai==VERSION`
   (substitute the published version), then run `skillenai describe`.
