"""Discover arXiv paper metadata and verify missing IDs via Atom and OAI-PMH."""
from .rate_limiter import rate_limiter
from .exceptions import arXivConnectionError, arXivMalformedXMLError, arXivRateLimitError
from .request_policy import CooldownDeferred, retry_after
import re
import time
import xml.etree.ElementTree as ET
import requests
from dataclasses import dataclass, field

API_URL = "https://export.arxiv.org/api/query"
NS = {"atom": "http://www.w3.org/2005/Atom", "arxiv": "http://arxiv.org/schemas/atom"}
BATCH_SIZE = 100

@dataclass
class DiscoveryBatchResult(list):
    """Metadata records with missing and failed ID sets."""
    records_by_id: dict[str, dict] = field(default_factory=dict)
    missing_confirmed: set[str] = field(default_factory=set)
    failed_ids: dict[str, str] = field(default_factory=dict)

    def __init__(self, records: list[dict], missing: set[str], failed: dict[str, str]):
        """Initialize batch results with records indexed by ID, missing IDs, and errors."""
        super().__init__(records)
        self.records_by_id = {rec["id"]: rec for rec in records}
        self.missing_confirmed = missing
        self.failed_ids = failed


def _get_text(elem: ET.Element | None) -> str:
    """Extract text and collapse whitespace."""
    return " ".join(elem.text.split()) if (elem is not None and elem.text) else ""


def _parse_entry(entry: ET.Element) -> dict | None:
    """Parse an Atom entry into paper metadata."""
    raw_url = _get_text(entry.find("atom:id", NS))
    title = _get_text(entry.find("atom:title", NS))
    authors_raw = [
        _get_text(a.find("atom:name", NS))
        for a in entry.findall("atom:author", NS)
        if _get_text(a.find("atom:name", NS))
    ]
    authors_lower = [a.lower() for a in authors_raw]

    # API errors must not be marked as missing IDs.
    if "api/errors" in raw_url or (title == "Error" and any ("arxiv api core" in a for a in authors_lower)):
        message = _get_text(entry.find("atom:summary", NS)) or raw_url or title
        raise ValueError(f"arXiv API error entry: {message}")

    match = re.search(
        r"(\d{4}\.\d{4,5}|[A-Za-z][A-Za-z0-9.-]*(?:\.[A-Za-z]{2})?/\d{7})(?:v(\d+))?",
        raw_url,
    )
    if not match:
        return None

    base_id = match.group(1)
    if not match.group(2) or int(match.group(2)) < 1:
        raise ValueError(f"arXiv entry has no valid version: {raw_url}")
    max_ver = int(match.group(2))

    published_date = _get_text(entry.find("atom:published", NS)) or None
    update_date = _get_text(entry.find("atom:updated", NS)) or None

    versions: list[dict] = []
    for v in range(1, max_ver + 1):
        if v == 1:
            versions.append({
                "version": "v1",
                "created": published_date,
                "provenance": "atom_published" if published_date else "unknown",
            })
        elif v == max_ver:
            versions.append({
                "version": f"v{v}",
                "created": update_date,
                "provenance": "atom_updated" if update_date else "unknown",
            })
        else:
            versions.append({
                "version": f"v{v}",
                "created": None,
                "provenance": "unknown",
            })

    return {
        "id": base_id,
        "title": title,
        "abstract": _get_text(entry.find("atom:summary", NS)),
        "authors": authors_raw,
        "categories": [
            c.attrib["term"]
            for c in entry.findall("atom:category", NS)
            if "term" in c.attrib
        ],
        "primary_category": getattr(
            entry.find("arxiv:primary_category", NS), "attrib", {}
        ).get("term", ""),
        "published": published_date,
        "updated": update_date,
        "doi": _get_text(entry.find("arxiv:doi", NS)) or None,
        "comment": _get_text(entry.find("arxiv:comment", NS)) or None,
        "journal_ref": _get_text(entry.find("arxiv:journal_ref", NS)) or None,
        "versions": versions,
        "version_timestamp_provenance": "atom_direct",
    }


def confirm_missing_id(paper_id: str, rate_limit_sec: float = 3.0) -> bool:
    """An OAI idDoesNotExist response confirms absence; other failures do not."""
    from .exceptions import arXivConnectionError
    endpoint = "https://oaipmh.arxiv.org/oai"
    rate_limiter.wait("arxiv", interval=max(3.0, rate_limit_sec))
    try:
        try:
            response = requests.get(endpoint, params={"verb": "GetRecord", "metadataPrefix": "arXivRaw",
                                                      "identifier": "oai:arXiv.org:"+paper_id},
                                    timeout=20, headers={"User-Agent": "arxiv-harvester/0.2 (ID boundary verification)"})
        finally:
            rate_limiter.mark_completed("arxiv")
        if response.status_code in (429, 503):
            delay = rate_limiter.policy.limited("arxiv", response, floor=15.0)
            raise arXivRateLimitError("OAI boundary verification needs cooldown", retry_after=delay, failed_ids=[paper_id])
        response.raise_for_status()
        root = ET.fromstring(response.text)
        ns = "{http://www.openarchives.org/OAI/2.0/}"
        if root.tag != ns+"OAI-PMH":
            raise ValueError("Expected an OAI-PMH response")
        request = root.find(ns+"request")
        if request is None or request.get("identifier") != "oai:arXiv.org:"+paper_id:
            raise ValueError("OAI response does not match requested ID")
        errors = root.findall(ns+"error")
        if len(errors) == 1 and errors[0].get("code") == "idDoesNotExist":
            rate_limiter.policy.succeeded("arxiv")
            return True
        identifier = root.find(".//"+ns+"header/"+ns+"identifier")
        if not errors and identifier is not None and identifier.text == "oai:arXiv.org:"+paper_id:
            rate_limiter.policy.succeeded("arxiv")
            return False
        raise ValueError("OAI did not establish existence or absence")
    except arXivRateLimitError:
        raise
    except Exception as error:
        raise arXivConnectionError("Could not verify ID existence: "+str(error), endpoint=endpoint, timeout=20.0,
                                    failed_ids=[paper_id]) from error


def discover_metadata_batch(
    arxiv_ids: list[str], rate_limit_sec: float = 3.0, max_retries: int = 3
) -> DiscoveryBatchResult:
    """Fetch metadata in batches with retries and rate limiting."""
    headers = {
        "User-Agent": "arxiv-harvester/1.0 (Course Project; mailto:24120282@student.hcmus.edu.vn)"
    }
    all_records: list[dict] = []
    missing_confirmed: set[str] = set()
    failed_ids: dict[str, str] = {}

    for i in range(0, len(arxiv_ids), BATCH_SIZE):
        chunk = arxiv_ids[i : i + BATCH_SIZE]
        params = {"id_list": ",".join(chunk), "max_results": len(chunk)}

        resp_text: str | None = None
        last_exc: Exception | None = None

        for attempt in range(max_retries):
            try:
                rate_limiter.wait("arxiv", interval=max(3.0, rate_limit_sec))
            except CooldownDeferred as error:
                raise arXivRateLimitError(str(error), retry_after=error.retry_after, failed_ids=chunk) from error
            try:
                try:
                    resp = requests.get(
                        API_URL, params=params, headers=headers, timeout=20.0
                    )
                finally:
                    rate_limiter.mark_completed("arxiv")

                if resp.status_code == 429:
                    delay = rate_limiter.policy.limited("arxiv", resp, floor=15.0)
                    raise arXivRateLimitError("arXiv HTTP 429; checkpoint được giữ", retry_after=delay, failed_ids=chunk)
                if resp.status_code == 503:
                    sleep_time = rate_limiter.policy.limited("arxiv", resp, floor=15.0)
                    if attempt == max_retries - 1:
                        last_exc = arXivRateLimitError(
                            f"HTTP {resp.status_code} after {attempt + 1} attempts for {chunk[0]}..{chunk[-1]}. Retry after {sleep_time}s",
                            status_code=resp.status_code,
                            retry_after=sleep_time,
                            failed_ids=chunk,
                        )
                        break

                    time.sleep(sleep_time)
                    continue

                resp.raise_for_status()
                rate_limiter.policy.succeeded("arxiv")
                resp_text = resp.text
                break

            except arXivRateLimitError:
                raise
            except Exception as exc:
                last_exc = exc
                if attempt < max_retries - 1:
                    time.sleep((attempt + 1) * 3.0)

        # Retries exhausted.
        if resp_text is None:
            for cid in chunk:
                failed_ids[cid] = repr(last_exc)
            if isinstance(last_exc, arXivRateLimitError):
                raise last_exc
            raise arXivConnectionError(
                f"No response for chunk {chunk[0]}..{chunk[-1]} after {max_retries} attempts: {last_exc}",
                timeout=20.0,
                endpoint=API_URL,
                failed_ids=chunk,
            ) from last_exc

        try:
            root = ET.fromstring(resp_text)
        except ET.ParseError as exc:
            for cid in chunk:
                failed_ids[cid] = f"Malformed XML: {exc}"
            raise arXivMalformedXMLError(
                f"XML không hợp lệ cho lô {chunk[0]}..{chunk[-1]}: {exc}",
                endpoint=API_URL,
                failed_ids=chunk,
            ) from exc

        if root.tag != f"{{{NS['atom']}}}feed":
            raise arXivMalformedXMLError(
                "Expected an arXiv Atom feed", endpoint=API_URL, failed_ids=chunk
            )
        chunk_found: set[str] = set()
        try:
            for entry in root.findall("atom:entry", NS):
                rec = _parse_entry(entry)
                if rec and rec["id"] in chunk:
                    all_records.append(rec)
                    chunk_found.add(rec["id"])
        except ValueError as exc:
            raise arXivMalformedXMLError(
                str(exc), endpoint=API_URL, failed_ids=chunk
            ) from exc

        for cid in chunk:
            if cid not in chunk_found:
                failed_ids[cid] = "ID absent from feed; existence not confirmed"

    return DiscoveryBatchResult(all_records, missing_confirmed, failed_ids)


if __name__ == "__main__":
    import json

    test_ids = [
        "2412.18848",
        "2412.18849",
        "2501.00001",
        "9999.99999",
    ]

    print(f"Discovering metadata for {len(test_ids)} IDs")
    start_time = time.time()

    data = discover_metadata_batch(test_ids, rate_limit_sec=3.0)

    elapsed = time.time() - start_time
    print(f"Completed in {elapsed:.2f}s. Records retrieved: {len(data)}/{len(test_ids)}")

    if data:
        print("\nSample record")
    sample = data[0]
    print(f"ID: {sample['id']}")
    print(f"Title: {sample['title']}")
    print(f"Authors (list[str]): {sample['authors']}")
    print(f"Primary category: {sample['primary_category']}")
    print(f"Versions count: {len(sample['versions'])}")
    for ver in sample["versions"]:
            print(f"  - {ver['version']}: {ver['created']}")

    print("\nJSON output")
    print(json.dumps(sample, indent=2, ensure_ascii=False))
