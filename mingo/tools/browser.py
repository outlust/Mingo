import re
import urllib.request
import webbrowser
from html.parser import HTMLParser
from urllib.parse import quote_plus

MAX_BYTES = 3 * 1024 * 1024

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
    req = urllib.request.Request(url, headers={
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Mingo/0.1",
        "Accept-Language": "it-IT,it;q=0.9,en;q=0.5",
    })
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
