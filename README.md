# Servidor HTTP com sockets TCP (Python)

Projeto didático de um servidor HTTP/1.1 simples, implementado diretamente com sockets TCP e recursos da biblioteca padrão do Python. O servidor recebe requisições, interpreta os cabeçalhos e monta respostas HTTP sem dependências externas.

## Requisitos

- Python 3.8 ou superior
- Windows, macOS ou Linux
- Nenhuma biblioteca externa

## Como executar

Abra um terminal na pasta do projeto e execute:

### Windows (PowerShell)

```powershell
python .\redestrabalho.py
```

Se `python` não for reconhecido, tente:

```powershell
py .\redestrabalho.py
```

### macOS ou Linux

```bash
python3 redestrabalho.py
```

Quando aparecer `listen() ativo`, o servidor estará aguardando conexões na porta `8880`. Para encerrá-lo, pressione `q` no terminal em que ele está rodando. Também é possível interromper com `Ctrl+C`.

## Abrir no navegador

No mesmo computador em que o servidor está rodando, acesse:

- Página principal: <http://localhost:8880/index.html>
- Reiniciar o contador: <http://localhost:8880/reiniciar>

O terminal também exibe o endereço IP da máquina. Para acessar de outro aparelho na mesma rede, use `http://IP_DO_SERVIDOR:8880/index.html`, substituindo `IP_DO_SERVIDOR` pelo endereço mostrado. Como o servidor escuta em `0.0.0.0`, ele aceita conexões por todas as interfaces de rede; use essa opção apenas em uma rede confiável e permita o acesso no firewall, se necessário.

## Rotas e respostas

| Requisição | Resposta |
| --- | --- |
| `GET /index.html` | `200 OK`, saudação com IP e porta do cliente, e número do atendimento |
| `GET /reiniciar` | `200 OK` e contador zerado |
| Qualquer outro caminho, como `/favicon.ico` | `404 Not Found` |
| Método diferente de `GET` e `HEAD` | `405 Method Not Allowed` |
| Versão HTTP diferente de `HTTP/1.x` na linha da requisição | `505 HTTP Version Not Supported` |
| Requisição malformada ou `Host` ausente em HTTP/1.1 | `400 Bad Request` |
| Cabeçalhos maiores que o limite configurado | `431 Request Header Fields Too Large` |

O limite inicial é de cinco atendimentos a `/index.html`. Os cinco primeiros recebem `200 OK`; a partir do sexto, o servidor responde `503 Service Unavailable`. A rota `/reiniciar` zera a contagem. O valor pode ser alterado em `MAX_INDEX`, no início do arquivo.

O método `HEAD` é aceito e retorna os mesmos cabeçalhos que `GET`, sem o corpo da página. Cada resposta inclui `Connection: close`, e o servidor fecha o socket depois do envio. Cada requisição, portanto, usa uma nova conexão.

## Testes rápidos com curl

Com o servidor ativo, abra outro terminal. No PowerShell do Windows, use `curl.exe`:

```powershell
curl.exe -i http://localhost:8880/index.html
curl.exe -I http://localhost:8880/index.html
curl.exe -i -X POST http://localhost:8880/index.html
curl.exe -i http://localhost:8880/nao-existe
```

Os exemplos testam, respectivamente, `GET` (200), `HEAD` (200), `POST` (405) e um caminho inexistente (404). O `-i` mostra os cabeçalhos HTTP junto com o corpo; `-I` envia uma requisição `HEAD`.

## Testes de requisições HTTP específicas no PowerShell

Para enviar requisições personalizadas sem o navegador alterar os dados, abra uma segunda janela do PowerShell e defina esta função:

```powershell
function Testar-Requisicao($texto) {
    $cliente = [System.Net.Sockets.TcpClient]::new("localhost", 8880)
    $fluxo = $cliente.GetStream()
    $bytes = [System.Text.Encoding]::ASCII.GetBytes($texto)
    $fluxo.Write($bytes, 0, $bytes.Length)
    $cliente.Client.Shutdown([System.Net.Sockets.SocketShutdown]::Send)
    $leitor = [System.IO.StreamReader]::new($fluxo)
    $leitor.ReadToEnd()
    $leitor.Dispose()
    $cliente.Dispose()
}
```

Execute cada exemplo separadamente:

```powershell
# Linha com versão HTTP/2.0: o servidor responde 505
Testar-Requisicao "GET /index.html HTTP/2.0`r`nHost: localhost`r`n`r`n"

# Linha de requisição malformada: 400
Testar-Requisicao "REQUISICAO-INVALIDA`r`n`r`n"

# HTTP/1.1 sem Host: 400
Testar-Requisicao "GET /index.html HTTP/1.1`r`n`r`n"

# Cabeçalhos sem terminador e acima de 16 KB: 431
Testar-Requisicao ("A" * 20000)
```

O teste `HTTP/2.0` verifica como o servidor reage ao identificador de versão na linha da requisição. HTTP/2 real usa um formato de comunicação diferente; este servidor não implementa esse protocolo.

## Configurações

As opções principais ficam no começo de `redestrabalho.py`:

- `HOST`: interface de rede em que o servidor escuta (`0.0.0.0` aceita conexões em todas as interfaces).
- `PORT`: porta TCP (`8880`).
- `MAX_INDEX`: número máximo de atendimentos consecutivos à página principal (`5`).
- `MAX_HEADER_BYTES`: limite de tamanho para os cabeçalhos (`16384` bytes).
- `CLIENT_TIMEOUT`: tempo máximo de espera por uma requisição (`5` segundos).

## Estrutura

```text
.
├── redestrabalho.py
└── README.md
```

## Autor

Alberto Pontiery de Moura Sartin Valadão
