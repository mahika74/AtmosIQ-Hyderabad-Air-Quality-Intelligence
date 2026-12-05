# Phase 2 — OpenCity HTTP 403 handling

## Confirmed issue

The user's Windows run received HTTP 403 from:

- the OpenCity CKAN `package_show` metadata endpoint;
- all four 2017–2023 direct CSV URLs hosted on `newdata.opencity.in`;
- all four 2024–2025 direct CSV URLs hosted on `data.opencity.in`.

A local Python change cannot grant permission denied by the remote host. Repeating the same request, changing user-agent headers, rotating IPs, or using a proxy would not be an appropriate engineering fix.

## Current design

- The eight source-linked records are bundled in `data/opencity_sources.json`.
- The Phase 2 runner loads that catalogue locally and makes no OpenCity network requests.
- It does not download or overwrite raw files.
- `OPEN_OPENCITY_RESOURCE_PAGES.bat` opens the normal resource pages in a browser. Use the site's normal Download controls where available.
- Files saved under `data/raw/opencity/` are audited in place. Source bytes are not changed.
- If no files are present, the runner generates a successful `awaiting_authorized_source_files` report and exits with code 0. This is a data-intake state, not an audit-complete state.

## Source-format caution

The OpenCity catalogue lists both the historical and newer pilot resources as AQI data. The ECIL Kapra resource preview exposes hour-of-day fields (`00:00:00` through `23:00:00`) rather than a conventional timestamp column. The auditor detects this pivoted-hourly shape but does not reconstruct timestamps or infer whether its values are AQI or pollutant concentrations. Do not use those values as PM2.5 concentration targets unless the actual CSV and its data dictionary confirm that interpretation.

## Why OpenAQ is not the fallback

OpenAQ's current Terms of Use require registered/authorized methods for programmatic download and restrict using its hosted API to develop products/services that substantially duplicate or directly compete with OpenAQ's core offerings. Since AtmosIQ includes monitoring dashboards and station analytics, this release deliberately does not use the hosted OpenAQ API as an automatic alternative. See <https://docs.openaq.org/about/terms>.

## User action

Try the resource pages using a normal browser. If the pages or downloads are also denied with 403, request access or data delivery through an authorized CPCB/OpenCity channel. The project must not attempt to bypass the restriction. Once authorized CSVs are available, place them unchanged in `data/raw/opencity/` and rerun the quick script.
