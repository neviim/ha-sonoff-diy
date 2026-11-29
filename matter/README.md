# Comando de voz pela Alexa e pelo Google Home (Matter)

> Data-base: 29/11/2026. Fontes: documentação do [Home Assistant Matter Hub (fork RiDDiX), v2.1.0](https://github.com/RiDDiX/home-assistant-matter-hub) e da [Amazon sobre Matter](https://developer.amazon.com/en-US/docs/alexa/smarthome/matter-support.html).

Em modo DIY, o Sonoff sai do eWeLink, e por isso a Alexa e o Google não o enxergam mais. A solução é o Home Assistant **apresentar os Sonoff como aparelhos Matter**, por meio de uma ponte que roda na sua casa:

```
"Alexa, ligar a luz da sala"
   Echo / Nest  ──(rede local, Matter)──►  ponte Matter  ──►  Home Assistant  ──►  Sonoff (HTTP local)
```

- **Local:** o comando não passa por nenhuma nuvem até o Sonoff. Não há skill, assinatura nem porta aberta no roteador.
- **Os dois assistentes ao mesmo tempo:** a mesma ponte atende a Alexa e o Google (multi-admin).
- **Rápido:** a partir da integração v1.0.4, o Home Assistant informa o novo estado assim que o Sonoff confirma o comando, sem esperar uma nova leitura.

## 1. Requisitos

| Item | Detalhe |
|---|---|
| Integração Sonoff DIY | **v1.0.4 ou mais nova** (atualize pelo HACS e reinicie o Home Assistant) |
| Home Assistant | Instalação em Docker (Container), como no ZimaOS. No Home Assistant OS existe o add-on da mesma ponte |
| Alexa | Echo compatível com Matter: Echo 2ª geração ou mais novo, Echo Dot recente, Echo Show, Echo Hub etc. |
| Google | Hub Google com Matter: Nest Hub, Nest Mini, Nest Audio etc. |
| Rede | Echo/Nest e o servidor do Home Assistant na **mesma rede local**. **IPv6** ativo no servidor (o padrão do Linux, endereço `fe80::`). Portas **5353, 5540 e 5541** (TCP e UDP) livres na rede local |
| Memória | Cerca de 200 a 300 MB para a ponte. O docker-compose limita a 512 MB |

Na rede, desative no roteador ou nos pontos de acesso, se existirem: *IGMP snooping*, *multicast-to-unicast* e *isolamento de clientes (AP isolation)*. Esses recursos bloqueiam a descoberta Matter.

## 2. Preparar o Home Assistant

1. **Nomes para falar:** em **Configurações → Dispositivos e serviços → Sonoff DIY (local)**, abra cada aparelho e renomeie o interruptor para algo fácil de dizer, por exemplo **"Luz da sala"**. Escolha também a **área**.
2. **Rótulo `matter`:** em **Configurações → Áreas, rótulos e zonas → Rótulos**, crie o rótulo `matter`. Aplique-o **só aos interruptores** dos Sonoff (entidades `switch.…`), sem os sensores de sinal nem a seleção "estado ao voltar a energia".
3. **Usuário só para a ponte:**
   - Em **Configurações → Pessoas → Usuários**, crie o usuário `matter-hub`, **sem** administrador e com **"Pode entrar só pela rede local"**.
   - Entre com ele e, em **Perfil → Segurança**, crie um **token de longa duração**.
   - Um usuário comum basta para ligar e desligar interruptores. Assim a ponte não ganha poder de administrador, e o token pode ser revogado sem afetar o resto.

## 3. Instalar a ponte (Docker / ZimaOS)

Os arquivos estão nesta pasta (`matter/`): [`docker-compose.yml`](docker-compose.yml) e [`.env.exemplo`](.env.exemplo).

1. No servidor do Home Assistant, crie uma pasta (por exemplo `/DATA/AppData/matter-hub`) e copie para ela o `docker-compose.yml` e o `.env.exemplo`.
2. Crie o `.env` a partir do exemplo, preencha o **token** do usuário `matter-hub` e uma **senha forte** para a interface web, e restrinja o arquivo:
   ```
   cp .env.exemplo .env && chmod 600 .env
   ```
3. Antes de subir, confira no servidor (comandos só de leitura):
   ```
   ip -6 addr | grep fe80                         # IPv6 link-local presente
   ss -lun | grep -E ':(5540|5541) ' || echo livre # ninguém usando as portas do Matter
   ```
4. Suba a ponte, de uma destas formas:
   - **ZimaOS:** *App Store → Custom Install → Import* e cole o `docker-compose.yml` (as variáveis do `.env` entram na seção de ambiente);
   - **pelo terminal:** `docker compose up -d` na pasta.
5. Abra `http://IP-do-servidor:8482` e entre com o usuário e a senha do `.env`.
6. Crie **uma bridge** com:
   - **porta 5540**, porque a Alexa só completa o pareamento de forma confiável nessa porta;
   - filtro **include → `entity_label` = `matter`**.

   Depois de mudar rótulos no Home Assistant, edite e salve a bridge para ela recarregar as entidades.

### O que o docker-compose garante
| Proteção | Como |
|---|---|
| Imagem que não muda sozinha | Versão `2.1.0` fixada por *digest* |
| Não trava o servidor | `mem_limit: 512m`, heap do Node em 320 MB, `cpus: 0.5`, `pids_limit`. Se algo crescer, o contêiner reinicia sozinho em vez de deixar o servidor lento |
| Não enche o disco | Log com rotação: 3 arquivos de 10 MB |
| Volta sozinha | `restart: unless-stopped` e verificação de saúde embutida na imagem |
| Pareamento preservado | Pasta `./data`, com as credenciais do Matter |
| Menos privilégios | `no-new-privileges`, token de usuário comum e interface web com login |

## 4. Parear

O mesmo QR code **não pode ser usado duas vezes**. Pareie primeiro a Alexa com o QR e depois compartilhe com o Google.

1. **Alexa:**
   - No app Alexa: **Dispositivos → + → Adicionar dispositivo → Matter**.
   - Leia o QR code da interface da ponte. Se pedir, use *Try Numeric Code* com o código numérico.
   - Aceite o aviso de "não certificado Matter".
   - Os Sonoff aparecem como **tomadas inteligentes** (o Matter não tem um tipo "interruptor"). O comando "Alexa, ligar luz da sala" funciona pelo nome. Se preferir, no app Alexa, mude o tipo do aparelho para **Luz**.
2. **Google Home:**
   - No app Alexa, abra o aparelho da ponte e ative o **pareamento com outro app** (gera um código numérico).
   - No Google Home: **+ → Dispositivo → Matter** e digite esse código.
   - Escolha o **cômodo** de cada Sonoff, porque o Google não importa os cômodos.

Depois do pareamento, os comandos funcionam nos dois assistentes ao mesmo tempo.

## 5. Conferir se está rápido e estável

| Teste | Esperado |
|---|---|
| "Alexa / Ok Google, ligar a luz da sala" | O relé atua em menos de 1 s |
| Histórico do Home Assistant (Logbook) | O estado muda no mesmo instante do comando |
| Botão físico do Sonoff | Aparece no app Alexa/Google em até cerca de 5 s |
| `docker stats matter-hub` por 24 h | Memória estável, bem abaixo de 512 MB |
| `docker inspect -f '{{.RestartCount}}' matter-hub` | 0 (nenhum reinício inesperado) |
| Reiniciar o Home Assistant | A ponte reconecta sozinha |
| Reiniciar o servidor | A ponte volta sem precisar parear de novo |
| Tirar um Sonoff da tomada | Alexa/Google mostram "sem resposta" e voltam ao religar |

## 6. Solução de problemas

| Sintoma | Causa provável e solução |
|---|---|
| A Alexa não encontra a ponte | IPv6 desativado no servidor, porta diferente de 5540, ou o Echo em outra rede. Se o servidor tiver IPv6 global (2xxx:…) e local (fdxx:…), descomente `HAMH_MDNS_STRIP_GLOBAL_IPV6` no docker-compose |
| O Google não conclui o pareamento | O Google exige um hub (Nest Hub/Mini/Audio) e às vezes recusa aparelhos não certificados. Tente de novo pelo código de compartilhamento da Alexa. Roteadores Linksys com *Express Forwarding* atrapalham o pareamento |
| "Dispositivo sem resposta" | Confira se o Sonoff está online no Home Assistant e se a ponte está rodando (`docker ps`). Veja o log com `docker logs --tail 100 matter-hub` |
| Sonoff novo não aparece | Aplique o rótulo `matter` ao interruptor dele e edite/salve a bridge na interface da ponte |
| Interface 8482 pede login / dá 403 | É a proteção da v2.1.0: use o usuário e a senha do `.env` |
| Revogar o acesso da ponte | Apague o token do usuário `matter-hub` no Home Assistant |

## 7. Segurança

- **Não abra** as portas 8482, 5540 nem 5541 no roteador: a ponte é só para a rede local.
- O `.env` (token e senha) fica **só no servidor**, com permissão 600, e nunca vai para o git.
- A pasta `data/` da ponte contém as credenciais do Matter: faça backup, mas não compartilhe.
- A ponte vê apenas as entidades com o rótulo `matter` e usa um token sem poder de administrador.
