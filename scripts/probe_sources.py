"""Bounded source feasibility audit. Only official APIs and policy documents."""
import hashlib
import json
import time
from datetime import datetime, timezone
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

URLS = [
    'https://gegevensmagazijn.tweedekamer.nl/OData/v4/2.0/$metadata',
    'https://gegevensmagazijn.tweedekamer.nl/OData/v5/$metadata',
    'https://gegevensmagazijn.tweedekamer.nl/OData/v5/Zaak?$top=1&$filter=Soort%20eq%20%27Schriftelijke%20vragen%27&$expand=Document',
    'https://gegevensmagazijn.tweedekamer.nl/robots.txt',
    # data.overheid.nl was probed once during the initial audit. After reading its
    # robots exclusions, further automated requests to that host were disabled.
    # Historical results remain in docs/LIVE_SOURCE_TEST.md; do not rerun catalogue
    # or request HTML collection as a workaround for the current policy conflict.
]

def main():
    folder = Path('data/audit') / datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')
    folder.mkdir(parents=True, exist_ok=True)
    events = []
    for url in URLS:
        event = {'url': url, 'retrieved_at_utc': datetime.now(timezone.utc).isoformat()}
        try:
            with urlopen(Request(url, headers={'User-Agent': 'BZK-EPA-Research-POC/0.1 (bounded academic source audit)'}), timeout=25) as response:
                body = response.read(8_000_001)
                if len(body) > 8_000_000:
                    raise ValueError('response size cap exceeded')
                key = hashlib.sha256(url.encode()).hexdigest()[:12]
                (folder / f'{key}.bin').write_bytes(body)
                event.update(status=response.status, content_type=response.headers.get('Content-Type'), bytes=len(body), cache=f'{key}.bin', sha256=hashlib.sha256(body).hexdigest())
        except HTTPError as exc:
            event.update(status=exc.code, error=type(exc).__name__)
        except (URLError, TimeoutError, ValueError, OSError) as exc:
            event.update(status=None, error=type(exc).__name__, detail=str(exc))
        events.append(event)
        print(json.dumps(event), flush=True)
        time.sleep(1)
    (folder / 'requests.json').write_text(json.dumps(events, indent=2), encoding='utf-8')

if __name__ == '__main__':
    main()
