import io
import stat
import zipfile

import pytest

pytest.importorskip("flask")
from web import app as server


def archive(entries, compression=zipfile.ZIP_STORED):
    stream = io.BytesIO()
    with zipfile.ZipFile(stream, "w", compression) as output:
        for name, content in entries:
            output.writestr(name, content)
    stream.seek(0)
    return stream


def upload(stream):
    return server.app.test_client().post(
        "/api/batch", data={"zip": (stream, "source.zip")}
    )


@pytest.mark.parametrize(
    "name",
    [
        "../outside",
        "..\\escape",
        "C:/outside",
        "/absolute",
        "s/../x",
        "x:stream",
        "NUL",
        "a/.. /x",
    ],
)
def test_zip_traversal(name):
    assert upload(archive([(name, b"x")])).status_code == 400


def test_zip_symlink_and_limits():
    link = zipfile.ZipInfo("link")
    link.create_system = 3
    link.external_attr = (stat.S_IFLNK | 0o777) << 16
    assert upload(archive([(link, "target")])).status_code == 400
    assert (
        upload(archive([(str(index), "x") for index in range(501)])).status_code == 400
    )
    assert upload(archive([("large", b"x" * (2 * 1024**2 + 1))])).status_code == 400
    assert (
        upload(archive([("ratio", b"x" * 50000)], zipfile.ZIP_DEFLATED)).status_code
        == 400
    )
    full = b"x" * 2 * 1024**2
    assert (
        upload(archive([(str(index), full) for index in range(17)])).status_code == 400
    )
    assert upload(io.BytesIO(b"corrupt")).status_code == 400


def test_zip_preserves_assets_and_bad_source():
    entries = [
        ("nested/data.bin", b"\x00\xff"),
        ("main.py", b"print(2)"),
        ("bad.py", b"if :"),
    ]
    result = upload(archive(entries))
    assert result.status_code == 200
    with zipfile.ZipFile(io.BytesIO(result.data)) as output:
        assert output.read("nested/data.bin") == b"\x00\xff"
        assert output.read("bad.py") == b"if :"
        compile(output.read("main.py"), "main.py", "exec")


def test_local_off_and_existing_directory_untouched(tmp_path, monkeypatch):
    client = server.app.test_client()
    monkeypatch.delenv("DEAI_ALLOW_LOCAL_PATHS", raising=False)
    assert client.post("/api/local").status_code == 403
    monkeypatch.setenv("DEAI_ALLOW_LOCAL_PATHS", "1")
    source = tmp_path / "input.zip"
    source.write_bytes(archive([("data.bin", b"keep")]).getvalue())
    existing = tmp_path / "existing"
    existing.mkdir()
    marker = existing / "important.txt"
    marker.write_bytes(b"original")
    for target in (existing, source, ""):
        assert (
            client.post(
                "/api/local", json={"source": str(source), "target": str(target)}
            ).status_code
            == 400
        )
    assert marker.read_bytes() == b"original"
    target = tmp_path / "new.zip"
    assert (
        client.post(
            "/api/local", json={"source": str(source), "target": str(target)}
        ).status_code
        == 200
    )
    with zipfile.ZipFile(target) as result:
        assert result.read("data.bin") == b"keep"


def test_generic_errors(monkeypatch):
    def fail(*args):
        raise RuntimeError("private stack details")

    monkeypatch.setattr(server, "_humanize_source", fail)
    result = server.app.test_client().post("/api/humanize", json={"source": "print()"})
    assert result.status_code == 500 and b"private" not in result.data
