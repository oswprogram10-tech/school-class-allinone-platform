"""Explicit local TLS configuration; never installs trust or disables verification."""
import os
import ssl


def enabled():
    cert,key=os.environ.get('CLASSROOM_TLS_CERT'),os.environ.get('CLASSROOM_TLS_KEY')
    if bool(cert)!=bool(key):raise ValueError('HTTPS 인증서와 개인키 경로를 모두 설정해 주세요.')
    return bool(cert and key)


def server_context():
    if not enabled():return None
    context=ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.minimum_version=ssl.TLSVersion.TLSv1_2
    context.load_cert_chain(os.environ['CLASSROOM_TLS_CERT'],os.environ['CLASSROOM_TLS_KEY'])
    return context


def client_context():
    if not enabled():return None
    return ssl.create_default_context(cafile=os.environ.get('CLASSROOM_TLS_CA') or None)


def protocol():
    return 'https' if enabled() else 'http'


def secure_request(handler):
    connection=getattr(handler,'connection',None)
    return isinstance(connection,ssl.SSLSocket)
