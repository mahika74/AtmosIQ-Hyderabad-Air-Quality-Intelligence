# GitHub and Render release checklist

## 1. Create the GitHub repository

Create a **new public repository** named `AtmosIQ-Hyderabad-Air-Quality-Intelligence` under the GitHub account that owns this project. Do not initialise it with a README, `.gitignore`, or licence because the local project already contains these files.

Set visibility to **Public** as requested. The OpenCity Hyderabad air-quality dataset catalogue labels the 2017–2023 hourly AQI collection as `Other (Public Domain)`, and the 2024–2025 15-minute station resources are likewise labelled `Public Domain` in their resource metadata. Preserve the attribution in `DATA_ATTRIBUTION.md`. Public means anyone can view, clone, download, and fork the repository; removing a file later cannot recall copies already made.

## 2. Run the project preflight and stage all project assets

From PowerShell in the project root:

```powershell
.\scripts\PREPARE_GITHUB.ps1
```

The script verifies all eight raw CSV files against their recorded byte sizes and SHA-256 hashes, checks the generated Phase 3–6 outputs/manifests, detects files nearing GitHub's 100 MB single-file limit, scans common secret-file names, initialises Git if required, and stages the project. Review the staged file list and confirm that `data/raw`, `data/processed`, and `data/reports` appear.

Then commit:

```powershell
git commit -m "Release AtmosIQ Hyderabad air-quality intelligence"
```

If Git asks for an identity, configure your own name and email using the values associated with your GitHub account:

```powershell
git config user.name "YOUR NAME"
git config user.email "YOUR GITHUB EMAIL"
```

## 3. Push the branch to GitHub

If `gh` (GitHub CLI) is installed and authenticated:

```powershell
gh auth status
gh repo create AtmosIQ-Hyderabad-Air-Quality-Intelligence --public --source . --remote origin --push
```

If the public repository was already created in the GitHub website, use:

```powershell
git remote add origin https://github.com/mahika74/AtmosIQ-Hyderabad-Air-Quality-Intelligence.git
git push -u origin main
```

If `origin` already exists, inspect it first with `git remote -v`; do not overwrite an unrelated remote.

## 4. Public-repository safety and licensing

Before pushing, inspect `git status --short` and `git diff --cached --stat`. Do not publish `.env` files, tokens, credentials, private keys, local database dumps, personal files, or logs. The preflight script checks common secret filenames, but filename checks are not a substitute for reviewing staged content and enabling GitHub secret scanning/push protection.

Repository visibility and an open-source software licence are separate choices. This setup does not add a software licence. If you want others to reuse or modify the AtmosIQ source code, choose and add a licence (for example, MIT) deliberately; otherwise, public visibility alone does not grant a general copyright licence.

## 5. Connect the repository to Render

1. Sign in to Render.
2. Connect GitHub under Render account settings and grant access to the new repository.
3. Choose **New → Blueprint**.
4. Select `mahika74/AtmosIQ-Hyderabad-Air-Quality-Intelligence`.
5. Review the single service described by `render.yaml` (`atmosiq-hyderabad`, Docker, Singapore, Free plan).
6. Apply the Blueprint and monitor the first Docker build.

The Free plan is only for an initial demo/acceptance run. It has 512 MB RAM and 0.1 CPU, sleeps after 15 minutes idle, and may take about a minute to wake. Upgrade after measuring memory/performance or when an always-on service is required.

## 6. Verify after deployment

Use the URL Render assigns to the service:

- `/` — React dashboard
- `/api/v1/health` — health check
- `/api/v1/overview` — data readiness and summary
- `/api/v1/stations` — station summaries
- `/api/v1/events?limit=5` — event sample
- `/api/v1/forecasts` — retrospective forecast evaluation

Confirm that each of the eight dashboard modules loads. A successful health endpoint alone does not prove the generated dataset files were included in the Docker image.
