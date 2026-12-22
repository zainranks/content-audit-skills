"""HTML safety: find active content, and reduce a page to plain formatting for the review file."""
import collections
import html
import re
import urllib.parse
from html.parser import HTMLParser

ACTIVE_TAGS = {"script", "iframe", "object", "embed", "svg", "math", "form", "base", "meta", "link", "style", "template"}
URL_ATTRS = {"href", "src", "action", "formaction", "data", "poster", "xlink:href", "srcdoc"}
SAFE_SCHEMES = {"", "http", "https", "mailto", "tel"}
DROP_WITH_TEXT = {"script", "style", "noscript", "iframe", "object", "svg", "math", "template"}
KEEP_TAGS = {"p", "h1", "h2", "h3", "h4", "h5", "h6", "ul", "ol", "li", "table", "thead", "tbody", "tfoot", "tr", "td",
             "th", "caption", "blockquote", "div", "section", "span", "strong", "b", "em", "i", "u", "sup", "sub", "a",
             "br", "hr", "img", "figure", "figcaption", "ins", "del", "code", "pre"}
KEEP_ATTRS = {"a": {"href"}, "img": {"src", "alt"}, "td": {"colspan", "rowspan"}, "th": {"colspan", "rowspan"}}
VOID = {"br", "hr", "img"}
INVISIBLE = re.compile(r"[\x00-\x20\x7f-\x9f]")     # browsers ignore these inside "java\nscript:"


def safe_url(value):
    try:
        return urllib.parse.urlsplit(INVISIBLE.sub("", value or "")).scheme.lower() in SAFE_SCHEMES
    except ValueError:
        return False


class ActiveContent(HTMLParser):
    """Counts everything in the markup that can run or load code."""

    def __init__(self, source):
        super().__init__()
        self.found, self.in_script = collections.Counter(), False
        self.feed(source)
        self.close()

    def handle_starttag(self, tag, attrs):
        self.in_script = tag == "script"
        if tag in ACTIVE_TAGS:
            self.found[self.get_starttag_text()] += 1
        for name, value in attrs:
            if name.startswith("on") or name == "srcdoc" or (name in URL_ATTRS and not safe_url(value)):
                self.found[f'{name}="{value}"'] += 1

    def handle_endtag(self, tag):
        self.in_script = False

    def handle_data(self, data):
        if self.in_script and data.strip():
            self.found[data.strip()] += 1


def new_active_content(before, after):
    """Active content in `after` that `before` did not have."""
    return list(ActiveContent(after).found - ActiveContent(before).found)


class Sanitizer(HTMLParser):
    """Rebuilds the markup from an allowlist; whatever is not listed is dropped."""

    def __init__(self, source):
        super().__init__()
        self.out, self.skipping = [], []
        self.feed(source)
        self.close()

    def handle_starttag(self, tag, attrs):
        if tag in DROP_WITH_TEXT:
            self.skipping.append(tag)
        if self.skipping or tag not in KEEP_TAGS:
            return
        kept = "".join(f' {n}="{html.escape(v or "")}"' for n, v in attrs
                       if n in KEEP_ATTRS.get(tag, ()) and (n not in URL_ATTRS or safe_url(v)))
        self.out.append(f"<{tag}{kept}>")

    def handle_startendtag(self, tag, attrs):
        if tag in DROP_WITH_TEXT:
            return
        self.handle_starttag(tag, attrs)

    def handle_endtag(self, tag):
        if self.skipping:
            if tag == self.skipping[-1]:
                self.skipping.pop()
        elif tag in KEEP_TAGS and tag not in VOID:
            self.out.append(f"</{tag}>")

    def handle_data(self, data):
        if not self.skipping:
            self.out.append(html.escape(data, quote=False))


def sanitize(source):
    return "".join(Sanitizer(source).out)
