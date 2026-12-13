#!/usr/bin/env python
"""
Script to fetch citation data and store it in _data/:
- per-paper Google Scholar counts in citations.yml,
- citation totals in total_citations.yml from Google Scholar, Scopus (needs the
  SCOPUS_API_KEY environment variable), and OpenAlex.
ResearchGate has no API, so its totals are updated by hand.
The weekly GitHub Action runs this with --skip-scholar, because Scholar blocks
GitHub's runners; run it locally without the flag to update Scholar too.
"""

import argparse
import os
import sys
import yaml
import time
import random
import requests
from datetime import datetime
from scholarly import scholarly

# Configuration
SCHOLAR_USER_ID = "6L9Kz3AAAAAJ"  # Your Google Scholar ID
SCOPUS_AUTHOR_ID = "57219694054"  # Your Scopus author ID
ORCID_ID = "0000-0002-3017-5704"  # OpenAlex looks the author up by ORCID
# Resolved from this file rather than the working directory, so the script
# works both from the repo root (as the workflow runs it) and from bin/.
DATA_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "_data")
OUTPUT_FILE = os.path.join(DATA_DIR, "citations.yml")
TOTALS_FILE = os.path.join(DATA_DIR, "total_citations.yml")
MAX_RETRIES = 3
REQUEST_TIMEOUT = 30  # seconds, for the Scopus and OpenAlex APIs

# Create data directory if it doesn't exist
os.makedirs(DATA_DIR, exist_ok=True)


def quoted_presenter(dumper, data):
    return dumper.represent_scalar('tag:yaml.org,2002:str', data, style='"')

yaml.add_representer(str, quoted_presenter)


def today():
    now = datetime.now()
    return f"{now.day}-{now:%b-%Y}"  # e.g. 13-Dec-2026, as in total_citations.yml


def h_index(counts):
    ranked = sorted(counts, reverse=True)
    return sum(1 for rank, count in enumerate(ranked, start=1) if count >= rank)


def update_totals(source, values):
    """
    Update one source's block in _data/total_citations.yml. ResearchGate's
    block is maintained by hand, so the values are replaced in place rather
    than re-dumping the YAML, which would lose its layout. Only keys already
    in the block are written. Returns False if nothing could be updated.
    """
    if any(v is None for v in values.values()):
        print(f"Warning: Incomplete {source} totals {values}, leaving them unchanged")
        return False

    with open(TOTALS_FILE, "r") as f:
        lines = f.readlines()

    source_indent = None
    for i, line in enumerate(lines):
        stripped = line.strip()
        if not stripped:
            continue
        indent = len(line) - len(line.lstrip())
        if stripped == f"{source}:":
            source_indent = indent
        elif source_indent is not None:
            if indent <= source_indent:
                break  # reached the next source
            key = stripped.split(":", 1)[0]
            if key in values:
                lines[i] = f"{line[:indent]}{key}: {values[key]}\n"

    if source_indent is None:
        print(f"Warning: No {source} block in {TOTALS_FILE}, totals not updated")
        return False

    with open(TOTALS_FILE, "w") as f:
        f.writelines(lines)
    print(f"{source} totals: {values}")
    return True


def get_scholar_citations():
    """
    Fetch citation data from Google Scholar for all papers by the specified author
    """
    print(f"Fetching citations for Google Scholar ID: {SCHOLAR_USER_ID}")

    # Initialize citation data structure
    citation_data = {
        "metadata": {"last_updated": datetime.now().strftime("%Y-%m-%d %H:%M:%S")},
        "papers": {},  # Initialize as empty dict, not None
    }

    # Try to load existing data first to avoid unnecessary requests
    if os.path.exists(OUTPUT_FILE):
        try:
            with open(OUTPUT_FILE, "r") as f:
                existing_data = yaml.safe_load(f)
                if existing_data and isinstance(existing_data, dict):
                    # Keep existing metadata if available
                    if (
                        "papers" in existing_data
                        and existing_data["papers"] is not None
                    ):
                        citation_data["papers"] = existing_data["papers"]
        except Exception as e:
            print(f"Warning: Could not read existing citation data: {e}")

    # Fetch author data with retries
    author_data = None
    for attempt in range(MAX_RETRIES):
        try:
            author = scholarly.search_author_id(SCHOLAR_USER_ID)
            author_data = scholarly.fill(author)
            break
        except Exception as e:
            wait_time = (2**attempt) + random.uniform(0, 1)  # Exponential backoff
            print(f"Attempt {attempt + 1}/{MAX_RETRIES} failed: {e}")
            if attempt < MAX_RETRIES - 1:
                print(f"Retrying in {wait_time:.1f} seconds...")
                time.sleep(wait_time)
            else:
                print("All retries failed. Leaving existing data unchanged.")
                return None

    if not author_data:
        print("Could not fetch author data")
        return None

    # Process publications
    if "publications" in author_data:
        for pub in author_data["publications"]:
            try:
                # Get publication ID
                pub_id = None
                if "pub_id" in pub and pub["pub_id"]:
                    pub_id = pub["pub_id"]
                elif "author_pub_id" in pub and pub["author_pub_id"]:
                    pub_id = pub["author_pub_id"]

                if not pub_id:
                    print(
                        f"Warning: No ID found for publication: {pub.get('bib', {}).get('title', 'Unknown')}"
                    )
                    continue

                # Get publication metadata
                title = "Unknown Title"
                year = "Unknown Year"
                citations = 0

                if "bib" in pub:
                    if "title" in pub["bib"]:
                        title = pub["bib"]["title"]
                    if "pub_year" in pub["bib"]:
                        year = pub["bib"]["pub_year"]

                if "num_citations" in pub:
                    citations = pub["num_citations"]

                print(f"Found: {title} ({year}) - Citations: {citations}")

                # Store citation data
                citation_data["papers"][pub_id] = {
                    "title": title,
                    "year": year,
                    "citations": citations,
                }

            except Exception as e:
                print(f"Error processing publication: {str(e)}")
    else:
        print("No publications found in author data")

    # Save to YAML file
    try:
        with open(OUTPUT_FILE, "w") as f:
            yaml.dump(citation_data, f, default_flow_style=False, sort_keys=False)
        print(f"Citation data saved to {OUTPUT_FILE}")
    except Exception as e:
        print(f"Error saving citation data: {str(e)}")

    if not update_totals(
        "google_scholar",
        {
            "total_citations": author_data.get("citedby"),
            "h_index": author_data.get("hindex"),
            "i10_index": author_data.get("i10index"),
            "updated": today(),
        },
    ):
        return None

    return citation_data


def update_scopus_totals():
    """
    Elsevier's author-metrics endpoint needs an institutional subscription,
    but the search API works with a personal key: fetch each document's
    citation count and derive the totals from those. Scopus doesn't report
    an i10-index, so none is written.
    """
    api_key = os.environ.get("SCOPUS_API_KEY")
    if not api_key:
        print("Warning: SCOPUS_API_KEY not set, skipping Scopus totals")
        return True

    counts = []
    start = 0
    try:
        while True:
            response = requests.get(
                "https://api.elsevier.com/content/search/scopus",
                params={
                    "query": f"AU-ID({SCOPUS_AUTHOR_ID})",
                    "field": "citedby-count",
                    "count": 25,  # the maximum page size for a personal key
                    "start": start,
                },
                headers={"X-ELS-APIKey": api_key, "Accept": "application/json"},
                timeout=REQUEST_TIMEOUT,
            )
            response.raise_for_status()
            results = response.json()["search-results"]
            entries = results.get("entry", [])
            # An empty result set comes back as a single error entry without a count.
            counts += [int(e["citedby-count"]) for e in entries if "citedby-count" in e]
            start += len(entries)
            if not entries or start >= int(results["opensearch:totalResults"]):
                break
    except Exception as e:
        print(f"Error fetching Scopus data: {e}")
        return False

    print(f"Scopus: {len(counts)} documents")
    return update_totals(
        "scopus",
        {"total_citations": sum(counts), "h_index": h_index(counts), "updated": today()},
    )


def update_openalex_totals():
    try:
        response = requests.get(
            f"https://api.openalex.org/authors/orcid:{ORCID_ID}",
            params={"select": "cited_by_count,summary_stats"},
            timeout=REQUEST_TIMEOUT,
        )
        response.raise_for_status()
        author = response.json()
    except Exception as e:
        print(f"Error fetching OpenAlex data: {e}")
        return False

    stats = author.get("summary_stats") or {}
    return update_totals(
        "openalex",
        {
            "total_citations": author.get("cited_by_count"),
            "h_index": stats.get("h_index"),
            "i10_index": stats.get("i10_index"),
            "updated": today(),
        },
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Update the citation data in _data/.")
    parser.add_argument(
        "--skip-scholar",
        action="store_true",
        help="leave the Google Scholar data unchanged (Scholar blocks GitHub's runners)",
    )
    args = parser.parse_args()

    # Every source is attempted even if an earlier one fails, so one blocked
    # service doesn't hold back the others. Any failure still exits non-zero,
    # so the workflow run shows up as failed instead of passing silently.
    # Scholar goes last: it's the one that can hang, and the totals the
    # others write are already saved if it has to be interrupted.
    results = [update_scopus_totals(), update_openalex_totals()]
    if not args.skip_scholar:
        results.append(get_scholar_citations() is not None)
    if not all(results):
        sys.exit(1)
