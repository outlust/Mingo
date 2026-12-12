import json
import os
import re
import time
import zipfile
from pathlib import Path

import pytest

from mingo.core.assistant import Assistant
from mingo.core.config import user_folders
from mingo.core.memory import Memory
from mingo.packages.files import organize, recon, user_style
from mingo.tools.textract import extract_text


def _old(path: Path, content: bytes = b"x" * 100, days: float = 1) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(content)
    past = time.time() - days * 86400
    os.utime(path, (past, past))
    return path


def _pdf_with_text(text: str) -> bytes:
    """Smallest valid PDF with one line of text (no external tools)."""
    stream = f"BT /F1 12 Tf 72 720 Td ({text}) Tj ET".encode()
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >>",
        b"<< /Length " + str(len(stream)).encode() + b" >>\nstream\n" + stream + b"\nendstream",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]
    out, offsets = b"%PDF-1.4\n", []
    for i, obj in enumerate(objects, 1):
        offsets.append(len(out))
        out += f"{i} 0 obj\n".encode() + obj + b"\nendobj\n"
    xref = len(out)
    out += f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n".encode()
    out += b"".join(f"{o:010d} 00000 n \n".encode() for o in offsets)
    out += f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode()
    return out


def _docx_with_text(text: str) -> bytes:
    import io

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("word/document.xml", f"<w:document><w:body><w:p><w:r><w:t>{text}</w:t></w:r></w:p></w:body></w:document>")
    return buf.getvalue()


@pytest.mark.parametrize("name,topic", [
    ("bolletta_enel_agosto.pdf", "Bollette"),
    ("Estratto Conto Intesa Sanpaolo 2026.pdf", "Banca e pagamenti"),
    ("CV_Mario_Rossi.docx", "Lavoro"),
    ("referto analisi del sangue.pdf", "Salute"),
    ("carta d'identità fronte.jpg", "Documenti personali"),
    ("biglietto trenitalia roma.pdf", "Viaggi"),
    ("scontrino_garanzia_frigo.jpg", "Acquisti e garanzie"),
    ("bollo-auto-2026.pdf", "Auto e trasporti"),
])
def test_topics_from_file_names(name, topic):
    assert organize.topic_by_keywords(Path(name).stem)[0] == topic


def test_unrelated_names_are_not_guessed():
    assert organize.topic_by_keywords("Tim Burton intervista")[0] is None
    assert organize.topic_by_keywords("documento senza nome 3")[0] is None


def test_text_is_read_from_pdf_and_docx(tmp_path):
    pdf = tmp_path / "scan001.pdf"
    pdf.write_bytes(_pdf_with_text("Enel Energia bolletta luce kWh consumati"))
    assert "bolletta" in extract_text(pdf).lower()
    docx = tmp_path / "doc1.docx"
    docx.write_bytes(_docx_with_text("Referto della visita medica"))
    assert "Referto" in extract_text(docx)


def test_plan_by_topic_end_to_end():
    downloads = user_folders()["Download"]
    docs = user_folders()["Documenti"]
    _old(downloads / "bolletta_enel_agosto.pdf")
    _old(downloads / "scan0042.pdf", _pdf_with_text("Estratto conto corrente IBAN bonifico"))
    _old(downloads / "IMG_20240512.jpg")
    _old(downloads / "Screenshot 2026-10-24.png")
    _old(downloads / "film.mp4")
    _old(downloads / "documento misterioso.pdf", _pdf_with_text("Lorem ipsum dolor sit amet"))
    _old(downloads / "setup_chrome.exe")
    (downloads / "appena_scaricato_bolletta.pdf").write_bytes(b"x")

    plan = organize.plan_by_topic(downloads)
    dest = {i["name"]: Path(i["dest"]) for i in plan["items"]}
    assert dest["bolletta_enel_agosto.pdf"] == docs / "Bollette"
    assert dest["scan0042.pdf"] == docs / "Banca e pagamenti"
    assert dest["IMG_20240512.jpg"].parent == user_folders()["Immagini"]
    assert dest["Screenshot 2026-10-24.png"] == user_folders()["Immagini"] / "Screenshots"  # Windows' own folder
    assert dest["film.mp4"] == user_folders()["Video"]
    assert plan["left"] == ["documento misterioso.pdf"]
    assert plan["installers"] == 1
    assert "appena_scaricato_bolletta.pdf" not in dest
    rows = organize.summarize(plan)
    assert rows[0]["count"] >= 1 and "›" in rows[0]["dest"]


def test_ai_is_used_only_when_unsure():
    downloads = user_folders()["Download"]
    _old(downloads / "bolletta_a2a.pdf")
    _old(downloads / "documento 7.pdf", _pdf_with_text("Gentile cliente le confermiamo la prenotazione del tavolo"))
    calls = []

    class FakeLLM:
        def chat(self, system, user, **kw):
            calls.append(user)
            return json.dumps({"categoria": "Viaggi"})

    plan = organize.plan_by_topic(downloads, llm=FakeLLM())
    assert len(calls) == 1 and "documento 7.pdf" in calls[0]
    how = {i["name"]: i["how"] for i in plan["items"]}
    assert how == {"bolletta_a2a.pdf": "nome", "documento 7.pdf": "IA"}


def test_remembered_place_wins(tmp_path):
    downloads = user_folders()["Download"]
    _old(downloads / "bolletta_iren.pdf")
    memory = Memory()
    destination = tmp_path / "casa" / "Bollette"
    memory.remember_place("bollette", destination)
    plan = organize.plan_by_topic(downloads, memory=memory)
    assert Path(plan["items"][0]["dest"]) == destination


def test_only_a_place_with_the_same_name_wins(tmp_path):
    memory = Memory()
    memory.remember_place("documenti dell'auto", tmp_path / "Auto")
    memory.remember_place("foto della casa al mare", tmp_path / "Mare")
    assert organize.topic_destination("Documenti personali", memory) == user_folders()["Documenti"] / "Documenti personali"
    assert organize.topic_destination("Casa", memory) == user_folders()["Documenti"] / "Casa"
    memory.remember_place("casa", tmp_path / "Casa")
    assert organize.topic_destination("Casa", memory) == tmp_path / "Casa"


def test_organize_command_and_undo():
    downloads = user_folders()["Download"]
    _old(downloads / "bolletta_enel.pdf")
    assistant = Assistant()
    reply = assistant.handler("organize")("Download")
    assert "Bollette" in reply["blocks"][0]["items"][0]["title"]
    plan_id = reply["blocks"][-1]["buttons"][0]["args"]["plan"]
    done = assistant.act("organize_apply", {"plan": plan_id})
    assert (user_folders()["Documenti"] / "Bollette" / "bolletta_enel.pdf").exists()
    undo = next(b for blk in done["blocks"] for b in blk.get("buttons", []) if b["action"] == "undo")
    assistant.act("undo", undo["args"])
    assert (downloads / "bolletta_enel.pdf").exists()


def test_quick_button_tidies_downloads_desktop_and_documents_with_one_undo():
    folders = user_folders()
    downloads, desktop, docs = folders["Download"], folders["Desktop"], folders["Documenti"]
    _old(downloads / "bolletta_enel.pdf")
    _old(desktop / "estratto conto marzo.pdf")
    _old(desktop / "Mingo.lnk")
    _old(docs / "referto visita.pdf")
    (docs / "Lavoro").mkdir()
    _old(docs / "Lavoro" / "bolletta_vecchia.pdf")  # sub-folders the user made are left alone
    assistant = Assistant()
    task = next(t for t in assistant.home()["tasks"] if t["icon"] == "tidy")
    reply = assistant.handle(task["text"])
    for answer in ("Sì, usa le mie cartelle", "Sul desktop, in cartelle per argomento"):  # the first time only
        button = next(b for blk in reply["blocks"] for b in blk.get("buttons", []) if b["label"] == answer)
        reply = assistant.act(button["action"], button["args"])
    assert "«Download», «Desktop» e «Documenti»" in reply["text"]
    plan_id = reply["blocks"][-1]["buttons"][0]["args"]["plan"]

    done = assistant.act("organize_apply", {"plan": plan_id})
    assert "3 file" in done["text"]
    assert (docs / "Bollette" / "bolletta_enel.pdf").exists()
    assert (desktop / "Banca e pagamenti" / "estratto conto marzo.pdf").exists()
    assert (docs / "Salute" / "referto visita.pdf").exists()
    assert (desktop / "Mingo.lnk").exists() and (docs / "Lavoro" / "bolletta_vecchia.pdf").exists()

    undo = next(b for blk in done["blocks"] for b in blk.get("buttons", []) if b["action"] == "undo")
    assistant.act("undo", undo["args"])
    assert (downloads / "bolletta_enel.pdf").exists()
    assert (desktop / "estratto conto marzo.pdf").exists()
    assert (docs / "referto visita.pdf").exists()


def test_files_already_in_their_place_are_not_renamed():
    videos = user_folders()["Video"]
    _old(videos / "film.mp4")
    memory = Memory()
    memory.remember_place("bollette", user_folders()["Download"])
    _old(user_folders()["Download"] / "bolletta_enel.pdf")
    assert organize.plan_by_topic(videos)["items"] == []
    assert organize.plan_by_topic(user_folders()["Download"], memory=memory)["items"] == []


class Brain:
    """The AI, as the tidy-up asks it: the topic of a file; how a folder is kept (folders: name → topic, divided by, the
    one of now); in which of its folders a file goes (places: file name, or (file name, folder name) → answer)."""

    def __init__(self, topic="Scuola e corsi", folders=None, places=None):
        self.topic, self.folders, self.places, self.prompts = topic, folders or {}, places or {}, []

    def chat(self, system, user, **kw):
        self.prompts.append(user)
        if system == recon.RECON_SYSTEM:
            return json.dumps({"cartelle": [dict(zip(("argomento", "divisa_per", "adesso"), self.folders.get(n, ("vari", "", ""))))
                                            for n in re.findall(r"^\d+\. «(.+?)»", user, re.M)]})
        if "divise per" in system:
            file, folder = re.search(r"^File: (.+)$", user, re.M)[1], re.search(r"^Cartella: «(.+?)»", user, re.M)[1]
            return json.dumps({"cartella": self.places.get((file, folder), self.places.get(file, "nessuna"))})
        return json.dumps({"categoria": self.topic})


def test_a_file_goes_down_the_persons_own_folders():
    desk = user_folders()["Desktop"]
    for subject in ("biologia", "matematica"):
        (desk / "scuola" / "1 anno" / subject).mkdir(parents=True)
    _old(desk / "appunti biologia.docx", _docx_with_text("La cellula e il DNA"))
    _old(desk / "tema storia.docx", _docx_with_text("La rivoluzione francese iniziò nel 1789"))
    brain = Brain(folders={"scuola": ("Scuola e corsi", "anno scolastico", "1 anno"),
                           "1 anno": ("Scuola e corsi", "materia", "")}, places={"tema storia.docx": "Storia"})
    memory = Memory()
    plan = organize.plan_by_topic(desk, memory=memory, llm=brain, group_in_place=True)
    year = desk / "scuola" / "1 anno"
    assert {i["name"]: Path(i["dest"]) for i in plan["items"]} == {"appunti biologia.docx": year / "biologia",
                                                                    "tema storia.docx": year / "storia"}
    # what the essay is about; how «scuola» and «1 anno» are kept, once each; which subject: a new folder, in their style
    assert [p.splitlines()[0] for p in brain.prompts] == [  # «appunti biologia»: which year is now, then «biologia»
        "1. «scuola» — dentro: 1 anno — file: nessuno", "Nome file: tema storia.docx",
        "1. «1 anno» — dentro: biologia, matematica — file: nessuno", "Cartella: «1 anno», divisa per materia. Dentro: biologia, matematica."]
    assert memory.folder_orders()[str(desk / "scuola")] == ("Scuola e corsi", "anno scolastico", "1 anno", ("1 anno",))
    again = organize.plan_by_topic(desk, memory=Memory(), llm=brain, group_in_place=True)
    assert again["items"] == plan["items"] and len(brain.prompts) == 4  # understood once: written in Ordine.md


def test_new_things_go_in_the_year_of_now():
    desk = user_folders()["Desktop"]
    for sub in ("1 anno/biologia", "1 anno/matematica", "2 anno"):
        (desk / "scuola" / sub).mkdir(parents=True)
    _old(desk / "appunti biologia.docx", _docx_with_text("La cellula e il DNA"))
    brain = Brain(folders={"scuola": ("Scuola e corsi", "anno scolastico", "2 anno")})
    plan = organize.plan_by_topic(desk, llm=brain, group_in_place=True)
    # «biologia» is in «1 anno», but with «2 anno» there the person is in the second year
    assert [Path(i["dest"]) for i in plan["items"]] == [desk / "scuola" / "2 anno"]


def test_the_folders_are_understood_and_new_ones_made_as_the_person_divides_them():
    docs = user_folders()["Documenti"]
    for sub in ("Lavoro/Clienti/Rossi Srl", "Lavoro/Clienti/Bianchi Spa", "Lavoro/Fatture", "UNI/Primo_anno", "Bills",
                "League of Legends/Replays"):
        (docs / sub).mkdir(parents=True)
    _old(docs / "contratto Verdi.pdf", _pdf_with_text("Accordo con il nuovo cliente Verdi Snc"))
    _old(docs / "orario lezioni.pdf", _pdf_with_text("Orario delle lezioni"))
    _old(docs / "luce marzo.pdf", _pdf_with_text("Enel Energia bolletta luce marzo"))
    _old(docs / "memo.pdf", _pdf_with_text("Riunione di lunedì"))
    topics = {"contratto Verdi.pdf": "Lavoro", "orario lezioni.pdf": "Scuola e corsi", "luce marzo.pdf": "Bollette",
              "memo.pdf": "Lavoro"}

    class Kinds(Brain):
        def chat(self, system, user, **kw):
            if system == organize.AI_SYSTEM:
                self.prompts.append(user)
                return json.dumps({"categoria": topics[re.search(r"^Nome file: (.+)$", user, re.M)[1]]})
            return super().chat(system, user, **kw)

    brain = Kinds(folders={"Lavoro": ("Lavoro", "tipo", ""), "Clienti": ("Lavoro", "cliente", ""),
                           "UNI": ("Scuola e corsi", "anno", "Primo_anno"), "Bills": ("Bollette", "", ""),
                           "League of Legends": ("programma", "", "")},
                  places={("contratto Verdi.pdf", "Lavoro"): "Clienti", ("contratto Verdi.pdf", "Clienti"): "Verdi Snc",
                          "memo.pdf": "nessuna"})
    plan = organize.plan_by_topic(docs, llm=brain, profile=user_style.learn_user_order([docs]))
    places = {i["name"]: Path(i["dest"]) for i in plan["items"]}
    assert places == {"contratto Verdi.pdf": docs / "Lavoro" / "Clienti" / "Verdi Snc",  # a new client, beside the others
                      "orario lezioni.pdf": docs / "UNI" / "Primo_anno",  # «UNI» is for school; its year of now
                      "luce marzo.pdf": docs / "Bills",  # «Bills» is for bills, in English
                      "memo.pdf": docs / "Lavoro"}  # of no kind in particular: in «Lavoro» itself


def test_without_the_ai_a_series_of_school_years_leads_to_the_last():
    docs = user_folders()["Documenti"]
    for sub in ("Università/Primo_anno/Analisi_1", "Università/Secondo_anno/Fisica_2", "Lavoro/Archivio"):
        (docs / sub).mkdir(parents=True)
    _old(docs / "Statistica_appunti.pdf")
    _old(docs / "verbale riunione.pdf")
    plan = organize.plan_by_topic(docs, profile=user_style.learn_user_order([docs]))
    assert {i["name"]: Path(i["dest"]) for i in plan["items"]} == {
        "Statistica_appunti.pdf": docs / "Università" / "Secondo_anno",  # the last year; no folder made without the AI
        "verbale riunione.pdf": docs / "Lavoro"}  # not into «Archivio», the only folder in «Lavoro»
    assert organize._period("Quinta") == ("", 5) and organize._period("2 anno") == ("anno", 2)
    assert organize._period("2023") is None and organize._period("Analisi_1") is None


def test_the_persons_folders_by_name_then_by_what_is_inside():
    docs, downloads = user_folders()["Documenti"], user_folders()["Download"]
    for path in ("Ricette/lasagne.docx", "Ricette/torta di mele.docx", "Medico/referto 2022.pdf", "Medico/referto 2023.pdf",
                 "Manuali/manuale forno.pdf", "Casa/Bollette/bolletta enel gennaio.pdf", "app/main.js", "app/package.json"):
        _old(docs / path)
    for name in ("ricetta tiramisù.docx", "ricetta medica antibiotico.pdf", "bolletta_enel_marzo.pdf",
                 "manuale lavastoviglie.pdf", "referto ecografia.pdf"):
        _old(downloads / name)
    plan = organize.plan_by_topic(downloads)
    assert {i["name"]: Path(i["dest"]) for i in plan["items"]} == {
        "ricetta tiramisù.docx": docs / "Ricette",  # «ricette» is «ricetta»: not the doctor's, as its topic would say
        "ricetta medica antibiotico.pdf": docs / "Medico",  # both names fit: the topic tells them apart
        "bolletta_enel_marzo.pdf": docs / "Casa" / "Bollette",  # inside «Casa», only its first layer, then down
        "manuale lavastoviglie.pdf": docs / "Manuali",
        "referto ecografia.pdf": docs / "Medico",  # what is in it: two «referto …»
    }
    assert {i["how"] for i in plan["items"]} == {"stile utente"}
    (user_folders()["Immagini"] / "Screenshots").mkdir()
    learned = [f.name for f in user_style.learn_user_order().folders]
    assert "app" not in learned and "Screenshots" not in learned  # a program's folder, one Windows makes: not theirs


def test_a_folder_further_down_named_for_the_file():
    docs, downloads = user_folders()["Documenti"], user_folders()["Download"]
    for sub in ("Lavoro/Clienti/Bianchi Spa", "Progetti/2025/Villa Bianchi", "Progetti/2026/Casa Neri", "Casa/Bollette",
                "UNI/Primo_anno/Fisica_1", "Scuola Rodari/Classe 3B", "Scuola Rodari/Classe 4B", "scuola/1 anno/biologia",
                "scuola/2 anno", "Bollette/Luce"):
        (docs / sub).mkdir(parents=True)
    for name in ("certificato medico Luca.pdf", "planimetria Casa Neri rev3.pdf", "Fisica1_cinematica.pdf", "verifica frazioni 4B.docx",
                 "rilievo Villa Rossi.pdf", "offerta Bianchi.docx", "appunti biologia.docx", "orario_secondo_anno.pdf"):
        _old(downloads / name)
    profile = user_style.learn_user_order([docs])
    found = {n: organize._below_by_name(profile, downloads / n, user_style.words(Path(n).stem), None)
             for n in os.listdir(downloads)}
    assert {n: s.path for n, s in found.items() if s} == {
        "planimetria Casa Neri rev3.pdf": docs / "Progetti" / "2026" / "Casa Neri",  # two words, not «Casa»: one
        "Fisica1_cinematica.pdf": docs / "UNI" / "Primo_anno" / "Fisica_1",
        "verifica frazioni 4B.docx": docs / "Scuola Rodari" / "Classe 4B"}
    # not «Luce» for «Luca»; not «Villa Bianchi»: another name; «Bianchi» twice; not the past year; «anno» alone says nothing


def test_two_words_in_the_text_alone_are_left_to_the_ai_when_there_is_one():
    downloads = user_folders()["Download"]
    _old(downloads / "frasi.docx", _docx_with_text("prova: crea un file chiamato appunti, poi chiedi il riassunto della lezione"))
    assert organize.plan_by_topic(downloads)["items"][0]["label"] == "Scuola e corsi"  # no AI: the words, as before
    brain = Brain(topic=organize.UNSURE)
    plan = organize.plan_by_topic(downloads, llm=brain)
    assert plan["left"] == ["frasi.docx"] and len(brain.prompts) == 1


def test_the_first_tidy_asks_how_and_then_remembers():
    from mingo.core.config import Settings

    docs, desk = user_folders()["Documenti"], user_folders()["Desktop"]
    _old(docs / "Luce e gas" / "bolletta gennaio.pdf")
    _old(docs / "Luce e gas" / "bolletta febbraio.pdf")
    _old(desk / "bolletta acqua.pdf")
    _old(desk / "biglietto treno.pdf")
    (docs / "Giochi" / "Salvataggi").mkdir(parents=True)  # a game's folder, learned before «Luce e gas»
    (docs / "Luce e gas" / "Vecchie").mkdir()
    a = Assistant()

    def press(answer, label):
        button = next(b for blk in answer["blocks"] for b in blk.get("buttons", []) if b["label"] == label)
        return a.act(button["action"], button["args"])

    def plan_of(answer):
        pid = next(b for blk in answer["blocks"] for b in blk.get("buttons", []) if b["action"] == "organize_apply")
        return {i["name"]: Path(i["dest"]) for i in a.plans[pid["args"]["plan"]]["items"]}

    asked = a.handler("organize")("Desktop")
    assert "«Luce e gas»" in asked["text"] and "solo la prima volta" in asked["text"]
    assert "«Luce e gas › Vecchie»" in asked["text"]  # the example from the person's folders, not the game's
    answer = press(press(asked, "Sì, usa le mie cartelle"), "In Documenti")
    assert plan_of(answer) == {"bolletta acqua.pdf": docs / "Luce e gas", "biglietto treno.pdf": docs / "Viaggi"}
    assert Settings.load().tidy_style == {"my_folders": True, "desktop": "documents"}
    assert plan_of(a.handler("organize")("Desktop"))  # asked once: now the plan at once

    asked = press(answer, "Cambia come ordino")
    answer = press(press(asked, "No, fai cartelle nuove per argomento"), "Sul desktop, in cartelle per argomento")
    assert plan_of(answer) == {"bolletta acqua.pdf": desk / "Bollette", "biglietto treno.pdf": desk / "Viaggi"}


def test_the_ai_is_asked_once_for_a_document_and_never_for_a_note():
    downloads = user_folders()["Download"]
    for ext, body in ((".docx", _docx_with_text("La rivoluzione francese iniziò nel 1789")),
                      (".pdf", _pdf_with_text("La rivoluzione francese inizio nel 1789")), (".txt", b"La rivoluzione francese")):
        _old(downloads / f"tema storia{ext}", body)
    _old(downloads / "lista spesa.txt", "latte, pane, uova, mele".encode())
    _old(downloads / "frasi.md", ("prove per Mingo: crea un file chiamato appunti, chiedi il riassunto, " * 20).encode())
    brain = Brain()
    plan = organize.plan_by_topic(downloads, llm=brain)
    school = user_folders()["Documenti"] / "Scuola e corsi"
    assert {i["name"]: Path(i["dest"]) for i in plan["items"]} == {
        "tema storia.docx": school, "tema storia.pdf": school, "tema storia.txt": school}  # the same essay, three formats
    assert plan["left"] == ["frasi.md", "lista spesa.txt"]  # notes written by hand stay, long or short, without asking
    assert len(brain.prompts) == 1 and "tema storia.docx" in brain.prompts[0]
    again = organize.plan_by_topic(downloads, llm=brain)  # made again: what the AI said is remembered
    assert again["items"] == plan["items"] and len(brain.prompts) == 1


def test_the_x_beside_a_group_keeps_those_files_where_they_are():
    downloads = user_folders()["Download"]
    _old(downloads / "Bolletta luce Enel.pdf")
    _old(downloads / "biglietto treno Roma.pdf")
    a = Assistant()
    a.settings.tidy_style = {"my_folders": True, "desktop": "here"}
    answer = a.handler("organize")("Download")
    rows = next(blk for blk in answer["blocks"] if blk["type"] == "list")["items"]
    x = next(b for r in rows if r["title"].startswith("Viaggi") for b in r["buttons"])
    assert x["label"] == "×" and x["drop"] and x["hint"] == "Non spostare questi file in Viaggi"
    assert a.act(x["action"], x["args"])["silent"]
    apply = next(b for blk in answer["blocks"] for b in blk.get("buttons", []) if b["action"] == "organize_apply")
    a.act("organize_apply", apply["args"])
    assert (user_folders()["Documenti"] / "Bollette" / "Bolletta luce Enel.pdf").exists()
    assert (downloads / "biglietto treno Roma.pdf").exists()  # «questo no»: it stayed


def test_asked_now_a_file_just_saved_is_tidied_unless_it_is_still_open():
    desk = user_folders()["Desktop"]
    (desk / "bolletta luce enel.pdf").write_bytes(b"x")  # saved a moment ago, closed
    (desk / "bolletta gas eni.pdf").write_bytes(b"x")
    (desk / "~$bolletta gas eni.pdf").write_bytes(b"x")  # Office's lock: still open
    a = Assistant()
    a.settings.tidy_style = {"my_folders": True, "desktop": "here"}
    answer = a.handler("organize")("Desktop")
    assert "«bolletta gas eni.pdf» è ancora aperto" in answer["text"]
    apply = next(b for blk in answer["blocks"] for b in blk.get("buttons", []) if b["action"] == "organize_apply")
    assert [i["name"] for i in a.plans[apply["args"]["plan"]]["items"]] == ["bolletta luce enel.pdf"]
