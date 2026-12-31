import html
import re
import urllib.request
import webbrowser
from html.parser import HTMLParser
from urllib.parse import parse_qs, quote_plus, urlparse

MAX_BYTES = 3 * 1024 * 1024
HEADERS = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Mingo/0.1", "Accept-Language": "it-IT,it;q=0.9,en;q=0.5"}

URL_RE = re.compile(
    r"(https?://[^\s<>\"']+|www\.[^\s<>\"']+|\b(?:[a-z0-9-]+\.)+(?:it|com|net|org|eu|info|io|me|ly|co|de|fr|es|uk|xyz|top|zip|mov|click|app|shop|online|site|store)\b[^\s<>\"']*)",
    re.I,
)


def find_url(text: str) -> str | None:
    """The web address in a request («controlla www.poste.it, è sicuro?» -> «www.poste.it»), or None."""
    m = URL_RE.search(text)
    return m.group(0).rstrip(".,;)") if m else None


# the search engine of each browser: Mingo searches the way your own browser does
ENGINES = {
    "google": ("Google", "https://www.google.com/search?q={q}&hl=it"),
    "brave": ("Brave Search", "https://search.brave.com/search?q={q}"),
    "bing": ("Bing", "https://www.bing.com/search?q={q}&setlang=it"),
    "duckduckgo": ("DuckDuckGo", "https://duckduckgo.com/?q={q}&kl=it-it"),
    "ecosia": ("Ecosia", "https://www.ecosia.org/search?q={q}"),
}
# not Edge → Bing: the search opens in Edge if it is your browser, but on Google (Bing only if you choose it)
BROWSER_ENGINES = (("brave", "brave"), ("duckduckgo", "duckduckgo"), ("ecosia", "ecosia"))


def default_browser_id() -> str:
    """The browser Windows opens links with ("BraveHTML", "ChromeHTML", "MSEdgeHTM"...); "" elsewhere."""
    try:
        import winreg

        key = r"Software\Microsoft\Windows\Shell\Associations\UrlAssociations\https\UserChoice"
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, key) as k:
            return str(winreg.QueryValueEx(k, "ProgId")[0])
    except (ImportError, OSError):
        return ""


def engine_for(choice: str = "auto", browser_id: str | None = None) -> str:
    """The engine to use: the one you chose, else the one of your default browser (Brave -> Brave Search),
    else Google. The page always opens in your default browser (open_in_browser)."""
    if choice in ENGINES:
        return choice
    bid = (default_browser_id() if browser_id is None else browser_id).lower()
    return next((engine for name, engine in BROWSER_ENGINES if name in bid), "google")


def search_url(query: str, engine: str = "google") -> str:
    return ENGINES.get(engine, ENGINES["google"])[1].format(q=quote_plus(query))


def normalize_url(url: str) -> str:
    url = url.strip().strip("<>\"'")
    if not re.match(r"^https?://", url, re.I):
        url = "https://" + url
    return url


def open_in_browser(url: str) -> None:
    webbrowser.open(url, new=2)


class _TextExtractor(HTMLParser):
    SKIP = {"script", "style", "noscript", "nav", "footer", "header", "svg", "form", "aside", "button"}
    BLOCK = {"p", "div", "br", "li", "h1", "h2", "h3", "h4", "tr", "section", "article"}

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []
        self.title = ""
        self._skip = 0
        self._in_title = False

    def handle_starttag(self, tag, attrs):
        if tag in self.SKIP:
            self._skip += 1
        elif tag == "title":
            self._in_title = True
        elif tag in self.BLOCK:
            self.parts.append("\n")

    def handle_endtag(self, tag):
        if tag in self.SKIP and self._skip:
            self._skip -= 1
        elif tag == "title":
            self._in_title = False

    def handle_data(self, data):
        if self._in_title:
            self.title += data
        elif not self._skip:
            self.parts.append(data)


def network_problem(exc: BaseException) -> str | None:
    """What to tell the person when a page or a service on the internet did not answer, in plain words (not
    «<urlopen error [SSL: CERTIFICATE_VERIFY_FAILED]…>»). None when the error is not about the network."""
    import socket
    import ssl
    import urllib.error

    reason = getattr(exc, "reason", None)
    if isinstance(exc, urllib.error.HTTPError):
        if exc.code in (401, 403, 451):
            return "Questo sito non lascia leggere le sue pagine a programmi come me. Aprilo nel browser e leggilo da lì."
        if exc.code == 404:
            return "Questa pagina non esiste (il sito risponde «pagina non trovata»). Controlla l'indirizzo."
        return f"Il sito ha risposto con un errore ({exc.code}). Riprova tra un po'."
    if isinstance(exc, ssl.SSLError) or isinstance(reason, ssl.SSLError):
        return ("Non riesco a verificare il certificato di sicurezza di questo sito, quindi non lo apro io. "
                "Se ti serve, aprilo nel browser: lì vedi se è sicuro.")
    if isinstance(exc, (TimeoutError, socket.timeout)) or isinstance(reason, (TimeoutError, socket.timeout)):
        return "Il sito non risponde: internet è lento o il sito è fermo. Riprova tra un po'."
    if isinstance(exc, (urllib.error.URLError, ConnectionError, socket.gaierror)):
        return ("Non riesco a collegarmi a internet o al sito. Controlla che il Wi-Fi sia acceso; se non va, "
                "dimmi «non va internet».")
    return None


def fetch_text(url: str) -> tuple[str, str]:
    req = urllib.request.Request(url, headers=HEADERS)
    with urllib.request.urlopen(req, timeout=20) as resp:
        ctype = resp.headers.get("Content-Type", "")
        if "html" not in ctype and "text" not in ctype:
            raise ValueError("Questa pagina non è un testo che posso leggere.")
        raw = resp.read(MAX_BYTES)
        charset = resp.headers.get_content_charset() or "utf-8"
    parser = _TextExtractor()
    parser.feed(raw.decode(charset, errors="replace"))
    text = re.sub(r"[ \t\r\f\v]+", " ", "".join(parser.parts))
    lines = [l.strip() for l in text.split("\n")]
    text = "\n".join(l for l in lines if len(l) > 30)
    return parser.title.strip(), text


# A search read the way a browser without JavaScript reads it: no key, nothing to sign up for. Google shows no results
# without JavaScript; DuckDuckGo's light page first, its other page when the first refuses (after many searches in a
# minute it answers with a check for robots instead of the results)
SEARCH_PAGES = ("https://lite.duckduckgo.com/lite/?q={q}&kl=it-it", "https://html.duckduckgo.com/html/?q={q}&kl=it-it")


def search(query: str, limit: int = 8) -> list[dict]:
    """The first results of a search on the internet, as {"title", "url", "text"}, ads left out; [] when no page gave
    any. When no page answered at all the network error is raised: network_problem() says it in plain words."""
    error = None
    for page in SEARCH_PAGES:
        try:
            req = urllib.request.Request(page.format(q=quote_plus(query)), headers=HEADERS)
            with urllib.request.urlopen(req, timeout=6) as resp:
                found = search_results(resp.read(MAX_BYTES).decode(resp.headers.get_content_charset() or "utf-8", "replace"))
        except OSError as exc:  # no internet, too slow: the other page may still answer
            error = exc
            continue
        if found:
            return found[:limit]
    if error:
        raise error
    return []


def search_results(page: str) -> list[dict]:
    """The results on a page of DuckDuckGo, the light one or the other, without the ads."""
    page = re.sub(r"<tr class=[\"']result-sponsored[\"']>.*?</tr>", "", page, flags=re.S)  # the light page's ads
    page = "".join(part for part in re.split(r"(?=<div class=\"result results_links)", page) if "result--ad" not in part[:200])
    links = list(re.finditer(r"<a\s([^>]*class=[\"'](?:result-link|result__a)[\"'][^>]*)>(.*?)</a>", page, re.S))
    found = []
    for i, link in enumerate(links):
        href = re.search(r"href=[\"']([^\"']+)", link.group(1))
        after = page[link.end():links[i + 1].start() if i + 1 < len(links) else len(page)]
        text = re.search(r"class=[\"'](?:result-snippet|result__snippet)[\"'][^>]*>(.*?)</(?:td|a)>", after, re.S)
        url = html.unescape(href.group(1)) if href else ""
        if "uddg=" in url:  # DuckDuckGo's link that leads to the page
            url = parse_qs(urlparse(url).query).get("uddg", [""])[0]
        if url.startswith("http") and "duckduckgo.com" not in urlparse(url).netloc and text:
            found.append({"title": _plain(link.group(2)), "url": url, "text": _plain(text.group(1))})
    return found


def _plain(fragment: str) -> str:
    return " ".join(html.unescape(re.sub(r"<[^>]+>", "", fragment)).split())
