# Responsive Layout Verification Report

**Runner:** `tests/test_responsive.py` (Playwright Chromium)  
**Machine-Readable Report:** `tests/responsive_report.json`

## Tested Viewports (12/12)

The Playwright suite verifies zero horizontal overflow (`document.documentElement.scrollWidth <= window.innerWidth`) and zero JavaScript console/page errors across:

- Small Phone: `320 × 568`
- Standard Phone: `360 × 800`
- Modern Phone: `390 × 844`
- Large Phone: `430 × 932`
- Small Tablet: `600 × 960`
- Tablet: `768 × 1024`
- Large Tablet: `1024 × 1366`
- Small Laptop: `1280 × 720`
- Desktop: `1440 × 900`
- Large Desktop: `1920 × 1080`
- Phone Landscape: `844 × 390`
- Tablet Landscape: `1024 × 768`

Run locally with:

```bash
python tests/test_responsive.py
```
