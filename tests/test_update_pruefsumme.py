"""Updater von EPS-Connector und Datenblatt-Converter: nur Downloads aus dem eigenen Repository, mit SHA-256-Prüfung."""
import hashlib
import io

import pytest

from eps_converter import updates as C
from eps_produktsuche import aktualisierung as P


class _Antwort(io.BytesIO):
    headers = {}

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


@pytest.mark.parametrize("M", [C, P])
def test_fremde_assets_werden_ignoriert(M):
    assert M._merken({"browser_download_url": "https://evil.example/x.exe", "digest": "sha256:00"}) == ""
    assert M._merken({"browser_download_url": "https://github.com/anderer/repo/releases/download/v1/x.exe"}) == ""
    url = M.DOWNLOAD_PREFIX + "v9/x.exe"
    assert M._merken({"browser_download_url": url, "digest": "sha256:ABC"}) == url and M._PRUEFSUMMEN[url] == "abc"


@pytest.mark.parametrize("M", [C, P])
def test_herunterladen_prueft_herkunft_und_pruefsumme(M, tmp_path, monkeypatch):
    inhalt = b"neue Version" * 1000
    monkeypatch.setattr(M, "_anfrage", lambda url, timeout: _Antwort(inhalt))
    with pytest.raises(IOError):
        M.herunterladen("https://evil.example/x.exe", tmp_path / "a.exe")
    assert not (tmp_path / "a.exe").exists()

    gut = M.DOWNLOAD_PREFIX + "v9/gut.exe"
    M._merken({"browser_download_url": gut, "digest": "sha256:" + hashlib.sha256(inhalt).hexdigest()})
    assert M.herunterladen(gut, tmp_path / "gut.exe").read_bytes() == inhalt

    falsch = M.DOWNLOAD_PREFIX + "v9/falsch.exe"
    M._merken({"browser_download_url": falsch, "digest": "sha256:" + "0" * 64})
    with pytest.raises(IOError, match="Prüfsumme"):
        M.herunterladen(falsch, tmp_path / "falsch.exe")
    assert not (tmp_path / "falsch.exe").exists() and not (tmp_path / "falsch.part").exists()


def test_connector_liste_merkt_pruefsumme():
    url = P.DOWNLOAD_PREFIX + "produktsuche-v99.0.0/EPS-Produktsuche.exe"
    rel = [{"tag_name": "produktsuche-v99.0.0", "assets": [{"name": P.ASSET, "browser_download_url": url,
                                                             "digest": "sha256:" + "a" * 64}]},
           {"tag_name": "produktsuche-v99.5.0", "assets": [{"name": P.ASSET,
                                                             "browser_download_url": "https://evil.example/x.exe"}]}]
    assert P.neueste(releases=rel, ordner=False) == ("99.0.0", url) and P._PRUEFSUMMEN[url] == "a" * 64
