"""HTML safety: allow plain formatting only, both for new text and for the review file.

Browsers repair broken markup in ways html.parser does not. So nothing here tries to recognise attacks: new markup must
be plain and well formed, and everything else is reported.
"""
import collections
import html
import json
import re
import urllib.parse
from html.parser import HTMLParser

DROP_WITH_TEXT = {"script", "style", "noscript", "iframe", "object", "svg", "math", "template", "textarea", "title",
                  "xmp", "noembed", "noframes", "plaintext"}
KEEP_TAGS = {"p", "h1", "h2", "h3", "h4", "h5", "h6", "ul", "ol", "li", "table", "thead", "tbody", "tfoot", "tr", "td",
             "th", "caption", "blockquote", "div", "section", "span", "strong", "b", "em", "i", "u", "sup", "sub", "a",
             "br", "hr", "img", "figure", "figcaption", "ins", "del", "code", "pre"}
KEEP_ATTRS = {"a": {"href"}, "img": {"src", "alt"}, "td": {"colspan", "rowspan"}, "th": {"colspan", "rowspan"}}
INERT_ATTRS = {"class", "id", "dir", "lang", "title", "style", "width", "height", "align", "rel", "target", "scope",
               "loading", "aria-label"}
VOID = {"br", "hr", "img"}
URL_ATTRS = {"href", "src"}
SAFE_SCHEMES = {"http", "https", "mailto", "tel"}
# new inline styles: property -> allowed value. Colours, spacing and sizes belong to the theme, and could hide or cover text
SAFE_STYLES = {"text-align": "left|right|center|justify|start|end", "direction": "rtl|ltr", "font-weight": "normal|bold|[1-9]00",
               "font-style": "normal|italic", "text-decoration": "none|underline|line-through",
               "vertical-align": "top|middle|bottom|baseline", "border-collapse": "collapse", "width": r"\d{1,2}%|100%"}
# editor blocks that hold static text; others (wp:html, wp:shortcode, wp:latest-posts) run code on the server
BLOCK = re.compile(r"\s*(/?)wp:(paragraph|heading|list|list-item|table|image|quote)(?:\s+(\{.*\}))?\s*", re.S)
BLOCK_ATTRS = {"level", "ordered", "id", "align", "textAlign", "sizeSlug", "linkDestination", "className", "hasFixedLayout"}
# any [text] whose first word has a Latin letter; [1] and Arabic notes are ordinary text
SHORTCODE = re.compile(r"\[/?(?=[^\]\s]*[A-Za-z])[^\]]+\]")
INVISIBLE = re.compile(r"[\x00-\x20\x7f-\x9f]")     # browsers ignore these inside "java\nscript:"
SPACE = r"[ \t\n\r\f]"
PLAIN_TAG = re.compile(
    rf"""<[A-Za-z][A-Za-z0-9]*(?:{SPACE}+[A-Za-z][A-Za-z0-9-]*(?:="[^"<>]*"|='[^'<>]*'|=[^\s"'<>=`]+)?)*{SPACE}*/?>""")


def browser_url(value):
    """The address as a browser reads it."""
    url = INVISIBLE.sub("", value or "").replace("\\", "/")
    return re.sub(r"^(https?):/*", r"\1://", re.sub(r"^/{2,}", "//", url), flags=re.I)


def safe_url(value):
    start = re.split(r"[/?#]", browser_url(value), maxsplit=1)[0]
    return ":" not in start or start.split(":")[0].lower() in SAFE_SCHEMES


def host_of(value):
    try:
        return (urllib.parse.urlsplit(browser_url(value)).hostname or "").lower()
    except ValueError:
        return "(unreadable address)"


def safe_style(value):
    rules = [rule.partition(":") for rule in (value or "").lower().split(";") if rule.strip()]
    return all(re.fullmatch(SAFE_STYLES.get(name.strip(), "(?!)"), setting.strip()) for name, _, setting in rules)


def safe_comment(data):
    """Only the block editor's markers for static text."""
    match = BLOCK.fullmatch(data)
    if not match or "<" in data or ">" in data:
        return False
    try:
        return set(json.loads(match.group(3) or "{}")) <= BLOCK_ATTRS
    except json.JSONDecodeError:
        return False


class Scan(HTMLParser):
    """Collects every address, and everything that is not plain well-formed formatting."""

    def __init__(self, source):
        super().__init__(convert_charrefs=False)
        self.urls = []
        self.found = collections.Counter(SHORTCODE.findall(source))    # shortcodes also run inside attributes
        self.feed(source)
        self.close()

    def handle_starttag(self, tag, attrs):
        self.urls += [(tag, name, value or "") for name, value in attrs if name in URL_ATTRS]
        allowed = INERT_ATTRS | KEEP_ATTRS.get(tag, set())
        plain = tag in KEEP_TAGS and PLAIN_TAG.fullmatch(self.get_starttag_text()) and all(
            name in allowed and (name not in URL_ATTRS or safe_url(value))
            and (name != "style" or safe_style(value)) for name, value in attrs)
        if not plain:
            self.found[self.get_starttag_text()] += 1

    def handle_endtag(self, tag):
        if tag not in KEEP_TAGS:
            self.found[f"</{tag}>"] += 1

    def handle_data(self, data):
        # raw "<" in text is markup the parser gave up on; inside script and style every text is code
        if "<" in data or self.cdata_elem:
            self.found[data.strip()] += 1

    def handle_comment(self, data):
        if not safe_comment(data):
            self.found[f"<!--{data}-->"] += 1

    def handle_decl(self, decl):
        self.found[f"<!{decl}>"] += 1

    def unknown_decl(self, data):
        self.found[f"<![{data}"] += 1

    def handle_pi(self, data):
        self.found[f"<?{data}>"] += 1


def new_unsafe_markup(before, after):
    """Markup in `after` that is not plain formatting and was not in `before`."""
    return list(Scan(after).found - Scan(before).found)


def addresses(source):
    """[(tag, attribute, decoded value)] of every href and src."""
    return Scan(source).urls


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
        if tag not in DROP_WITH_TEXT:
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
