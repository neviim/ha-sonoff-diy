"""Troca do Wi-Fi do Mac (networksetup), sempre simulada: nenhum comando real é executado."""

import pytest

import sonoff


class FakeMac:
    """Simula networksetup/ipconfig. 'conecta' define em quais redes a entrada funciona."""

    def __init__(self, preferidas, conecta, ip_por_rede, erro_mas_conecta=()):
        self.preferidas, self.conecta, self.ip_por_rede = preferidas, set(conecta), ip_por_rede
        self.erro_mas_conecta = set(erro_mas_conecta)
        self.rede_atual = "ITEAD-1000abcdef"
        self.comandos: list[list[str]] = []

    def run(self, cmd, capture_output=True, timeout=None):
        from types import SimpleNamespace

        self.comandos.append(list(cmd))
        saida, rc = b"", 0
        if cmd[:2] == ["networksetup", "-listallhardwareports"]:
            saida = b"Hardware Port: Wi-Fi\nDevice: en0\n"
        elif cmd[:2] == ["networksetup", "-listpreferredwirelessnetworks"]:
            saida = ("Preferred networks on en0:\n" + "".join(f"\t{r}\n" for r in self.preferidas)).encode()
        elif cmd[:2] == ["networksetup", "-setairportnetwork"]:
            rede = cmd[3]
            if rede in self.conecta or rede in self.erro_mas_conecta:
                self.rede_atual = rede
            if rede not in self.conecta:
                saida = b"Failed to join network " + rede.encode() + b".\nError: -3900"
        elif cmd[:2] == ["networksetup", "-setairportpower"]:
            pass
        elif cmd[:2] == ["ipconfig", "getifaddr"]:
            saida = self.ip_por_rede.get(self.rede_atual, "").encode()
        else:
            raise AssertionError(f"comando inesperado: {cmd}")
        return SimpleNamespace(returncode=rc, stdout=saida, stderr=b"")


@pytest.fixture
def mac(monkeypatch, rapido):
    def criar(**k):
        fake = FakeMac(**k)
        monkeypatch.setattr(sonoff.platform, "system", lambda: "Darwin")
        monkeypatch.setattr(sonoff.subprocess, "run", fake.run)
        return fake

    return criar


PREFERIDAS = ["ITEAD-1000abcdef", "IoT5_Casa", "IoT2_Casa", "Familia"]
IPS = {"ITEAD-1000abcdef": "10.10.7.2", "IoT2_Casa": "192.168.15.177", "Familia": "192.168.0.10"}


def test_restaurar_pula_redes_itead(mac):
    fake = mac(preferidas=PREFERIDAS, conecta={"IoT2_Casa"}, ip_por_rede=IPS)
    assert sonoff.restaurar_wifi_mac(None, {"IoT2_Casa": "segredo"}) is True
    entradas = [c[3] for c in fake.comandos if c[1] == "-setairportnetwork"]
    assert not any(r.startswith("ITEAD-") for r in entradas)


def test_restaurar_sem_senha_conhecida_nunca_volta_para_itead(mac):
    """A rede ITEAD fica no topo das salvas; sem senha conhecida ela seria a primeira tentada."""
    fake = mac(preferidas=PREFERIDAS, conecta={"ITEAD-1000abcdef", "Familia"}, ip_por_rede=IPS)
    assert sonoff.restaurar_wifi_mac(None, {}) is True
    entradas = [c[3] for c in fake.comandos if c[1] == "-setairportnetwork"]
    assert entradas and not any(r.startswith("ITEAD-") for r in entradas), entradas
    assert fake.rede_atual == "Familia"


def test_restaurar_tenta_primeiro_a_rede_com_senha_conhecida(mac):
    fake = mac(preferidas=PREFERIDAS, conecta={"IoT2_Casa"}, ip_por_rede=IPS)
    sonoff.restaurar_wifi_mac(None, {"IoT2_Casa": "segredo"})
    primeira = next(c for c in fake.comandos if c[1] == "-setairportnetwork")
    assert primeira[3:] == ["IoT2_Casa", "segredo"]


def test_restaurar_so_passa_a_senha_para_a_propria_rede(mac):
    fake = mac(preferidas=PREFERIDAS, conecta={"Familia"}, ip_por_rede=IPS)
    sonoff.restaurar_wifi_mac(None, {"IoT2_Casa": "segredo"})
    for c in fake.comandos:
        if c[1] == "-setairportnetwork" and c[3] != "IoT2_Casa":
            assert "segredo" not in c


def test_restaurar_confere_pelo_ip_mesmo_com_mensagem_de_erro(mac):
    """O networksetup às vezes acusa erro e conecta assim mesmo."""
    mac(preferidas=PREFERIDAS, conecta=set(), erro_mas_conecta={"IoT2_Casa"}, ip_por_rede=IPS)
    assert sonoff.restaurar_wifi_mac(None, {"IoT2_Casa": "segredo"}) is True


def test_restaurar_falha_quando_nada_conecta(mac):
    mac(preferidas=PREFERIDAS, conecta=set(), ip_por_rede=IPS)
    assert sonoff.restaurar_wifi_mac(None, {}) is False


def test_entrar_wifi_fora_do_mac_nao_faz_nada(monkeypatch):
    monkeypatch.setattr(sonoff.platform, "system", lambda: "Linux")
    assert sonoff.entrar_wifi_mac("Rede", "x") is False
    assert sonoff.restaurar_wifi_mac(None, {"Rede": "x"}) is False


def test_redes_preferidas(mac):
    mac(preferidas=PREFERIDAS, conecta=set(), ip_por_rede=IPS)
    assert sonoff.redes_preferidas_mac() == PREFERIDAS
