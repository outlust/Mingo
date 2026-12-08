import difflib
import html
import re

from mingo.engines.llm import LocalLLM

PROMPTS = {
    "correggi": (
        "Sei un correttore di bozze italiano. Correggi SOLO errori di ortografia, grammatica, punteggiatura "
        "e accenti. Non cambiare il significato, lo stile o le parole giuste. Non aggiungere commenti, "
        "spiegazioni o virgolette: rispondi solo con il testo corretto."
    ),
    "formale": (
        "Riscrivi il testo in italiano corretto e con un tono cortese e professionale, adatto a una mail di lavoro. "
        "Mantieni tutte le informazioni, non inventarne di nuove. Rispondi solo con il testo riscritto."
    ),
    "semplifica": (
        "Riscrivi il testo in italiano semplice e chiaro, con frasi brevi. Mantieni tutte le informazioni, "
        "non inventarne di nuove. Rispondi solo con il testo riscritto."
    ),
    "riassumi": (
        "Riassumi il testo in italiano in massimo 5 punti brevi, iniziando ogni punto con «- ». "
        "Usa solo le informazioni presenti nel testo: non aggiungere niente che non ci sia scritto, nemmeno se lo sai."
    ),
    "chiarisci": (
        "Leggi il testo come lo leggerebbe un collega. Trova le frasi che potrebbero essere fraintese "
        "(ambigue, poco chiare, con un tono che può sembrare brusco, date o numeri confusi). "
        "Per ognuna scrivi una riga così: - «frase» → perché può essere fraintesa → come scriverla meglio. "
        "Se il testo è già chiaro rispondi solo: Il testo è chiaro."
    ),
}

MODE_LABELS = {
    "correggi": "Corretto", "formale": "Più formale", "semplifica": "Più semplice",
    "riassumi": "Riassunto", "chiarisci": "Possibili fraintendimenti",
}


def _chunks(text: str, size: int = 2500) -> list[str]:
    parts, current = [], ""
    for para in re.split(r"(\n\s*\n)", text):
        if len(current) + len(para) > size and current:
            parts.append(current)
            current = ""
        current += para
    if current:
        parts.append(current)
    return parts


def rewrite(llm: LocalLLM, text: str, mode: str) -> str:
    system = PROMPTS[mode] + " /no_think"
    if mode == "riassumi":  # 3 sentences got 5 points, one made up (seen on the real PC): fewer points than sentences
        sentences = len(re.findall(r"[.!?](?:\s|$)", text.strip() + " "))
        system = system.replace("massimo 5 punti", f"massimo {max(1, min(5, (sentences + 1) // 2))} punti")
    if mode in ("riassumi", "chiarisci"):
        return llm.chat(system, text[:9000], max_tokens=700)
    out = []
    for chunk in _chunks(text):
        lead = chunk[: len(chunk) - len(chunk.lstrip())]
        tail = chunk[len(chunk.rstrip()):]
        fixed = llm.chat(system, chunk.strip(), max_tokens=max(256, len(chunk) // 2))
        out.append(lead + fixed.strip().strip("«»\"") + tail)
    return "".join(out)


def changed_words(before: str, after: str) -> int:
    """How many words differ between two versions of a text."""
    a, b = re.findall(r"\w+|[^\w\s]", before), re.findall(r"\w+|[^\w\s]", after)
    return sum(max(i2 - i1, j2 - j1) for op, i1, i2, j1, j2
               in difflib.SequenceMatcher(None, a, b, autojunk=False).get_opcodes() if op != "equal")


def diff_html(before: str, after: str) -> str:
    a, b = re.findall(r"\s+|\w+|[^\w\s]", before), re.findall(r"\s+|\w+|[^\w\s]", after)
    out = []
    for op, i1, i2, j1, j2 in difflib.SequenceMatcher(None, a, b, autojunk=False).get_opcodes():
        if op == "equal":
            out.append(html.escape("".join(a[i1:i2])))
        if op in ("delete", "replace"):
            out.append(f"<del>{html.escape(''.join(a[i1:i2]))}</del>")
        if op in ("insert", "replace"):
            out.append(f"<ins>{html.escape(''.join(b[j1:j2]))}</ins>")
    return "".join(out).replace("\n", "<br>")
