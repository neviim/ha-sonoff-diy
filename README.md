<p align="center"><img src="docs/marca/icone.png" alt="Sonoff DIY (local)" width="160"></p>

# Sonoff DIY local

Ferramentas para colocar Sonoff **MINI / MINIR2 / MINIR3** no **modo DIY** oficial da SONOFF e controlá-los pela rede local, **sem eWeLink e sem nuvem**. **Testado com o SONOFF MINIR2, firmwares 3.5.0 e 3.8.0** (veja [Modelos e firmwares compatíveis](#modelos-e-firmwares-compatíveis)).

O projeto tem três partes:

- **`sonoff.py`**: script de linha de comando. Configura o Wi-Fi do aparelho (inclusive de forma automática), encontra, controla e mantém um inventário dos Sonoff.
- **`frontend/`**: **Sonoff DIY Studio**, interface web local para configurar e gerenciar os Sonoff pelo navegador, com banco SQLite. Veja [`frontend/README.md`](frontend/README.md).
- **`custom_components/sonoff_diy/`**: integração personalizada **Sonoff DIY (local)** para o **Home Assistant**, instalável pelo **HACS**.

> Última atualização desta documentação: 28/11/2026. Versão do script: 1.0. Versão da integração: 1.0.4.

## Instalar no Home Assistant pelo HACS

1. No Home Assistant: **HACS → ⋮ (canto superior direito) → Repositórios personalizados**.
2. Repositório: `https://github.com/neviim/ha-sonoff-diy` · Tipo: **Integração** → **Adicionar**.
3. Procure **Sonoff DIY (local)** no HACS → **Baixar** → **reinicie o Home Assistant**.
4. Em **Configurações → Dispositivos e serviços**, os Sonoff em modo DIY aparecem como **Descobertos**. Também dá para adicionar pelo IP em **+ Adicionar integração → Sonoff DIY (local)**.
**Comando de voz (Alexa e Google Home):** veja [`matter/README.md`](matter/README.md). Uma ponte Matter local expõe os Sonoff aos dois assistentes, sem nuvem e sem skill.

5. Se você usa o **Sonoff DIY Studio**, a página **Home Assistant** dele envia todos os aparelhos cadastrados de uma vez (precisa do endereço do Home Assistant e de um token de acesso de longa duração).

Requisitos: Home Assistant 2025.2 ou mais recente, na mesma rede (ou VLAN) dos Sonoff, e o Sonoff já em **modo DIY**. Para colocá-lo nesse modo, use o `sonoff.py` ou o Studio (abaixo). Detalhes da integração: [`docs/home-assistant.md`](docs/home-assistant.md).

## Modelos e firmwares compatíveis

> Data-base: 28/11/2026. Fonte: testes com aparelhos reais deste projeto e a [lista oficial de aparelhos com modo DIY](https://help.sonoff.tech/docs/DIY-MODE-API-PROTOCOL).

### Testado com aparelhos reais

| Modelo | Firmware | O que foi testado |
|---|---|---|
| **SONOFF MINIR2** | **3.5.0** | Configuração automática pelo modo AP (`sonoff.py auto`, envio por `/ap_diy`), leitura, ligar/desligar, estado ao voltar a energia, Sonoff DIY Studio, aviso de firmware desatualizado, integração do Home Assistant |
| **SONOFF MINIR2** | **3.8.0** | Leitura com o ID do aparelho (exigido a partir do 3.7.6), cadastro e controle pelo Sonoff DIY Studio, envio ao Home Assistant pelo Studio, integração do Home Assistant |

Ambiente dos testes reais: macOS (troca automática do Wi-Fi do computador), Python 3.15 e Home Assistant 2026.11.0 com a integração instalada pelo HACS.

### Compatível pelo protocolo, mas não testado com aparelho real

| Modelo | Situação |
|---|---|
| SONOFF MINIR3 | Usa o protocolo de 4 canais da API DIY (`switches`/`startups`), que o projeto suporta. Coberto só por testes com aparelho simulado |
| SONOFF MINI (original, R1) | Mesmo protocolo do MINIR2 (`diy_plug`). Precisa de firmware 3.5.0 ou mais novo; versões antigas usavam um jumper interno para entrar no modo DIY |
| BASICR3, RFR3 e outros da lista oficial com tipo `diy_plug` | Devem funcionar com o mesmo protocolo, mas não foram testados |

### Não atendidos

| Caso | Motivo |
|---|---|
| MINIR4 e MINI Extreme | Não constam na lista oficial de aparelhos com modo DIY |
| Firmware anterior ao 3.5.0 | Atualize pelo app eWeLink antes de usar o modo DIY |
| Aparelho em modo eWeLink (criptografado) | Este projeto só fala com o modo DIY. Para o modo eWeLink, use a integração SonoffLAN |

Pela rede, o MINI e o MINIR2 se identificam da mesma forma (`diy_plug`). Por isso o script, o Studio e o Home Assistant mostram o modelo como **"MINI / MINIR2"**.

---

## Sumário

1. [Estrutura do projeto](#1-estrutura-do-projeto)
2. [Requisitos e instalação](#2-requisitos-e-instalação)
3. [Início rápido](#3-início-rápido)
4. [Configuração automática (`auto`)](#4-configuração-automática-auto)
5. [Referência de comandos](#5-referência-de-comandos)
6. [Inventário `mysonoff.md`](#6-inventário-mysonoffmd)
7. [Integração com o Home Assistant](#7-integração-com-o-home-assistant)
8. [Testes](#8-testes)
9. [Solução de problemas](#9-solução-de-problemas)
10. [Segurança e privacidade](#10-segurança-e-privacidade)
11. [Notas técnicas: o protocolo](#11-notas-técnicas-o-protocolo)
12. [Limitações conhecidas](#12-limitações-conhecidas)

---

## 1. Estrutura do projeto

A estrutura segue o formato exigido pelo HACS: `hacs.json` e `custom_components/<domínio>/` **na raiz do repositório**. O HACS instala só a pasta `custom_components/sonoff_diy/`; o resto do repositório não vai para o Home Assistant.

```
ha-sonoff-diy/                       (raiz do repositório)
├── hacs.json                        metadados do HACS
├── custom_components/sonoff_diy/    integração do Home Assistant
├── sonoff.py                        script de linha de comando
├── frontend/                        Sonoff DIY Studio (interface web local)
├── matter/                          módulo Matter: comando de voz pela Alexa e pelo Google (guia, docker-compose, testes)
│   └── data/                        banco SQLite, log, PID e arquivos gerados pelo Studio  [fora do git]
├── data/                            arquivos gerados pelo script                         [fora do git]
├── tests/                           testes do script e da estrutura do repositório
├── tests_ha/                        testes da integração (ambiente .venv-ha)
├── docs/home-assistant.md           documentação da integração
├── scripts/testar.sh                roda todos os testes
├── .github/workflows/               validação HACS + hassfest e testes no GitHub
├── .env.exemplo                     modelo do .env
├── requirements-ha-test.txt         dependências dos testes da integração
└── pytest.ini                       configuração dos testes do script e do Studio
```

| Arquivo local (fora do git) | O que é |
|---|---|
| `.env` | Nome e senha da rede Wi-Fi do modo automático. **Não compartilhar.** Modelo em `.env.exemplo` |
| `mysonoff.md` | Inventário legível dos seus aparelhos, atualizado automaticamente (tem IPs, MACs e nome da rede) |
| `data/sonoff_mini_dispositivos.json` | Registro interno do script (ID, IP, porta). Gerado sozinho |
| `data/sonoff_ap_pagina.html` | Só aparece quando a página do modo AP não é reconhecida (para diagnóstico) |
| `frontend/data/` | Banco do Studio (`sonoff.db`), `studio.log`, `studio.pid` e os arquivos acima, quando gerados por uma configuração feita no Studio |
| `plan/` | Anotações pessoais do projeto |
| `.venv/`, `.venv-ha/` | Ambientes virtuais Python (script/Studio e testes da integração) |

O `.gitignore` protege todos esses arquivos, e um teste (`tests/test_estrutura.py`) confere isso.

## 2. Requisitos e instalação

| Requisito | Detalhe |
|---|---|
| Python | 3.9 ou mais recente (testado no 3.9.6 e no 3.15.2) |
| Dependências | Nenhuma para usar o script. `pytest` só para rodar os testes |
| Sistema | macOS, Linux ou Windows. A troca **automática** do Wi-Fi do computador no comando `auto` existe só no macOS |
| Rede | O Sonoff precisa de Wi-Fi **2,4 GHz**, WPA2. Redes só 5 GHz, mescladas 2,4+5 GHz com o mesmo nome ou WPA3 costumam falhar |

Instalação do ambiente:

```
cd sonoff            # pasta do projeto
cp .env.exemplo .env && chmod 600 .env    # preencha nome e senha da rede
python3 -m venv .venv
.venv/bin/python -m pip install pytest     # opcional, só para os testes
```

O script também roda direto: `./sonoff.py` (usa o `python3` do sistema).

## 3. Início rápido

**Configurar um Sonoff novo (automático, macOS):**

1. Coloque o Sonoff em **modo AP**: segure o botão ~5 s até o LED piscar "duas curtas e uma longa", solte; segure de novo ~5 s até piscar **rápido sem parar**.
2. Veja o ID do aparelho no nome da rede Wi-Fi que ele cria: **ITEAD-`XXXXXXXXXX`**.
3. Rode:
   ```
   .venv/bin/python sonoff.py auto --id XXXXXXXXXX
   ```

**Pela interface web (alternativa ao terminal):**

```
frontend/studio.sh start                 # depois abra http://127.0.0.1:8765
frontend/studio.sh status | stop | restart | kill
```

**Usar no dia a dia:**

```
.venv/bin/python sonoff.py procurar                  # lista os Sonoff da rede
.venv/bin/python sonoff.py ligar 192.168.0.50        # liga o relé
.venv/bin/python sonoff.py desligar 192.168.0.50     # desliga o relé
.venv/bin/python sonoff.py                           # menu interativo
```

## 4. Configuração automática (`auto`)

### O que o comando faz

1. Lê o nome e a senha da rede no `.env`. A senha nunca é exibida nem gravada em outro lugar.
2. Espera o Sonoff aparecer em modo AP (padrão: até 300 s). No macOS, com o ID informado, **conecta sozinho o Wi-Fi do computador** à rede `ITEAD-<ID>` (senha padrão `12345678`).
3. Lê a página de configuração do aparelho (`http://10.10.7.1/`) **uma única vez** e envia a rede pelo formato que ela usa (veja a [seção 11](#11-notas-técnicas-o-protocolo)).
4. Espera o Sonoff sair do modo AP, ou seja, aceitar os dados.
5. **Devolve o Wi-Fi do computador** a uma rede normal, nunca a uma rede ITEAD.
6. Procura o aparelho na rede local por até ~1 min e o registra no `mysonoff.md`.

Se a página tiver um formato desconhecido, o script abre o navegador, **mantém o computador na rede do Sonoff até você salvar** e guarda a página em `data/sonoff_ap_pagina.html` para análise.

### Arquivo `.env`

```
rede_wifi2=NomeDaRede
pwd2_wifi2=SenhaDaRede
# opcional: ID do Sonoff, para não precisar do --id
# SONOFF_ID=1000xxxxxx
```

| Dado | Chaves aceitas (maiúsculas ou minúsculas) |
|---|---|
| Nome da rede | `rede_wifi2`, `wifi_ssid`, `sonoff_wifi_ssid`, `ssid` |
| Senha | `pwd2_wifi2`, `wifi_senha`, `wifi_password`, `sonoff_wifi_senha`, `senha` |
| ID do Sonoff | `sonoff_id`, `deviceid` |

Formatos aceitos: aspas simples ou duplas, `export CHAVE=valor`, comentários com `#`.

### Opções do `auto`

| Opção | Padrão | Uso |
|---|---|---|
| `--id ID` | do `.env` | ID do aparelho; permite a troca automática do Wi-Fi no macOS |
| `--env CAMINHO` | `.env` ao lado do script | Outro arquivo `.env` |
| `--espera SEGUNDOS` | 300 | Tempo máximo esperando o modo AP |

Sem o ID, o comando funciona do mesmo jeito, mas você precisa conectar o computador à rede `ITEAD-...` manualmente. O macOS esconde do terminal os nomes das redes próximas, então o script não consegue achá-la sozinho.

## 5. Referência de comandos

Forma geral: `.venv/bin/python sonoff.py [opções] <comando> [argumentos]`

| Comando | O que faz |
|---|---|
| *(nenhum)* ou `menu` | Menu interativo |
| `auto` | Configuração automática com o `.env` ([seção 4](#4-configuração-automática-auto)) |
| `configurar` | Configuração interativa: pergunta a rede e a senha (oculta) |
| `procurar` | Lista os Sonoff em modo DIY da rede (mDNS + varredura da porta 8081) |
| `info <IP>` | Dados do aparelho e resposta completa de `/zeroconf/info` |
| `ligar <IP>` / `desligar <IP>` / `alternar <IP>` | Controla o relé |
| `inicial <IP> on\|off\|stay` | O que o relé faz quando a energia volta (`stay` = último estado) |
| `wifi <IP>` | Leva um Sonoff já em modo DIY para outra rede Wi-Fi |
| `diagnostico` | Verificações rápidas e causas comuns de problemas |
| `instrucoes` | Como colocar o Sonoff em modo de pareamento |

**Opções gerais** (valem para qualquer comando):

| Opção | Uso |
|---|---|
| `--id ID` | ID do aparelho (10 caracteres). O firmware 3.7.6+ exige; o script lembra o ID depois do primeiro uso |
| `--rede 192.168.0.0/24` | Faixa a varrer no `procurar` (padrão: a /24 do computador) |
| `--porta 8081` | Porta da API DIY |
| `--sem-mdns` / `--sem-varredura` | Desliga um dos métodos de busca |

**Códigos de saída:** `0` = sucesso; `1` = falha (sem resposta, nada encontrado, configuração não concluída); `130` = interrompido com Ctrl+C.

**Menu interativo:** 1) colocar o Sonoff na rede (interativo) · 2) procurar · 3) controlar pelo IP · 4) instruções de pareamento · 5) diagnóstico · 6) configuração automática com o `.env`.

## 6. Inventário `mysonoff.md`

O script mantém em `mysonoff.md` um bloco JSON com a lista `dispositivos`, um item por Sonoff.

- **Quando é atualizado:** sempre que o script encontra ou configura um aparelho (`auto`, `configurar`, `procurar`, `info`, `ligar`, `desligar`, `alternar`, `inicial`). Um Sonoff novo entra na lista; os existentes têm os dados técnicos renovados. Para atualizar tudo de uma vez: `sonoff.py procurar`.
- **Dados renovados automaticamente:** modelo, firmware, IP, porta, rede, sinal, ponto de acesso, estado do relé, comportamento ao voltar a energia, comandos da API, data da última leitura e da configuração.
- **Campos seus, nunca sobrescritos:** `apelido`, `local`, `observacoes`, `rede.mac`, `rede.ip_reservado_no_roteador`, `home_assistant.adicionado`, além de qualquer campo novo que você criar.
- **Proteção:** se o bloco JSON tiver erro de sintaxe após uma edição manual, o script avisa e **não grava** até a correção. O texto fora do bloco JSON é preservado.
- **Nunca contém senhas.**

## 7. Integração com o Home Assistant

A pasta `custom_components/sonoff_diy/` contém a integração **Sonoff DIY (local)**. Detalhes em [`docs/home-assistant.md`](docs/home-assistant.md).

| Recurso | Descrição |
|---|---|
| Entidades | Interruptor do relé; seleção "estado ao voltar a energia"; sensor de sinal Wi-Fi (diagnóstico) |
| Descoberta | Automática por mDNS (`_ewelink._tcp`); o aparelho aparece em "Descoberto" |
| IP que muda | A descoberta corrige o IP sozinha |
| Quantidade | Sem limite na integração; o limite prático é o roteador (~30 a 50 aparelhos em roteadores domésticos) |
| Requisito | Home Assistant 2025.2+, na mesma rede (ou VLAN) dos Sonoff para a descoberta funcionar |

**Instalação resumida:**
- **Pelo HACS:** veja [Instalar no Home Assistant pelo HACS](#instalar-no-home-assistant-pelo-hacs), no início deste documento.
- **Manual:** copie `custom_components/sonoff_diy/` para `/config/custom_components/` no Home Assistant e reinicie.

**Modo DIY × eWeLink:** em modo DIY, o Sonoff **não aparece no app eWeLink** e não depende da nuvem. Para voltar ao eWeLink: modo AP e, no app, "+" → "Pareamento compatível". A troca de modo apaga as configurações do aparelho.

## 8. Testes

### Tudo de uma vez

```
scripts/testar.sh            # script + Studio + integração do Home Assistant
scripts/testar.sh rapido     # só script + Studio
```

### Script `sonoff.py` e frontend

```
.venv/bin/python -m pytest
```

Roda **243 testes** (~95 s): 151 do script e da estrutura do repositório, em `tests/`, 87 do frontend, em `frontend/tests/` (detalhes em [`frontend/README.md`](frontend/README.md#testes)), e 5 do módulo Matter, em `matter/tests/`. Os de `tests/`:

| Arquivo | Cobre |
|---|---|
| `test_api_diy.py` | Leitura e comandos (MINIR2 e MINIR3), ID exigido e lembrado, intervalo mínimo entre chamadas, erros |
| `test_modo_ap.py` | Configuração em modo AP: formato real (gzip + `/ap_diy`), formulário, formato desconhecido, nunca chamar `/device` |
| `test_auto_env.py` | Comando `auto` de ponta a ponta, leitura do `.env`, validação da rede, senha que não vai parar em arquivo nenhum |
| `test_wifi_mac.py` | Volta do Wi-Fi do Mac (sem voltar à rede ITEAD, senha certa para cada rede, conferência pelo IP) |
| `test_mysonoff.py` | Inventário: preservação dos campos do usuário, vários aparelhos, JSON com erro |
| `test_cli.py` | Comandos da linha de comando e códigos de saída |
| `test_seguranca.py` | Proteções contra aparelhos e páginas maliciosos: ID fora do formato, resposta enorme, bomba de gzip, redirecionamento, formulário desviado, crase no `mysonoff.md`, permissões e links simbólicos |
| `test_estrutura.py` | Formato aceito pelo HACS (`hacs.json`, `manifest.json`, uma integração em `custom_components/`), arquivos gerados em `data/` e `.gitignore` protegendo segredos e dados pessoais |

**Isolamento:** os testes usam simuladores HTTP no próprio processo e uma pasta temporária. O Wi-Fi do computador (`networksetup`) e o navegador ficam bloqueados. Uma trava falha a execução se algum teste alterar `mysonoff.md`, `.env` ou os arquivos de `data/` e `frontend/data/`.

**Eficácia verificada:** reintroduzir de propósito os 12 defeitos já corrigidos no projeto faz a suíte falhar nos 12 casos.

**Recomendação:** rode os testes antes e depois de qualquer mudança no script.

### Integração do Home Assistant

```
uv venv --python 3.14 .venv-ha
uv pip install --python .venv-ha/bin/python -r requirements-ha-test.txt
.venv-ha/bin/python -m pytest -c tests_ha/pytest.ini --rootdir . tests_ha
```

26 testes com um Home Assistant real em memória: resposta imediata ao comando (estado confirmado pelo aparelho, releitura em segundo plano, sem acumular tarefas), configuração manual, descoberta, troca de IP (inclusive tentativas de sequestro por um aparelho falso), ID inválido, resposta enorme, controle do MINIR2 e do MINIR3, aparelho fora do ar e o botão "Adicionar ao Home Assistant" do Studio contra a API REST real.

## 9. Solução de problemas

| Sintoma | Causa provável e solução |
|---|---|
| LED com piscada **simples** rápida após configurar | Não conectou ao Wi-Fi: rede 5 GHz, WPA3 ou senha errada. Repita o modo AP e confira o `.env` |
| `auto` diz que o Sonoff não apareceu em modo AP | LED não está piscando rápido (o modo AP expira após alguns minutos) ou o computador não está na rede ITEAD. Repita o modo AP; informe o `--id` |
| O Mac volta sozinho para a rede ITEAD | Ela ficou salva no topo das redes conhecidas. Remova em **Ajustes → Wi-Fi → Redes conhecidas** |
| "não reconheci o formulário" | Formato de página novo. O script abre o navegador e guarda `data/sonoff_ap_pagina.html`; com esse arquivo dá para ensinar o formato ao script |
| `procurar` não encontra nada | Computador em outra rede ou VLAN, rede de convidados ou isolamento de clientes ligado, aparelho sem energia. No Windows, libere o Python no firewall |
| "o Sonoff respondeu, mas recusou os IDs" | Firmware 3.7.6+: informe `--id` uma vez |
| "erro 401" / "modo eWeLink" | O aparelho está em modo eWeLink (criptografado), não DIY. Refaça a configuração pelo modo AP |
| IP do Sonoff muda | Reserve o IP no roteador (DHCP estático). O Home Assistant corrige sozinho pela descoberta |
| Sinal abaixo de -80 dBm | Conexão instável. Aproxime o roteador ou use um repetidor |

## 10. Segurança e privacidade

- **Tudo acontece na rede local.** O script não usa a nuvem da SONOFF nem o eWeLink.
- A página original do Sonoff envia um relatório a um servidor da SONOFF (`apia.coolkit.cn`); **o script não reproduz esse envio**.
- **A senha do Wi-Fi** fica apenas no `.env`. Ela não é exibida, não é gravada em `mysonoff.md` nem em `data/sonoff_mini_dispositivos.json` (os testes verificam isso).
- **Recomendado:** restringir a leitura do `.env` ao seu usuário:
  ```
  chmod 600 .env
  ```
- **Não publique** o `.env` em repositórios nem o envie a terceiros. O `.gitignore` já exclui `.env`, `mysonoff.md`, `plan/`, `data/` e `frontend/data/`, que contêm a senha ou dados da sua rede.
- No macOS, a senha é passada ao `networksetup` como argumento ao trocar de rede, e fica visível por instantes na lista de processos do próprio computador.
- A API DIY do Sonoff **não tem autenticação**: qualquer aparelho na mesma rede consegue controlá-lo. Por isso vale manter os Sonoff numa rede separada só para automação (rede IoT).

### Proteções contra aparelhos e páginas maliciosos (revisão de 28/11/2026)

| Proteção | Onde |
|---|---|
| O ID informado por um aparelho só é aceito no formato oficial (`1000xxxxxx`, 10 caracteres 0-9/a-f). Um aparelho falso não consegue injetar comandos pelo ID | script, Studio, integração |
| Na configuração pelo modo AP, a senha do Wi-Fi só é enviada ao próprio aparelho. Se a página pedir outro endereço, o envio é recusado | script, Studio |
| Respostas limitadas a 1 MB (64 KB na integração), descompactação gzip limitada e redirecionamentos ignorados | script, integração |
| Os IDs conhecidos (que funcionam como senha no firmware 3.7.6+) nunca são enviados a endereços fora da rede local; o mDNS só aceita endereços locais | script |
| Valores vindos do aparelho não quebram o bloco JSON do `mysonoff.md`, e caracteres de controle são removidos antes de ir para o terminal | script |
| `data/*`, `mysonoff.md` e os arquivos do Studio são gravados com permissão 600 (só o seu usuário lê), sem seguir links simbólicos | script, Studio |
| Na descoberta automática, o Home Assistant só troca o IP de um Sonoff já configurado depois de confirmar o mesmo ID no novo endereço | integração |
| GitHub Actions com ações fixadas por commit, permissão só de leitura e Dependabot para atualizações | repositório |

Limitações que vêm do próprio protocolo da SONOFF: a senha do Wi-Fi trafega sem criptografia até o aparelho (modo AP e comando `wifi`), e uma rede falsa `ITEAD-...` próxima pode se passar pelo Sonoff durante a configuração. A senha também aparece por alguns segundos na lista de processos do Mac, quando o `networksetup` troca de rede. Configure os aparelhos num lugar sem redes estranhas por perto.

## 11. Notas técnicas: o protocolo

### API DIY (aparelho já na rede)

`POST http://<IP>:8081/zeroconf/<comando>` com corpo `{"deviceid": "<ID>", "data": {...}}`. Resposta: `{"seq": n, "error": 0, "data": {...}}`. Referência oficial: <https://help.sonoff.tech/docs/DIY-MODE-API-PROTOCOL>.

| Comando | `data` | Observação |
|---|---|---|
| `info` | `{}` | Estado completo |
| `switch` | `{"switch": "on"\|"off"}` | MINI / MINIR2 |
| `switches` | `{"switches": [{"switch": "on", "outlet": 0}]}` | MINIR3 (protocolo multicanal; relé = canal 0) |
| `startup` / `startups` | `{"startup": "on"\|"off"\|"stay"}` / lista dos 4 canais | Estado ao voltar a energia |
| `wifi` | `{"ssid": "...", "password": "..."}` | Troca de rede |

| Erro | Significado |
|---|---|
| 400 | Formato inválido |
| 401 | Aparelho em modo eWeLink (criptografado) |
| 404 | ID ausente ou incorreto (firmware 3.7.6+ exige o ID) |
| 422 | Parâmetro não suportado pelo modelo |

Outros detalhes: o aparelho pede **≥ 200 ms entre chamadas** (o script usa 250 ms); o firmware 3.3.0 devolve `data` como texto JSON; a descoberta usa mDNS `_ewelink._tcp`, com os campos `id`, `type` e `encrypt` no TXT.

### Modo AP (configuração inicial)

Rede `ITEAD-<ID>`, senha `12345678`, aparelho em `10.10.7.1` (o computador recebe `10.10.7.x`).

Comportamento observado no firmware **3.5.0** (MINI/MINIR2), que explica as decisões do script:

| Observação | Consequência no script |
|---|---|
| A página `/` vem **compactada em gzip** (o navegador descompacta sozinho) | `requisicao_http` descompacta respostas gzip |
| A página **não tem `<form>`**: o JavaScript envia `POST /ap_diy` com `{"ssid": "...", "password": "..."}` e recebe `{"error": 0, "deviceid": "...", "sign": "..."}` | `enviar_ap_diy` usa esse endereço; formulários HTML continuam suportados para outros firmwares |
| Depois de um `GET /device` (endereço do pareamento eWeLink), o aparelho passou a derrubar as conexões | O script **nunca** chama `/device`; o ID vem do nome da rede ITEAD ou do `--id` |
| O servidor do modo AP é frágil | Durante a espera, o script só testa a porta; depois faz **uma leitura e um envio**, com cabeçalhos de navegador |

## 12. Limitações conhecidas

- A troca automática do Wi-Fi do computador no `auto` existe **só no macOS**. Em Linux e Windows, conecte-se à rede `ITEAD-...` manualmente e rode o `auto` ou o `configurar`.
- O **MINIR4 / MINIR4M** não consta na lista oficial de aparelhos com modo DIY.
- Validado com aparelhos reais: **SONOFF MINIR2 com firmware 3.5.0 e 3.8.0**. MINIR3, MINI original e outros firmwares foram validados apenas com simuladores (veja [Modelos e firmwares compatíveis](#modelos-e-firmwares-compatíveis)).
- A integração do Home Assistant foi validada com testes automatizados e numa instância real (Home Assistant 2026.11.0, instalada pelo HACS, com os dois MINIR2).

## Licença

[MIT](LICENSE).
