# Security and privacy

## Public snapshots

The website and release contain public store metadata and daily measurements. They exclude local databases, device paths, private notes, favorites and scan logs.

Your browser stores notes, collections, favorites and theme preferences locally. Clearing browser data or moving a downloaded file may make them unavailable. Avoid storing sensitive information in notes. CSV exports include collection names but omit personal notes. Review exports before sharing them.

Images load from Apple and Google servers. External links take you to the respective store or research website.

## Running the scanner

The scanner restricts requests and redirects to approved HTTPS hosts and limits response sizes and image dimensions. The dashboard embeds data as JSON and uses a content security policy to restrict executable scripts.

Run the scanner as a regular user and keep Python and its dependencies updated. For a shareable export, use `python src/daily.py --publish --share` after a scan. Inspect the file before publishing. Keep local databases, logs, CSV files, environment files and executables out of version control.

## Reporting a security issue

Use GitHub private vulnerability reporting when available. Do not post sensitive details, credentials, personal data, databases or full logs in public issues.
