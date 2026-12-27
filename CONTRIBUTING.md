# Contributing

Use this repository for the public library, installer, browser lab and reproducible examples. Give the maintainer a small input, the decision you expected and what happened. Preserve attribution and keep changes usable without access to a private environment.

- For a new adapter, document the permission check, the stable message ID and the status available after a timeout. Use a simulated channel in tests.
- For a production lesson, recreate the decision with fictional data and a fresh environment. Use the [chat walkthrough](docs/DEPLOYMENT-STORY.md) as an example. Leave actual conversations, service configuration and deployment identifiers out of commits.
- For an installer change, test a clean account, repeat installation and recovery with the previous release. Verify the active process and saved data separately.

Run the [development checks](README.md#develop-and-verify-the-library). Document any checks you could not run. Use [private reporting](SECURITY.md) for sensitive concerns.
