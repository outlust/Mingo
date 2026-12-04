"""Data files without any program: CSV, TSV, JSON and XML into each other.

A table (CSV/TSV) is a list of rows with the same columns; JSON and XML can be any tree. Table → tree gives one
object (or one <riga>) per row; tree → table looks for the list of similar records inside and makes one column per
field (nested fields become «campo.sotto»). JSON ↔ XML keeps the whole tree.
"""
import csv
import io
import json
import re
import xml.etree.ElementTree as ET
from pathlib import Path


class Unreadable(ValueError):
    pass


# ---- reading ----------------------------------------------------------------------------------------------

def read_text(path: Path) -> str:
    data = path.read_bytes()
    for encoding in ("utf-8-sig", "cp1252"):
        try:
            return data.decode(encoding)
        except UnicodeDecodeError:
            continue
    return data.decode("latin-1")


def read_table(path: Path, delimiter: str | None = None) -> tuple[list[str], list[dict]]:
    """(columns, rows) of a CSV: the separator is guessed (Italian Excel writes «;», others «,» or tab)."""
    text = read_text(path)
    if not text.strip():
        return [], []
    if delimiter is None:
        try:
            delimiter = csv.Sniffer().sniff(text[:5000], delimiters=",;\t|").delimiter
        except csv.Error:
            delimiter = ";" if text.count(";") > text.count(",") else ","
    reader = csv.reader(io.StringIO(text), delimiter=delimiter)
    rows = [r for r in reader if any(cell.strip() for cell in r)]
    if not rows:
        return [], []
    header = [h.strip() or f"colonna{i + 1}" for i, h in enumerate(rows[0])]
    seen: dict[str, int] = {}
    for i, h in enumerate(header):  # two columns with the same name would lose one of them
        seen[h] = seen.get(h, 0) + 1
        if seen[h] > 1:
            header[i] = f"{h}_{seen[h]}"
    out = []
    for r in rows[1:]:
        r = r + [""] * (len(header) - len(r))
        out.append({h: r[i] for i, h in enumerate(header)})
    return header, out


def read_json(path: Path):
    try:
        return json.loads(read_text(path))
    except json.JSONDecodeError as exc:
        raise Unreadable(f"il JSON non è valido (riga {exc.lineno})") from exc


def read_xml(path: Path) -> ET.Element:
    try:
        return ET.fromstring(path.read_bytes())
    except ET.ParseError as exc:
        raise Unreadable(f"l'XML non è valido ({exc})") from exc


# ---- trees and tables --------------------------------------------------------------------------------------

def element_to_data(el: ET.Element):
    """An XML element as JSON data: attributes as «@nome», repeated children as lists, text as «#testo»."""
    children = list(el)
    text = (el.text or "").strip()
    if not children and not el.attrib:
        return _number(text)
    out: dict = {f"@{k}": v for k, v in el.attrib.items()}
    for child in children:
        value = element_to_data(child)
        if child.tag in out:
            if not isinstance(out[child.tag], list):
                out[child.tag] = [out[child.tag]]
            out[child.tag].append(value)
        else:
            out[child.tag] = value
    if text:
        out["#testo"] = text
    return out


def _number(text: str):
    """«12» → 12 and «3.5» → 3.5 in JSON; codes with leading zeros («00123») and everything else stay text."""
    if re.fullmatch(r"-?(?:0|[1-9]\d{0,14})", text):
        return int(text)
    if re.fullmatch(r"-?(?:0|[1-9]\d{0,14})\.\d+", text):
        return float(text)
    return text


# A number as a table writes it, Italian or not: 300, -12, 1200,50, 1200.50 (never «00123»: a code, it stays text)
NUMBER = re.compile(r"-?(?:0|[1-9]\d{0,14})(?:[.,]\d+)?")


def _numeric_column(values: list[str]) -> bool:
    """Every value is a number, and reading them cannot change one: «1.200» may be twelve hundred (Italian thousands)
    or one point two, and a column mixing «1,5» and «2.5» has no single rule, so they stay text."""
    filled = [v for v in values if v]
    if not filled or not all(NUMBER.fullmatch(v) for v in filled):
        return False
    if any(re.search(r"\d\.\d{3}$", v) for v in filled):
        return False
    return not (any("," in v for v in filled) and any("." in v for v in filled))


def _as_number(text: str):
    text = text.strip()
    if not text:
        return None
    value = float(text.replace(",", "."))
    return int(value) if re.fullmatch(r"-?\d+", text) else value


def _tag(name: str) -> str:
    """A field name made into a valid XML tag: «Data di nascita» → «Data_di_nascita», «2024» → «_2024»."""
    tag = re.sub(r"[^\w.-]", "_", str(name).strip(), flags=re.UNICODE) or "campo"
    return f"_{tag}" if not re.match(r"[^\W\d]", tag) or tag.lower().startswith("xml") else tag


def data_to_element(tag: str, value) -> ET.Element:
    el = ET.Element(_tag(tag))
    if isinstance(value, dict):
        for k, v in value.items():
            if k.startswith("@") and not isinstance(v, (dict, list)):
                el.set(_tag(k[1:]), "" if v is None else str(v))
            elif k == "#testo":
                el.text = "" if v is None else str(v)
            elif isinstance(v, list):
                for item in v:
                    el.append(data_to_element(k, item))
            else:
                el.append(data_to_element(k, v))
    elif isinstance(value, list):
        for item in value:
            el.append(data_to_element("elemento", item))
    else:
        el.text = "" if value is None else (str(value).lower() if isinstance(value, bool) else str(value))
    return el


def records(data) -> list:
    """The list of records inside some JSON data: the data itself, or the longest list in it."""
    if isinstance(data, list):
        return data
    if isinstance(data, dict):
        lists = [v for v in data.values() if isinstance(v, list)]
        if lists:
            return max(lists, key=len)
        nested = [records(v) for v in data.values() if isinstance(v, dict)]
        nested = [n for n in nested if len(n) > 1]
        if nested:
            return max(nested, key=len)
        return [data]
    return [data]


def flatten(record, prefix: str = "") -> dict:
    if not isinstance(record, dict):
        return {prefix or "valore": record}
    out = {}
    for k, v in record.items():
        key = f"{prefix}.{k}" if prefix else str(k)
        if isinstance(v, dict):
            out.update(flatten(v, key))
        elif isinstance(v, list):
            out[key] = json.dumps(v, ensure_ascii=False) if any(isinstance(x, (dict, list)) for x in v) \
                else ", ".join("" if x is None else str(x) for x in v)
        else:
            out[key] = v
    return out


def table_of(data) -> tuple[list[str], list[dict]]:
    rows = [flatten(r) for r in records(data)]
    columns: list[str] = []
    for r in rows:
        columns += [k for k in r if k not in columns]
    return columns, rows


def xml_records(root: ET.Element) -> list[ET.Element]:
    """The repeated elements of an XML: the children of the root (or of the first level that repeats)."""
    level = root
    for _ in range(4):
        children = list(level)
        if not children:
            return [level]
        tags = {c.tag for c in children}
        if len(tags) == 1 and (len(children) > 1 or len(children[0])):
            return children  # <righe><riga>…</riga></righe>: the rows, even when there is only one
        if len(tags) > 1:
            return [level]  # different fields: this element is one record
        level = children[0]
    return [level]


# ---- writing ------------------------------------------------------------------------------------------------

def write_table(path: Path, columns: list[str], rows: list[dict], delimiter: str) -> None:
    """A CSV that Excel opens right away in Italy: «;» and UTF-8 with BOM (accents stay right)."""
    buf = io.StringIO()
    w = csv.writer(buf, delimiter=delimiter, lineterminator="\r\n")
    w.writerow(columns)
    for r in rows:
        w.writerow(["" if r.get(c) is None else (str(r.get(c)).lower() if isinstance(r.get(c), bool) else r.get(c))
                    for c in columns])
    path.write_bytes(buf.getvalue().encode("utf-8-sig"))


def write_json(path: Path, data) -> None:
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def write_xml(path: Path, root: ET.Element) -> None:
    ET.indent(root)
    path.write_bytes(b'<?xml version="1.0" encoding="UTF-8"?>\n' + ET.tostring(root, encoding="utf-8") + b"\n")


# ---- the conversions -----------------------------------------------------------------------------------------

DELIMITERS = {".csv": ";", ".tsv": "\t"}


def convert(src: Path, dst: Path) -> None:
    a, b = src.suffix.lower(), dst.suffix.lower()
    if a in DELIMITERS:
        columns, rows = read_table(src, "\t" if a == ".tsv" else None)
        if b in DELIMITERS:
            write_table(dst, columns, rows, DELIMITERS[b])
        elif b == ".json":
            numeric = {c for c in columns if _numeric_column([r[c].strip() for r in rows])}
            write_json(dst, [{c: _as_number(r[c]) if c in numeric else r[c] for c in columns} for r in rows])
        elif b == ".xml":
            root = ET.Element("righe")
            for r in rows:
                row = ET.SubElement(root, "riga")
                for c in columns:
                    ET.SubElement(row, _tag(c)).text = str(r[c])
            write_xml(dst, root)
        return
    if a == ".json":
        data = read_json(src)
        if b in DELIMITERS:
            write_table(dst, *table_of(data), DELIMITERS[b])
        elif b == ".xml":
            write_xml(dst, data_to_element("dati", data) if not (isinstance(data, dict) and len(data) == 1)
                      else data_to_element(next(iter(data)), next(iter(data.values()))))
        return
    if a == ".xml":
        root = read_xml(src)
        if b == ".json":
            write_json(dst, {root.tag: element_to_data(root)})
        elif b in DELIMITERS:
            write_table(dst, *table_of([element_to_data(e) for e in xml_records(root)]), DELIMITERS[b])
        return
    raise ValueError(f"{a} → {b}")


PAIRS = {(a, b) for a in (".csv", ".tsv", ".json", ".xml") for b in (".csv", ".tsv", ".json", ".xml") if a != b}
