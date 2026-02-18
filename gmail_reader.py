"""
Gmail API connection and Google Alerts email parser.
Reads unread Google Alert digest emails and extracts individual stories.
"""

import base64
import re
from datetime import datetime, timezone
from html.parser import HTMLParser

from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build

SCOPES = ["https://www.googleapis.com/auth/gmail.modify"]


class _AlertHTMLParser(HTMLParser):
    """Minimal HTML parser that extracts text and links from Google Alert emails."""

    def __init__(self):
        super().__init__()
        self._text_parts: list[str] = []
        self._links: list[str] = []
        self._in_a = False
        self._current_href = ""

    def handle_starttag(self, tag, attrs):
        if tag == "a":
            attrs_dict = dict(attrs)
            href = attrs_dict.get("href", "")
            if href and "google.com/url?" in href:
                # Extract the actual URL from Google's redirect
                match = re.search(r"[?&]url=([^&]+)", href)
                if match:
                    from urllib.parse import unquote
                    href = unquote(match.group(1))
            self._current_href = href
            self._in_a = True

    def handle_endtag(self, tag):
        if tag == "a":
            self._in_a = False
            self._current_href = ""

    def handle_data(self, data):
        stripped = data.strip()
        if stripped:
            self._text_parts.append(stripped)
            if self._in_a and self._current_href:
                self._links.append((stripped, self._current_href))


def _authenticate(credentials_file: str, token_file: str):
    """Authenticate with Gmail API, handling token refresh and first-time auth."""
    creds = None
    try:
        creds = Credentials.from_authorized_user_file(token_file, SCOPES)
    except FileNotFoundError:
        pass

    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token:
            creds.refresh(Request())
        else:
            flow = InstalledAppFlow.from_client_secrets_file(credentials_file, SCOPES)
            creds = flow.run_local_server(port=0)
        with open(token_file, "w") as f:
            f.write(creds.to_json())

    return build("gmail", "v1", credentials=creds)


def _get_label_id(service, label_name: str) -> str | None:
    """Find the Gmail label ID for a given label name."""
    results = service.users().labels().list(userId="me").execute()
    for label in results.get("labels", []):
        if label["name"].lower() == label_name.lower():
            return label["id"]
    return None


def _decode_body(payload: dict) -> str:
    """Recursively extract the HTML (or plain text) body from a Gmail message payload."""
    if payload.get("body", {}).get("data"):
        return base64.urlsafe_b64decode(payload["body"]["data"]).decode("utf-8", errors="replace")

    for part in payload.get("parts", []):
        mime = part.get("mimeType", "")
        if mime == "text/html":
            data = part.get("body", {}).get("data", "")
            if data:
                return base64.urlsafe_b64decode(data).decode("utf-8", errors="replace")

    # Fallback: recurse into nested parts
    for part in payload.get("parts", []):
        result = _decode_body(part)
        if result:
            return result

    # Last resort: plain text
    for part in payload.get("parts", []):
        if part.get("mimeType") == "text/plain":
            data = part.get("body", {}).get("data", "")
            if data:
                return base64.urlsafe_b64decode(data).decode("utf-8", errors="replace")

    return ""


def _parse_date_from_headers(headers: list[dict]) -> datetime:
    """Extract the Date header and parse it into a datetime object."""
    date_str = ""
    for h in headers:
        if h["name"].lower() == "date":
            date_str = h["value"]
            break

    if not date_str:
        return datetime.now(timezone.utc)

    # Clean up timezone abbreviations that strptime can't parse
    date_str = re.sub(r"\s*\([A-Z]+\)\s*$", "", date_str).strip()

    formats = [
        "%a, %d %b %Y %H:%M:%S %z",
        "%d %b %Y %H:%M:%S %z",
        "%a, %d %b %Y %H:%M:%S",
    ]
    for fmt in formats:
        try:
            return datetime.strptime(date_str, fmt).replace(tzinfo=timezone.utc)
        except ValueError:
            continue

    return datetime.now(timezone.utc)


def _parse_google_alert_html(html: str, email_date: datetime) -> list[dict]:
    """
    Parse a Google Alert digest email's HTML to extract individual stories.
    Returns a list of dicts with keys: headline, snippet, url, source, date.
    """
    stories = []

    # Google Alerts structure: each story is in a table cell with a link (headline),
    # followed by text (snippet) and source info.
    # Strategy: split by the main story link pattern and extract pieces.

    parser = _AlertHTMLParser()
    parser.feed(html)

    links = parser._links
    full_text = "\n".join(parser._text_parts)

    # Filter to actual story links (skip Google footer links, unsubscribe, etc.)
    story_links = []
    skip_patterns = [
        "support.google.com", "alerts/remove", "alerts/edit",
        "google.com/alerts", "accounts.google.com",
        "/alerts/feedback",
    ]
    skip_texts = ["flag as irrelevant", "see more", "view all"]
    for text, url in links:
        if any(p in url.lower() for p in skip_patterns):
            continue
        if text.strip().lower() in skip_texts:
            continue
        if len(text) > 15:  # Headlines are typically longer than nav text
            story_links.append((text, url))

    # For each story link, try to find a snippet near it in the full text
    text_parts = parser._text_parts
    for headline, url in story_links:
        snippet = ""
        source = ""

        # Find the headline in text_parts and grab the next few parts as snippet
        for i, part in enumerate(text_parts):
            if part == headline:
                # Collect the next 1-3 non-empty parts as snippet/source
                remaining = text_parts[i + 1: i + 5]
                snippet_parts = []
                for r in remaining:
                    # Stop if we hit another headline
                    if any(r == hl for hl, _ in story_links):
                        break
                    snippet_parts.append(r)

                if snippet_parts:
                    # Last short part is often the source name
                    if len(snippet_parts) > 1 and len(snippet_parts[-1]) < 40:
                        source = snippet_parts[-1]
                        snippet = " ".join(snippet_parts[:-1])
                    else:
                        snippet = " ".join(snippet_parts)
                break

        stories.append({
            "headline": headline.strip(),
            "snippet": snippet.strip(),
            "url": url.strip(),
            "source": source.strip() or _extract_domain(url),
            "date": email_date,
        })

    return stories


def _extract_domain(url: str) -> str:
    """Extract a readable domain name from a URL."""
    try:
        from urllib.parse import urlparse
        parsed = urlparse(url)
        domain = parsed.netloc.replace("www.", "")
        return domain
    except Exception:
        return "Unknown"


def fetch_alert_stories(
    credentials_file: str,
    token_file: str,
    label_name: str,
) -> list[dict]:
    """
    Connect to Gmail, read unread Google Alert emails from the specified label,
    parse out individual stories, and return them.
    """
    service = _authenticate(credentials_file, token_file)

    # Build the query
    query = "is:unread from:googlealerts-noreply@google.com"

    label_id = _get_label_id(service, label_name)
    label_ids = [label_id] if label_id else ["INBOX"]

    results = (
        service.users()
        .messages()
        .list(userId="me", labelIds=label_ids, q=query, maxResults=50)
        .execute()
    )

    messages = results.get("messages", [])
    if not messages:
        print(f"No unread Google Alert emails found in '{label_name}'.")
        return []

    print(f"Found {len(messages)} unread Google Alert email(s). Parsing...")

    all_stories = []
    message_ids = []

    for msg_meta in messages:
        msg = (
            service.users()
            .messages()
            .get(userId="me", id=msg_meta["id"], format="full")
            .execute()
        )

        headers = msg.get("payload", {}).get("headers", [])
        email_date = _parse_date_from_headers(headers)
        html_body = _decode_body(msg.get("payload", {}))

        if html_body:
            stories = _parse_google_alert_html(html_body, email_date)
            all_stories.extend(stories)

        message_ids.append(msg_meta["id"])

    # Mark processed emails as read
    if message_ids:
        service.users().messages().batchModify(
            userId="me",
            body={"ids": message_ids, "removeLabelIds": ["UNREAD"]},
        ).execute()
        print(f"Marked {len(message_ids)} email(s) as read.")

    return all_stories
