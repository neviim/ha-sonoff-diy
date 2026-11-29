# Sonoff DIY Studio (frontend)

Interface web local para **configurar** Sonoff novos e **gerenciar** os já cadastrados, com visual inspirado em plugins de áudio modernos (painéis de rack, LEDs, medidores VU, chave rotativa, display LCD).

> Última atualização: 28/11/2026. Testado com o SONOFF MINIR2 (firmwares 3.5.0 e 3.8.0); compatibilidade completa no [README principal](../README.md#modelos-e-firmwares-compatíveis).

## Como abrir

### Em segundo plano (recomendado): `studio.sh`

Na pasta do projeto (acima de `frontend/`):

```
frontend/studio.sh start      # inicia em segundo plano e espera responder
frontend/studio.sh status     # rodando? PID, endereço, tempo no ar, aparelhos online
frontend/studio.sh stop       # encerra de forma limpa (espera até 10 s)
frontend/studio.sh restart    # stop + start
frontend/studio.sh kill       # força o encerramento, inclusive de servidores órfãos na porta
```

Depois do `start`, abra **http://127.0.0.1:8765** no navegador.

| Variável | Uso |
|---|---|
| `STUDIO_PORTA=8766` | Outra porta |
| `STUDIO_ABRIR=1` | Abre o navegador ao iniciar |
| `STUDIO_BANCO=caminho` | Outro arquivo SQLite |
| `STUDIO_ARGS="--rede 192.168.15.0/24"` | Opções extras do `server.py` (tabela abaixo) |

O PID fica em `frontend/data/studio.pid` e o log em `frontend/data/studio.log`. Tudo em `frontend/data/` fica fora do git.

Comportamentos de proteção do script:
- `start` não inicia um segundo servidor se já houver um rodando.
- `start` avisa se a porta estiver ocupada por outro programa.
- `start` mostra as últimas linhas do log se o servidor falhar ao iniciar.
- `kill` só encerra processos do Sonoff DIY Studio, nunca outro programa que use a porta.

### Em primeiro plano

```
.venv/bin/python frontend/server.py
```

O navegador abre sozinho. Para encerrar, use Ctrl+C no terminal.

| Opção | Uso |
|---|---|
| `--porta 8766` | Outra porta local |
| `--sem-navegador` | Não abrir o navegador sozinho |
| `--rede 192.168.15.0/24` | Faixa para "Procurar na rede" (padrão: a /24 do computador) |
| `--intervalo 15` | Segundos entre leituras automáticas dos aparelhos |
| `--sem-monitor` | Desliga as leituras automáticas |
| `--banco CAMINHO` | Outro arquivo SQLite |

Não há nada para instalar: só biblioteca padrão do Python (3.9+). A interface não usa CDN nem recursos externos, então funciona mesmo quando o Mac está na rede do Sonoff, sem internet.

## Telas

No topo, ao lado do nome, aparece a **versão publicada do projeto** (ex.: `v1.0.3`). Ela vem do `custom_components/sonoff_diy/manifest.json`, a mesma versão das releases do GitHub e do HACS. O Studio relê esse arquivo a cada 5 s, então a versão se atualiza sozinha quando o projeto ganha uma versão nova (inclusive depois de um `git pull`), sem reiniciar nada.


| Tela | O que faz |
|---|---|
| **Aparelhos** (`#/`) | Medidores gerais (cadastrados, online, relés ligados, sinal médio) e um card por Sonoff: LED de status, botão de energia, medidor VU do sinal, **trilha do relé** (linha alta = ligado, baixa = desligado) e IP. Cada card é **compacto** (padrão) ou **completo**: o botão ⤢/⤡ no card alterna só aquele card, e o seletor **Compacto / Completo** no topo vale para todos. A escolha fica salva neste navegador. Botões **Procurar na rede**, **Adicionar pelo IP** e **Configurar novo** |
| **Aparelho** (`#/dispositivo/<ID>`) | Botão de energia grande, medidor VU e osciloscópio do sinal, chave rotativa "ao voltar a energia" (desligado / último estado / liga), display com os dados técnicos, comandos da API local prontos para copiar, edição do cadastro (apelido, local, MAC, IP reservado, observações), histórico de eventos, troca de rede Wi-Fi e remoção do cadastro |
| **Configurar novo** (`#/configurar`) | Página própria da configuração: instruções do modo AP com o padrão do LED animado, ID do aparelho, rede de destino (do `.env` ou digitada) e o acompanhamento ao vivo das 8 etapas, com mostrador de progresso, cadeia de etapas e console |
| **Firmware** (na página do aparelho) | Mostra a versão instalada e a de referência. Se houver versão mais nova, o aparelho ganha um selo âmbar no painel, na página e na barra superior. O botão **Como atualizar** abre o passo a passo |
| **Home Assistant** (`#/home-assistant`) | Conexão com o seu Home Assistant (endereço + token de acesso de longa duração), teste da conexão e envio dos Sonoff cadastrados para a integração **Sonoff DIY (local)**: um por um ou **Adicionar todos**. Mostra quais já estão no Home Assistant. A página de cada aparelho também tem o botão **Adicionar ao Home Assistant** |
| **Atividade** (`#/atividade`) | Eventos de todos os aparelhos e histórico das configurações feitas |

### Etapas da configuração

1. **Credenciais da rede:** lê o `.env` ou usa a rede digitada e valida (2,4 GHz, tamanho da senha etc.).
2. **Conexão com o Sonoff:** espera o modo AP. No macOS, com o ID, leva o Wi-Fi do computador à rede `ITEAD-<ID>` sozinho.
3. **Página de configuração:** lê a página do aparelho uma única vez.
4. **Envio da rede:** envia por `/ap_diy` (firmware 3.5+) ou pelo formulário. Se o formato for desconhecido, mostra o link para preencher no navegador e espera.
5. **Confirmação:** espera o Sonoff aceitar e sair do modo AP.
6. **Wi-Fi do computador:** devolve o Wi-Fi a uma rede normal (nunca a uma rede ITEAD).
7. **Localização na rede:** procura o aparelho já na sua rede.
8. **Cadastro:** grava no banco e no `mysonoff.md`.

Só uma configuração roda por vez, porque ela troca o Wi-Fi do computador. Ela pode ser **cancelada** a qualquer momento; se o Wi-Fi tiver sido trocado, ele é devolvido.

### Firmware desatualizado

O firmware oficial da SONOFF **só é atualizado pelo app eWeLink**. A API local do modo DIY não tem comando para instalar firmware oficial. Por isso o Studio **detecta e guia**, mas não grava firmware.

- **Referência de cada modelo:** a maior entre a versão do arquivo `frontend/firmware_referencia.json` (editável, com data-base e fonte) e a maior versão já vista nos aparelhos cadastrados do mesmo modelo. Quando um aparelho atualizado aparece, os outros do mesmo modelo passam a ser marcados sozinhos.
- **Passo a passo:** parear no eWeLink, atualizar, conferir a versão e voltar ao modo DIY pela página **Configurar** (que já abre com o ID do aparelho, em `#/configurar/<ID>`).
- Quando a versão muda, o histórico registra "firmware mudou de X para Y".

## Arquitetura

```
frontend/
├── server.py              ponto de entrada (servidor local)
├── studio.sh              start | stop | restart | status | kill
├── firmware_referencia.json  versão de referência por modelo (editável)
├── backend/
│   ├── api.py             rotas HTTP /api/*, arquivos da interface, segurança
│   ├── servicos.py        cadastro, comandos, busca, importação do mysonoff.md, monitor
│   ├── provisionamento.py configuração etapa por etapa (thread por tarefa)
│   ├── firmware.py        comparação de versões e situação do firmware
│   └── db.py              banco SQLite
├── static/                interface (HTML, CSS e JavaScript puros, sem dependências)
│   ├── index.html
│   ├── css/app.css
│   └── js/ (api.js, ui.js, app.js, paginas/*.js)
├── data/                  sonoff.db, studio.pid, studio.log e arquivos gerados nas configurações (fora do git)
└── tests/                 testes do frontend
```

- O backend usa o **`sonoff.py`** (pasta acima) como núcleo: API DIY, modo AP, Wi-Fi do Mac e `mysonoff.md`. Nada é duplicado.
- O que o `sonoff.py` grava durante uma configuração feita pelo Studio (`sonoff_mini_dispositivos.json` e, no diagnóstico, `sonoff_ap_pagina.html`) vai para **`frontend/data/`**, junto do banco, e não para a raiz do projeto. O `mysonoff.md` continua compartilhado com o script.
- No primeiro uso, os aparelhos do **`mysonoff.md`** são importados para o banco, com apelido, local e demais campos.
- Um **monitor** lê os aparelhos a cada 15 s, registra sinal e estado (histórico do osciloscópio) e anota quando um aparelho cai ou volta. Ele pausa durante uma configuração.

### Banco SQLite (`data/sonoff.db`)

| Tabela | Conteúdo |
|---|---|
| `dispositivos` | Cadastro: dados técnicos (atualizados pelo aparelho) e campos do usuário (apelido, local, observações, MAC, IP reservado), que nunca são sobrescritos |
| `leituras` | Sinal, estado e disponibilidade ao longo do tempo (até 720 por aparelho) |
| `eventos` | Histórico: cadastro, edição, ligou/desligou, caiu/voltou, configuração, troca de rede, remoção |
| `configuracoes` | Histórico das configurações: etapas, log e resultado |

**A senha do Wi-Fi nunca é gravada no banco** (os testes verificam isso).

### API local

| Método e rota | Função |
|---|---|
| `GET /api/estado` | Situação geral (`.env` sem a senha, contadores, configuração ativa) |
| `GET /api/dispositivos` | Lista com as últimas leituras |
| `POST /api/dispositivos` | Adiciona pelo IP: `{"ip", "porta", "id"}` |
| `POST /api/dispositivos/procurar` | Procura na rede e cadastra os encontrados |
| `GET` / `PATCH` / `DELETE /api/dispositivos/<id>` | Detalhes, edição do cadastro, remoção do cadastro |
| `POST /api/dispositivos/<id>/atualizar` | Lê o aparelho agora |
| `POST /api/dispositivos/<id>/rele` | `{"ligar": true\|false}` ou `{"acao": "alternar"}` |
| `POST /api/dispositivos/<id>/inicial` | `{"valor": "on"\|"off"\|"stay"}` |
| `POST /api/dispositivos/<id>/wifi` | Troca a rede: `{"ssid", "senha"}` |
| `POST /api/configuracoes` | Inicia uma configuração: `{"id", "usar_env", "ssid", "senha", "espera"}` |
| `GET /api/configuracoes[/<tarefa>]` | Histórico ou andamento de uma configuração |
| `POST /api/configuracoes/<tarefa>/cancelar` | Cancela |
| `GET` / `POST` / `DELETE /api/home-assistant` | Conexão com o Home Assistant: ver (sem o token), salvar `{"url", "token"}` e testar, remover |
| `POST /api/home-assistant/testar` | Testa a conexão e lista os aparelhos já adicionados |
| `POST /api/home-assistant/adicionar` | Adiciona à integração: `{"ids": [...]}` ou `{}` para todos |
| `GET /api/eventos` | Eventos recentes |

## Segurança

- Escuta **só em 127.0.0.1**: nenhum outro aparelho da rede acessa a interface.
- Recusa cabeçalho `Host` diferente de `localhost`/`127.0.0.1` (proteção contra *DNS rebinding*).
- **Chave da execução:** a cada início, o servidor gera uma chave secreta e a entrega só dentro da página do Studio. Todo comando (POST/PATCH/DELETE) precisa dela no cabeçalho `X-Studio-Chave`. Outro site, uma página servida em outra porta local ou outro programa do computador não a conhecem. Se aparecer "chave do Studio ausente ou inválida", recarregue a página (o servidor foi reiniciado).
- Comandos exigem também **origem exatamente igual à do Studio** (com a porta) e **JSON**; `Content-Length` inválido é recusado.
- Entradas validadas: IP (só endereço IP), porta (1 a 65535) e ID do aparelho (formato `1000xxxxxx`). Os comandos `curl` mostrados na página do aparelho vêm com aspas seguras para colar no terminal.
- O servidor cria seus arquivos com permissão 600 (`umask 077`).
- Arquivos servidos só da pasta `static/`; tentativas de ler fora dela são recusadas.
- Cabeçalhos `Content-Security-Policy` (inclusive `form-action`, `base-uri` e `object-src`), `X-Frame-Options` e `X-Content-Type-Options`; tudo o que vem dos aparelhos é escapado antes de ir para a tela.
- **Token do Home Assistant:** fica só em `data/home_assistant.json`, com permissão 600 e fora do git. Nunca volta para a tela nem para o banco ou o histórico (os testes verificam isso). É enviado apenas ao endereço do Home Assistant configurado; **ao mudar o endereço, o token precisa ser informado de novo** (assim ninguém redireciona o token salvo para outro servidor). Com `http://`, ele trafega sem criptografia na rede local; se o seu Home Assistant tiver `https://`, prefira esse endereço.
- A senha digitada na tela vai só para o aparelho, fica apenas na memória durante a configuração e é apagada do campo depois do envio.

## Testes

```
.venv/bin/python -m pytest                    # todos (script + frontend)
.venv/bin/python -m pytest frontend/tests     # só o frontend
```

87 testes do frontend sobem o servidor de verdade numa porta livre e usam os mesmos Sonoff simulados dos testes do script. Eles cobrem:
- **Configuração:** formato real, formulário, formato desconhecido, cancelamento, uma por vez, ID inválido.
- **Wi-Fi do Mac:** troca e devolução (simuladas).
- **Gerenciamento:** cadastro, comandos, edição, remoção, monitor (queda e volta), importação do `mysonoff.md`.
- **Home Assistant:** conexão, token protegido, envio dos aparelhos e respostas do Home Assistant (já existe, descoberto, erro de rede, token recusado, integração ausente), com um Home Assistant simulado. A mesma lógica também é conferida contra a API REST de um Home Assistant real em `tests_ha/test_studio_api.py`.
- **Firmware:** comparação de versões, referência por modelo e evento de mudança de versão.
- **Segurança (revisão de 28/11/2026):** chave da execução, origem com porta, `Content-Length` inválido, Host IPv6, CSP, validação de IP/porta/ID, aparelho com ID falso, comandos `curl` seguros, importação adulterada do `mysonoff.md` e token que não segue para outro endereço (`test_seguranca_studio.py`).
- **Segurança:** Host, origem, JSON obrigatório, arquivos fora da pasta, senha nunca gravada.

Nenhum teste mexe no Wi-Fi real nem nos arquivos reais; uma trava falha a execução se isso acontecer. O banco real (`data/sonoff.db`) é protegido de outra forma: os testes falham se tentarem abri-lo. Assim o Studio pode continuar rodando durante os testes.
