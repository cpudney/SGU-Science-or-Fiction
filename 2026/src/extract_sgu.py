#!/usr/bin/env python3
"""Download SGU Science or Fiction show notes into a JSON array.

Dependencies: python -m pip install requests beautifulsoup4
Usage: python extract_sgu.py --start 1069 --end 1116 --output sgu_2026_original.json
"""
import argparse
import json
import re
import sys
import time
from pathlib import Path

import requests
from bs4 import BeautifulSoup
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

BASE = 'https://www.theskepticsguide.org/podcasts/episode-{}'
START = re.compile(r'Science\s+or\s+Fiction\s*\[?\s*Show\s+Answers\s*\]?', re.I)
END = re.compile(r'Skeptical\s+Quote\s+of\s+the\s+Week|\bEVENTS\b', re.I)
ITEM = re.compile(r'\bItem\s*#?\s*(\d+)\s*[:\-]?\s*(Science|Fiction)\b', re.I)
URL = re.compile(r'(?:(?:chrome-extension|https?|ftp)://|www\.)[^\s<>]+', re.I)


def parse(html, episode):
    soup = BeautifulSoup(html, 'html.parser')
    for node in soup(['script', 'style', 'noscript', 'template']):
        node.decompose()
    text = ' '.join(soup.stripped_strings)
    start = START.search(text)
    if not start:
        raise ValueError('Science or Fiction / Show Answers heading not found')
    body = text[start.end():]
    end = END.search(body)
    if end:
        body = body[:end.start()]
    else:
        raise ValueError('End of Science or Fiction section not found')
    matches = list(ITEM.finditer(body))
    items = []
    for idx, m in enumerate(matches):
        raw = body[m.end():matches[idx+1].start() if idx+1 < len(matches) else len(body)]
        question = URL.sub('', raw)
        question = re.sub(r'\s+', ' ', question).strip()
        # Remove standalone punctuation left after removing source links.
        question = re.sub(r'\s+[,;|]\s*$', '', question).strip()
        if not question:
            raise ValueError(f'Empty question for item {m[1]}')
        items.append({'number': int(m[1]), 'question': question, 'answer': m[2].capitalize()})
    if not items:
        raise ValueError('No labelled items found')
    return {'episode': episode, 'items': items}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--start', type=int, default=1069)
    parser.add_argument('--end', type=int, default=1116)
    parser.add_argument('--output', type=Path, default=Path('sgu_2026_original.json'))
    parser.add_argument('--delay', type=float, default=0.75)
    args = parser.parse_args()
    if args.end < args.start or args.delay < 0:
        parser.error('Invalid episode range or delay')
    session = requests.Session()
    session.headers['User-Agent'] = 'SGU-show-notes-personal-archive/1.0'
    session.mount('https://', HTTPAdapter(max_retries=Retry(total=3, backoff_factor=1, status_forcelist=[429, 500, 502, 503, 504], allowed_methods=['GET'])))
    records, errors = [], []
    for ep in range(args.start, args.end+1):
        try:
            response = session.get(BASE.format(ep), timeout=30)
            response.raise_for_status()
            record = parse(response.content, ep)
            records.append(record)
            nums = [i['number'] for i in record['items']]
            answers = [i['answer'] for i in record['items']]
            if nums != [1, 2, 3] or answers.count('Science') != 2:
                print(f'Anomaly {ep}: numbers={nums}, answers={answers}', file=sys.stderr)
        except (requests.RequestException, ValueError) as exc:
            errors.append(ep)
            print(f'ERROR {ep}: {exc}', file=sys.stderr)
        if ep != args.end:
            time.sleep(args.delay)
    args.output.write_text(json.dumps(records, ensure_ascii=False, indent=4)+'\n', encoding='utf-8')
    print(f'Wrote {len(records)} episodes to {args.output}')
    if errors:
        print(f'Missing episodes: {errors}', file=sys.stderr)
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(main())
