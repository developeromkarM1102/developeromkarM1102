# GitHub Pages deployment for live profile graphics

This workflow generates the contribution calendar, statistics, and contribution snake
inside the Actions runner, then deploys them as a GitHub Pages artifact.

It does **not** run `git commit`, `git push`, or publish to an `output` branch.
Scheduled refreshes therefore do not add commits to this repository.

## One-time setup

1. Open this repository on GitHub.
2. Go to **Settings → Pages**.
3. Under **Build and deployment → Source**, select **GitHub Actions**.
4. Go to **Actions → Update GitHub Profile Analytics → Run workflow**.
5. After the workflow succeeds, the README images load from:
   - `https://developeromkarm1102.github.io/assets/contributions.svg`
   - `https://developeromkarm1102.github.io/assets/github-stats.svg`

The workflow also deploys snake SVGs under `/snake/`.

## Refresh behavior

The workflow runs every 12 hours, on pushes to `main`, and when manually dispatched.
Generated files are created in `dist/` and uploaded as a Pages artifact. They are not
written back into the checked-out repository.
