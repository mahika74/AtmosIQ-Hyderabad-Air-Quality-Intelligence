@echo off
setlocal EnableExtensions
cd /d "%~dp0"
title AtmosIQ - OpenCity Resource Pages
echo Opening the official OpenCity dataset and the eight pilot resource pages in your browser.
echo Use the normal Download controls where access is permitted.
echo If the website returns HTTP 403 in the browser too, request files through an authorized provider channel.
start "" "https://data.opencity.in/dataset/hyderabad-hourly-air-quality-reports"
start "" "https://data.opencity.in/dataset/hyderabad-hourly-air-quality-reports/resource/59c39101-c9de-4a75-90d8-2eac2be2609b"
start "" "https://data.opencity.in/dataset/hyderabad-hourly-air-quality-reports/resource/3099e1db-6f06-4f7a-ac26-b18a9ac09190"
start "" "https://data.opencity.in/dataset/hyderabad-hourly-air-quality-reports/resource/64ae1a4e-3490-46a9-ac6c-ee45365712d3"
start "" "https://data.opencity.in/dataset/hyderabad-hourly-air-quality-reports/resource/5677201c-73e1-497d-bde4-15bb73fc917e"
start "" "https://data.opencity.in/dataset/hyderabad-hourly-air-quality-reports/resource/0dbb78ca-8aba-43f9-b328-2be021693aff"
start "" "https://data.opencity.in/dataset/hyderabad-hourly-air-quality-reports/resource/054a52fa-2552-438e-baab-8d9b22fed81b"
start "" "https://data.opencity.in/dataset/hyderabad-hourly-air-quality-reports/resource/7845cc11-d201-4d2e-abb1-709e17fac038"
start "" "https://data.opencity.in/dataset/hyderabad-hourly-air-quality-reports/resource/aaeed9d4-5769-4641-b94f-cc73bcbcd6a9"
echo.
echo Resource pages opened. Save original CSV or CSV.GZ files unchanged under data\raw\opencity.
pause
