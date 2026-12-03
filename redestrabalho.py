"""
Aluno: Alberto Pontiery De Moura Sartin Valadão 

Para executar:

    http://IP_DO_SERVIDOR:8880/index.html
    http://IP_DO_SERVIDOR:8880/reiniciar        (zera o contador)

Explicação:

    Quando o cliente acessar /index.html, o servidor responde com uma
mensagem de boas-vindas, informando também o IP e a porta do cliente.

    O servidor permite até 5 acessos consecutivos à página /index.html.
A partir do 6º acesso, retorna o erro 503 (Service Unavailable),
indicando que o serviço está temporariamente indisponível.

    Quando o cliente acessar /reiniciar, a contagem de acessos é zerada
e o servidor volta a permitir novas requisições à página principal.

    Qualquer outro endereço solicitado, como /favicon.ico, retorna
o erro 404 (Not Found), pois não é um recurso disponibilizado.

    O servidor aceita os métodos GET e HEAD. Qualquer outro método
retorna o erro 405 (Method Not Allowed).

    Requisições que utilizem HTTP/2 ou versões superiores não são
aceitas e recebem o erro 505 (HTTP Version Not Supported).

    Se a requisição estiver malformada ou não possuir o cabeçalho
Host (obrigatório no HTTP/1.1), o servidor retorna o erro 400.

    Após enviar qualquer resposta, o servidor encerra a conexão
com o cliente por meio do cabeçalho "Connection: close".
Assim, cada nova requisição precisa estabelecer uma nova conexão.
"""

import html
import socket
import sys
import threading
import time
from email.utils import formatdate
from urllib.parse import urlsplit

# Configurações do servidor: onde ele escuta (porta 8880), quantas vezes
# o index.html pode ser acessado (5) e quanto tempo espera pelo cliente.
HOST = "0.0.0.0"
PORT = 8880
MAX_INDEX = 5            # máximo de atendimentos de index.html em sequência
MAX_HEADER_BYTES = 16384
CLIENT_TIMEOUT = 5.0     # segundos esperando a requisição do cliente
SERVER_NAME = "ServidorHTTP (Python)"

# Contador de acessos ao index.html e "travas" que evitam que dois clientes
# atendidos ao mesmo tempo bagunçem o contador ou o texto do log.
# O "parar" é o aviso que desliga o servidor quando apertamos 'q'.
contador_index = 0
trava_contador = threading.Lock()
trava_log = threading.Lock()
parar = threading.Event()

# Mostra uma mensagem na tela com o horário. Todas as ações do servidor
# (conexões, requisições, respostas) passam por aqui para ficarem registradas.
def log(msg):
    ts = time.strftime("%H:%M:%S")
    with trava_log:
        print(f"[{ts}] {msg}", flush=True)


# Monta a página HTML que será enviada ao navegador, com título e conteúdo.
def pagina(titulo, corpo):
    return (
        "<!DOCTYPE html>\n"
        '<html lang="pt-BR">\n<head>\n<meta charset="utf-8">\n'
        f"<title>{html.escape(titulo)}</title>\n</head>\n<body>\n"
        f"{corpo}\n</body>\n</html>\n"
    ).encode("utf-8")

# Monta a resposta HTTP completa: a linha de status (ex.: 200 OK), os
# cabeçalhos e o corpo da página. O "Connection: close" avisa o navegador
# de que a conexão será encerrada depois da resposta.
def montar_resposta(codigo, motivo, corpo=b"", tipo="text/html; charset=utf-8",
                    extras=None, so_cabecalho=False):
    linhas = [
        f"HTTP/1.1 {codigo} {motivo}",
        f"Date: {formatdate(usegmt=True)}",
        f"Server: {SERVER_NAME}",
        f"Content-Type: {tipo}",
        f"Content-Length: {len(corpo)}",
        "Connection: close",
    ]
    for k, v in (extras or {}).items():
        linhas.append(f"{k}: {v}")
    cabecalho = ("\r\n".join(linhas) + "\r\n\r\n").encode("iso-8859-1")
    return cabecalho if so_cabecalho else cabecalho + corpo


# Cria uma resposta de erro (404, 405, 400...) com uma página simples
# mostrando qual foi o erro.
def resposta_erro(codigo, motivo, detalhe="", extras=None, so_cabecalho=False):
    corpo = pagina(
        f"{codigo} {motivo}",
        f"<h1>{codigo} {html.escape(motivo)}</h1>\n<p>{html.escape(detalhe)}</p>",
    )
    return montar_resposta(codigo, motivo, corpo, extras=extras,
                           so_cabecalho=so_cabecalho)

# Recebe do cliente o pedido (a requisição), lendo aos poucos até chegar
# ao fim dos cabeçalhos. Há um limite de tamanho para evitar abusos.
def ler_requisicao(conn):
    """Lê bytes até o fim dos cabeçalhos (CRLF CRLF). Retorna bytes ou None."""
    dados = b""
    while b"\r\n\r\n" not in dados and b"\n\n" not in dados:
        if len(dados) > MAX_HEADER_BYTES:
            raise ValueError("cabeçalhos grandes demais")
        pedaco = conn.recv(4096)
        if not pedaco:          # cliente fechou sem completar
            break
        dados += pedaco
    return dados


# É o "cérebro" do servidor. Lê o pedido do navegador, confere se está certo
# (método, versão, Host) e decide a resposta:
#   /index.html -> 200 OK com "Olá cliente IP:PORTA", ou 503 após 5 acessos
#   /reiniciar  -> 200 OK e zera o contador
#   outros      -> 404 Not Found
def tratar_requisicao(dados, ip, porta):
    """Recebe os bytes da requisição e devolve (bytes_resposta, descricao)."""
    global contador_index

    try:
        texto = dados.decode("iso-8859-1")
    except Exception:
        return resposta_erro(400, "Bad Request"), "400 (decodificação)"

    cabecalho_txt = texto.replace("\r\n", "\n").split("\n\n", 1)[0]
    linhas = cabecalho_txt.split("\n")
    linha_req = linhas[0]
    log(f"  Requisição de {ip}:{porta} -> \"{linha_req}\"")

    partes = linha_req.split(" ")
    if len(partes) != 3:
        return resposta_erro(400, "Bad Request", "Linha de requisição inválida."), "400"
    metodo, alvo, versao = partes

    # Cabeçalhos
    cab = {}
    for l in linhas[1:]:
        if ":" not in l:
            return resposta_erro(400, "Bad Request", "Cabeçalho inválido."), "400"
        nome, valor = l.split(":", 1)
        cab[nome.strip().lower()] = valor.strip()
        log(f"    {nome.strip()}: {valor.strip()}")

    # Versão do protocolo (RFC 9112, seção 2.3)
    if not versao.startswith("HTTP/1."):
        return resposta_erro(505, "HTTP Version Not Supported"), "505"
    # HTTP/1.1 exige Host (RFC 9112, seção 3.2)
    if versao == "HTTP/1.1" and "host" not in cab:
        return resposta_erro(400, "Bad Request", "Cabeçalho Host ausente."), "400"

    # Métodos (RFC 9110, seção 9): GET e HEAD
    if metodo not in ("GET", "HEAD"):
        return resposta_erro(405, "Method Not Allowed",
                             extras={"Allow": "GET, HEAD"}), "405"
    so_cab = (metodo == "HEAD")

    # Alvo da requisição: origin-form ("/x") ou absolute-form ("http://h/x")
    caminho = urlsplit(alvo).path or "/"

    # Rotas 
    if caminho == "/index.html":
        with trava_contador:
            if contador_index >= MAX_INDEX:
                log(f"  Limite de {MAX_INDEX} atendimentos atingido -> 503")
                corpo = pagina(
                    "503 Service Unavailable",
                    "<h1>503 Service Unavailable</h1>\n"
                    f"<p>Limite de {MAX_INDEX} requisições atingido. "
                    '<a href="/reiniciar">Reiniciar</a></p>',
                )
                return montar_resposta(503, "Service Unavailable", corpo,
                                       extras={"Retry-After": "60"},
                                       so_cabecalho=so_cab), "503"
            contador_index += 1
            n = contador_index

        saudacao = f"Olá cliente {ip}:{porta} !!!"
        corpo = pagina(
            "Servidor HTTP",
            f"<h1>{html.escape(saudacao)}</h1>\n"
            f"<p>Atendimento {n} de {MAX_INDEX}.</p>",
        )
        log(f"  Atendimento {n}/{MAX_INDEX} de index.html -> 200")
        return montar_resposta(200, "OK", corpo, so_cabecalho=so_cab), "200"

    if caminho == "/reiniciar":
        with trava_contador:
            contador_index = 0
        log("  Contador zerado por /reiniciar -> 200")
        corpo = pagina("Reiniciado",
                       '<h1>Servidor reiniciado</h1>\n'
                       '<p><a href="/index.html">Ir para index.html</a></p>')
        return montar_resposta(200, "OK", corpo, so_cabecalho=so_cab), "200"

    # Qualquer outro recurso (favicon, css, imagens, "/"...) -> 404
    return resposta_erro(404, "Not Found",
                         f"O recurso {caminho} não existe neste servidor.",
                         so_cabecalho=so_cab), "404"


# Cuida de um cliente do começo ao fim: registra a conexão, recebe o pedido,
# envia a resposta e fecha a conexão. Cada cliente roda em sua própria thread,
# então vários podem ser atendidos ao mesmo tempo.
def atender(conn, addr):
    ip, porta = addr[0], addr[1]
    log(f"Conexão ACEITA de {ip}:{porta}")
    conn.settimeout(CLIENT_TIMEOUT)
    try:
        try:
            dados = ler_requisicao(conn)
        except socket.timeout:
            log(f"  Timeout aguardando requisição de {ip}:{porta}")
            dados = None
        except ValueError as e:
            log(f"  Requisição rejeitada de {ip}:{porta}: {e}")
            conn.sendall(resposta_erro(431, "Request Header Fields Too Large"))
            dados = None

        if dados:
            resp, desc = tratar_requisicao(dados, ip, porta)
            conn.sendall(resp)
            log(f"  Resposta enviada a {ip}:{porta}: {desc} ({len(resp)} bytes)")
        elif dados is not None:
            log(f"  {ip}:{porta} abriu a conexão e fechou sem enviar dados")
    except (ConnectionError, OSError) as e:
        log(f"  Erro de socket com {ip}:{porta}: {e}")
    finally:
        # Encerramento da conexão (RFC 9112, seção 9.6): fecha escrita e depois o socket
        try:
            conn.shutdown(socket.SHUT_WR)
        except OSError:
            pass
        conn.close()
        log(f"Conexão ENCERRADA com {ip}:{porta} (socket fechado)")


# Leitura da tecla 'q' 
def monitorar_teclado():
    if sys.platform.startswith("win"):
        import msvcrt
        while not parar.is_set():
            if msvcrt.kbhit():
                if msvcrt.getwch().lower() == "q":
                    parar.set()
                    return
            time.sleep(0.1)
        return

    import select
    antigo = None
    if sys.stdin.isatty():
        import termios
        import tty
        fd = sys.stdin.fileno()
        antigo = termios.tcgetattr(fd)
        tty.setcbreak(fd)          # lê tecla sem precisar de ENTER
    try:
        while not parar.is_set():
            pronto, _, _ = select.select([sys.stdin], [], [], 0.2)
            if pronto:
                c = sys.stdin.read(1)
                if c == "":        # EOF (stdin redirecionado)
                    return
                if c.lower() == "q":
                    parar.set()
                    return
    finally:
        if antigo is not None:
            import termios
            termios.tcsetattr(sys.stdin.fileno(), termios.TCSADRAIN, antigo)


# Descobre o IP desta máquina, só para mostrar no log o endereço que
# deve ser digitado no navegador.
def ip_local():
    """IP da interface de saída (apenas para exibir no log)."""
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("10.255.255.255", 1))   # não envia pacotes
        return s.getsockname()[0]
    except OSError:
        return "127.0.0.1"
    finally:
        s.close()


# Programa principal
def main():
    srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    log("Socket de escuta CRIADO (AF_INET, SOCK_STREAM)")
    srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    try:
        srv.bind((HOST, PORT))
    except OSError as e:
        log(f"ERRO no bind da porta {PORT}: {e}")
        srv.close()
        return 1
    log(f"bind() em {HOST}:{PORT}")
    srv.listen(16)
    log(f"listen() ativo. Acesse: http://{ip_local()}:{PORT}/index.html")
    log("Pressione 'q' para encerrar o servidor.")
    srv.settimeout(0.5)     # permite checar a tecla 'q' periodicamente

    t_teclado = threading.Thread(target=monitorar_teclado, daemon=True)
    t_teclado.start()

    try:
        while not parar.is_set():
            try:
                conn, addr = srv.accept()
            except socket.timeout:
                continue
            except OSError:
                break
            threading.Thread(target=atender, args=(conn, addr), daemon=True).start()
    except KeyboardInterrupt:
        log("Ctrl+C recebido")
    finally:
        parar.set()
        log("Tecla 'q' / encerramento solicitado. Fechando socket de escuta...")
        srv.close()
        log("Socket de escuta FECHADO. Servidor finalizado.")
        t_teclado.join(timeout=1)
    return 0


if __name__ == "__main__":
    sys.exit(main())