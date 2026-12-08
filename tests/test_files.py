

def test_the_copies_of_a_program_are_not_doubles(tmp_path):
    # «Togli 189 copie» would have taken Mingo's own AI engine: Mingo/bin has the same .dll as Mingo/build/bin
    from mingo.tools import files
    for app in ("app", "copia app"):
        (tmp_path / app / "dati").mkdir(parents=True)
        (tmp_path / app / "motore.dll").write_bytes(b"d" * 4096)
        (tmp_path / app / "dati" / "modello.bin").write_bytes(b"m" * 4096)
    (tmp_path / "setup.exe").write_bytes(b"x" * 10)  # an installer at the top: Download is not a program
    (tmp_path / "foto.jpg").write_bytes(b"f" * 4096)
    (tmp_path / "foto (1).jpg").write_bytes(b"f" * 4096)
    groups = files.find_duplicates([tmp_path])
    assert [[d["name"] for d in g] for g in groups] == [["foto.jpg", "foto (1).jpg"]]
