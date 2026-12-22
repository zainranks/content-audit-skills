"""Save one page as JSON (title, meta, h1, h2, h3, links, body HTML, text).

Usage: extract_page.py <url or .html file> --out page.json [--container "div.entry-content"] [--url URL]
"""
import argparse
import html
import json
import re
import sys
import urllib.parse
import urllib.request
from html.parser import HTMLParser
from pathlib import Path

DEFAULT_CONTAINERS = ("div.entry-content", "div.post-content", "div.term-description",
                      "div.elementor-widget-theme-post-content", "article", "main")
BROAD_CONTAINERS = ("article", "main")    # usually hold dates, related posts and menus too
VOID = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "source", "track", "wbr"}
SKIP_TEXT = re.compile(r"<(script|style|noscript|svg)\b.*?</\1>", re.S | re.I)
TIMEOUT_SECONDS = 40
MIN_WORDS = 50
USER_AGENT = "Mozilla/5.0 (compatible; content-audit)"


def text_of(fragment):
    clean = re.sub(r"<[^>]+>", " ", SKIP_TEXT.sub(" ", fragment))
    return re.sub(r"\s+", " ", html.unescape(clean)).strip()


class Finder(HTMLParser):
    """Finds the source slice of every element matching tag, tag.class, .class or #id."""

    def __init__(self, source, selector):
        super().__init__(convert_charrefs=False)
        match = re.fullmatch(r"([\w-]+)?(?:([.#])([\w-]+))?", selector)
        if not match or not selector:
            raise ValueError(f"container '{selector}': use tag, tag.class, .class or #id")
        self.tag, self.kind, self.name = match.groups()
        self.source, self.found = source, []
        self.open_tag, self.open_at, self.depth = None, None, 0
        self.line_starts = [0]
        for line in source.split("\n"):
            self.line_starts.append(self.line_starts[-1] + len(line) + 1)
        self.feed(source)

    def source_offset(self):
        line, column = self.getpos()
        return self.line_starts[line - 1] + column

    def matches(self, tag, attrs):
        values = dict(attrs)
        if self.tag and tag != self.tag:
            return False
        if self.kind == "#":
            return values.get("id") == self.name
        return self.kind is None or self.name in (values.get("class") or "").split()

    def handle_starttag(self, tag, attrs):
        if tag in VOID:
            return
        if self.open_at is not None:
            self.depth += tag == self.open_tag
        elif self.matches(tag, attrs):
            self.open_tag, self.depth = tag, 1
            self.open_at = self.source_offset() + len(self.get_starttag_text())

    def handle_startendtag(self, tag, attrs):
        return

    def handle_endtag(self, tag):
        if self.open_at is None or tag != self.open_tag:
            return
        self.depth -= 1
        if self.depth == 0:
            self.found.append(self.source[self.open_at:self.source_offset()])
            self.open_at = None


def tag_texts(name, source):
    return [t for t in (text_of(x) for x in re.findall(rf"<{name}\b[^>]*>(.*?)</{name}>", source, re.S | re.I)) if t]


def meta_value(source, attribute):
    for tag in re.findall(r"<meta\b[^>]*>", source, re.I):
        if re.search(rf"(?:name|property)=[\"']{attribute}[\"']", tag, re.I):
            match = re.search(r"content=(?:\"([^\"]*)\"|'([^']*)')", tag, re.I | re.S)
            return html.unescape(match.group(1) or match.group(2) or "").strip() if match else ""
    return ""


def encode_url(url):
    parts = urllib.parse.urlsplit(url)
    return urllib.parse.urlunsplit((parts.scheme, parts.netloc, urllib.parse.quote(parts.path, safe="/%"),
                                    urllib.parse.quote(parts.query, safe="=&%"), ""))


def fetch(url):
    request = urllib.request.Request(encode_url(url), headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(request, timeout=TIMEOUT_SECONDS) as response:
        charset = response.headers.get_content_charset() or "utf-8"
        return response.read().decode(charset, errors="replace"), response.geturl()


def body_html(source, containers):
    """Containers named by the user are all required and joined; defaults are tried one by one."""
    if containers:
        blocks = {c: "\n".join(Finder(source, c).found).strip() for c in containers}
        missing = [c for c, block in blocks.items() if not block]
        if missing:
            raise ValueError(f"container not found or empty: {', '.join(missing)}")
        return "\n".join(blocks.values()), " + ".join(blocks)
    for selector in DEFAULT_CONTAINERS:
        blocks = Finder(source, selector).found
        if blocks:
            return "\n".join(b.strip() for b in blocks), selector
    raise ValueError("no content container found: pass --container")


def extract(source, url, containers):
    body, used = body_html(source.replace("\r\n", "\n").replace("\r", "\n"), containers)
    visible = SKIP_TEXT.sub(" ", body)
    title, h1 = ((tag_texts(name, source) or [""])[0] for name in ("title", "h1"))
    return {"url": url, "title": title, "meta": meta_value(source, "description"),
            "modified": meta_value(source, "article:modified_time"), "h1": h1,
            "h2": tag_texts("h2", visible), "h3": tag_texts("h3", visible),
            "links": [html.unescape(a or b) for a, b in
                      re.findall(r"<a\b[^>]*?\bhref=(?:\"([^\"]*)\"|'([^']*)')", visible, re.I)],
            "container": used, "html": body, "content": text_of(body)}


def load(args):
    if re.match(r"https?://", args.source):
        source, final_url = fetch(args.source)
        same = [urllib.parse.unquote(u).split("#")[0].rstrip("/") for u in (final_url, args.source)]
        if same[0] != same[1]:
            print(f"WARNING: redirected to {final_url}", file=sys.stderr)
        return source, args.source
    if not args.url:
        raise ValueError("a local file needs --url")
    return Path(args.source).read_text(encoding="utf-8"), args.url


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source")
    parser.add_argument("--out", required=True)
    parser.add_argument("--container", action="append", default=[], help="repeat to join several blocks")
    parser.add_argument("--url", help="page URL when the source is a local file")
    args = parser.parse_args(argv)
    try:
        page = extract(*load(args), args.container)
        Path(args.out).parent.mkdir(parents=True, exist_ok=True)
        Path(args.out).write_text(json.dumps(page, ensure_ascii=False, indent=1), encoding="utf-8")
    except (ValueError, OSError) as error:
        print(f"ERROR: {error}", file=sys.stderr)
        return 2
    words = len(page["content"].split())
    note = " | very little text: wrong container or a JavaScript-rendered page?" if words < MIN_WORDS else ""
    if page["container"] in BROAD_CONTAINERS:
        note += " | broad container: open the page, find the article's own block and pass --container"
    print(f"{args.out}: {words} words, {len(page['h2'])} H2, container {page['container']}{note}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
