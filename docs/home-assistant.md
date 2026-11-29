# Sonoff DIY (local) para Home Assistant

Integração personalizada que controla Sonoff em **modo DIY** (MINI, MINIR2, MINIR3) pela rede local, sem eWeLink e sem nuvem.

## O que ela oferece

| Entidade | Tipo | Função |
|---|---|---|
| `switch.sonoff_<id>` | Interruptor | Liga e desliga o relé |
| Estado ao voltar a energia | Seleção (configuração) | `on`, `off` ou `stay` (último estado) |
| Intensidade do sinal | Sensor (diagnóstico) | Sinal Wi-Fi em dBm |

- **Descoberta automática:** o Home Assistant encontra o Sonoff na rede (mDNS `_ewelink._tcp`) e oferece adicioná-lo.
- **IP que muda:** se o roteador der outro IP ao aparelho, a descoberta corrige a configuração sozinha, **depois de confirmar que o aparelho no novo IP responde com o mesmo ID**. Um aparelho falso que anuncie o ID de outro não consegue sequestrar a configuração.
- **Firmware 3.7.6+:** aceita o ID do aparelho, que esses firmwares exigem.
- Aparelhos em modo eWeLink (criptografados) são ignorados. Para eles, use a integração SonoffLAN.

## Modelos testados

- **SONOFF MINIR2 com firmware 3.5.0 e 3.8.0**, testados com aparelhos reais no Home Assistant 2026.11.0 (28/11/2026).
- MINIR3: suportado pelo protocolo de 4 canais, testado só com aparelho simulado.
- Detalhes, incluindo os modelos não atendidos: [Modelos e firmwares compatíveis](../README.md#modelos-e-firmwares-compatíveis).

## Comando de voz (Alexa e Google)

Veja [o módulo Matter](../matter/README.md): uma ponte Matter local expõe os interruptores aos dois assistentes.

## Requisitos

- Home Assistant 2025.2 ou mais recente.
- Sonoff já em modo DIY e na mesma rede do Home Assistant. O script `sonoff.py` ou o Sonoff DIY Studio (`frontend/`) fazem essa preparação.

## Instalação pelo HACS (repositório personalizado)

1. No Home Assistant: **HACS → ⋮ → Repositórios personalizados**.
2. Cole `https://github.com/neviim/ha-sonoff-diy`, escolha o tipo **Integração** e clique em **Adicionar**.
3. Procure "Sonoff DIY (local)" no HACS, clique em **Baixar** e **reinicie o Home Assistant**.

### Por que o repositório tem este formato

O HACS só reconhece uma integração se a **raiz do repositório** tiver:

| Item | Neste projeto |
|---|---|
| `hacs.json` | Nome, versão mínima do Home Assistant (2025.2.0) e `render_readme` (mostra o `README.md` da raiz no HACS) |
| `custom_components/<domínio>/` com uma única integração | `custom_components/sonoff_diy/` |
| `manifest.json` com `domain`, `name`, `version`, `documentation`, `issue_tracker` e `codeowners` | Preenchido para `neviim/ha-sonoff-diy` |

Uma subpasta (por exemplo `projeto/ha-sonoff-diy/custom_components/`) **não funciona**. O HACS copia só `custom_components/sonoff_diy/` para o Home Assistant; o script, o Studio e os testes ficam no repositório sem atrapalhar.

### Ao publicar no GitHub

- Repositório **público** (o HACS não instala repositórios privados).
- Preencha a **descrição** e os **tópicos** do repositório (ex.: `home-assistant`, `hacs`, `sonoff`, `hacs-integration`) e deixe **Issues** ativado: a validação do HACS confere esses itens.
- Crie uma **release** (ex.: `v1.0.0`, igual ao `version` do `manifest.json`). O HACS mostra as versões pelas releases e avisa quando há atualização. A cada versão nova, aumente o `version` e crie outra release.
- O fluxo `.github/workflows/validar.yml` roda a validação oficial do HACS e o `hassfest` a cada envio. A validação inclui a verificação de marca (`brands`), que aceita o ícone da própria integração (`custom_components/sonoff_diy/brand/`): todos os 10 itens do HACS passam.

## Instalação manual

Copie `custom_components/sonoff_diy/` para `/config/custom_components/sonoff_diy/` no Home Assistant e reinicie.

## Ícone

O ícone fica em `custom_components/sonoff_diy/brand/` (`icon.png` 256×256 e `icon@2x.png` 512×512, PNG com fundo transparente). Desde o Home Assistant 2026.3.0, integrações personalizadas trazem o próprio ícone nessa pasta; em versões anteriores aparece o ícone genérico. O repositório `home-assistant/brands` **não aceita mais** ícones de integrações personalizadas (a pasta `custom_integrations` de lá é legada), então não há envio a fazer: o ícone vai junto com cada release. Para a loja (Marketplace), o site de marcas lê o ícone direto da última release do repositório ([anúncio](https://contributors.home-assistant.io/blog/2026/02/24/brands-proxy-api/)). O desenho original está em `docs/marca/icone.svg`.

O desenho mostra um módulo de rack com o botão de energia aceso, o sinal Wi-Fi local, o LED de online e a trilha on/off do relé, os mesmos elementos do Sonoff DIY Studio.

## Configuração

- **Pelo Sonoff DIY Studio:** na página **Home Assistant** do Studio, informe o endereço do Home Assistant e um token de acesso de longa duração (perfil → Segurança, usuário administrador). Depois use **Adicionar todos** ou o botão de cada aparelho. O Studio faz o mesmo que o formulário abaixo, com IP, porta e ID já preenchidos.

- **Automática:** em **Configurações → Dispositivos e serviços**, o Sonoff aparece como "Descoberto". Clique em **Configurar**.
- **Manual:** em **Adicionar integração → Sonoff DIY (local)**, informe o IP, a porta (8081) e, se o firmware exigir, o ID do aparelho (10 caracteres).

## Desenvolvimento

Na raiz do projeto:

```
uv venv --python 3.14 .venv-ha
uv pip install --python .venv-ha/bin/python -r requirements-ha-test.txt
.venv-ha/bin/python -m pytest -c tests_ha/pytest.ini --rootdir . tests_ha
```

Ou `scripts/testar.sh`, que roda também os testes do script e do Studio.

Os testes sobem um Home Assistant em memória com um Sonoff simulado: fluxo manual, descoberta, troca de IP, controle do MINIR2 e do MINIR3, e aparelho fora do ar.

Protocolo oficial: https://help.sonoff.tech/docs/DIY-MODE-API-PROTOCOL
