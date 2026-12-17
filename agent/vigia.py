"""Verificador independente da página de login pela rede Tailscale. Não usa Django."""
import argparse
import http.client
import ipaddress
import os
import time
from datetime import datetime, timezone
from pathlib import Path

from .discord import ler_destino, publicar


def disponivel(host):
    conexao = http.client.HTTPConnection(host, 8030, timeout=8)
    try:
        conexao.request('GET', '/login/', headers={'User-Agent': 'InfraMonitor-Externo/1.0'})
        resposta = conexao.getresponse()
        return resposta.status == 200 and b'name="username"' in resposta.read(65536)
    except (OSError, http.client.HTTPException):
        return False
    finally:
        conexao.close()


def ciclo(ok, falhas, indisponivel, destino):
    falhas = 0 if ok else falhas + 1
    if indisponivel and ok:
        titulo = 'Recuperado · Acesso ao ZimaOS'
        texto = 'A página de login voltou a responder pela rede privada.'
        cor = 0x168754
    elif not indisponivel and falhas >= 3:
        titulo = 'Crítico · ZimaOS inacessível'
        texto = 'Três consultas consecutivas sem resposta válida. Confira o servidor, a aplicação e o Tailscale.'
        cor = 0xCF343E
    else:
        return falhas, indisponivel
    status, atraso = publicar(destino, titulo, texto, cor, datetime.now(timezone.utc))
    if status in (200, 204):
        return falhas, not ok
    print('Entrega externa pendente', status, flush=True)
    if atraso > 60:
        time.sleep(min(atraso - 60, 3600))
    return falhas, indisponivel


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('ip', type=ipaddress.IPv4Address)
    parser.add_argument('credencial', type=Path)
    parser.add_argument('estado', type=Path)
    args = parser.parse_args()
    if args.ip not in ipaddress.ip_network('100.64.0.0/10'):
        parser.error('Informe um IPv4 da rede privada Tailscale.')
    if args.estado.exists() and args.estado.read_text().strip() not in ('normal', 'falha'):
        parser.error('Use um arquivo de estado exclusivo.')
    anterior = args.estado.exists() and args.estado.read_text().strip() == 'falha'
    falhas = 0
    while True:
        destino = ler_destino(args.credencial)
        if not destino:
            parser.error('Arquivo de credencial ausente ou inválido.')
        falhas, atual = ciclo(disponivel(str(args.ip)), falhas, anterior, destino)
        if atual != anterior or not args.estado.exists():
            tmp = args.estado.with_name(args.estado.name + '.tmp')
            with tmp.open('x') as f:
                f.write('falha' if atual else 'normal')
            os.replace(tmp, args.estado)
        anterior = atual
        time.sleep(60)


if __name__ == '__main__':
    main()
