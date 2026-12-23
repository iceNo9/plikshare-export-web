import re
from urllib.parse import parse_qs, urlsplit

FILE_ID_RE = re.compile(r'fi_[A-Za-z0-9_-]+')

def extract_file_ids(raw_text, base_url):
    host = urlsplit(base_url).hostname
    ids, invalid, seen, duplicates = [], [], set(), 0
    for raw in raw_text.splitlines():
        line = raw.strip()
        if not line:
            continue
        candidate = line if FILE_ID_RE.fullmatch(line) else None
        if not candidate and line.lower().startswith(('https://', 'http://')):
            try:
                p = urlsplit(line)
                if p.scheme == 'https' and p.hostname == host and p.port in (None, 443) and not p.username and not p.password:
                    values = parse_qs(p.query).get('fileId', [])
                    if len(values) == 1 and FILE_ID_RE.fullmatch(values[0]):
                        candidate = values[0]
            except (ValueError, TypeError):
                pass
        if not candidate:
            invalid.append(line)
        elif candidate in seen:
            duplicates += 1
        else:
            seen.add(candidate)
            ids.append(candidate)
    return {'file_ids': ids, 'invalid_lines': invalid, 'duplicate_count': duplicates}
