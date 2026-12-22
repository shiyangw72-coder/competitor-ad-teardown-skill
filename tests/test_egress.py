"""Closed-loop gateway tests. No outside network or real credentials."""
import base64
import http.client
import json
import os
from pathlib import Path
import shutil
import socket
import ssl
import subprocess
import sys
import tempfile
import threading
import unittest
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"scripts"))
import egress
import inspect_assets as net
import lookup
import market

SITE="www.adsrepository.com"
URL="https://"+SITE+"/ads?platform=tiktok-ads&q=shoe&country=US"
FIXTURE="local%40test:p%40ss%3Aword@proxy.example:8181"
BASIC=base64.b64encode(b"local@test:p@ss:word")


class Selection(unittest.TestCase):
    def pick(self, **env):
        with patch.dict(os.environ,env,clear=True):
            return egress.select(SITE)

    def test_bare_host_port(self):
        item=self.pick(HTTPS_PROXY="proxy.example:8080")
        self.assertEqual((item.protocol,item.host,item.port),("http","proxy.example",8080))
        self.assertEqual(self.pick(HTTPS_PROXY="[::1]:8080").host,"::1")

    def test_auth_is_local_only(self):
        item=self.pick(https_proxy="https://"+FIXTURE)
        self.assertEqual(item.auth,(b"local@test",b"p@ss:word"))
        self.assertTrue(item.info()["authentication"])
        for token in ("local@test","word","proxy.example","8181"):
            self.assertNotIn(token,repr(item)+json.dumps(item.info()))

    def test_supported_schemes(self):
        for proto in ("socks5","socks5h","https","http"):
            self.assertEqual(self.pick(ALL_PROXY=proto+"://"+FIXTURE).protocol,proto)

    def test_fallback_only_if_no_https_setting(self):
        self.assertEqual(self.pick(https_proxy="unknown://invalid",ALL_PROXY="http://proxy.example").issue,"unsupported_scheme")
        self.assertEqual(self.pick(https_proxy="https://proxy.example",ALL_PROXY="http://other.example").protocol,"https")
        self.assertEqual(self.pick(ALL_PROXY="socks5h://proxy.example",no_proxy=".adsrepository.com").kind,"no_proxy")

    def test_lowercase_wins_in_case_sensitive_environment(self):
        # Windows folds names in os.environ. A plain dict models distinct POSIX keys.
        env = {"https_proxy": "https://proxy.example", "HTTPS_PROXY": "http://other.example"}
        with patch.object(egress.os, "environ", env):
            self.assertEqual(egress.select(SITE).protocol, "https")

    def test_bad_settings_never_connect(self):
        for bad in ["proxy.example","http://proxy.example:0","http://bad%2fname:90","http://u@pw@a:80",
                    "http://a:99/a","https://us%3Aer:p@a","socks5://u:@a","https://user:%ff%0d@a",
                    "http://a:999999","http://a:#","file:///tmp/proxy","pac://example.org/path"]:
            with self.subTest(bad=bad):
                route=self.pick(HTTPS_PROXY=bad)
                self.assertEqual(route.kind,"unsupported_proxy")
                self.assertTrue(route.issue)

    def test_legacy_media_not_opted_in(self):
        with patch.dict(os.environ,{"https_proxy":"http://"+FIXTURE},clear=True):
            with patch("socket.create_connection",side_effect=AssertionError), self.assertRaises(ValueError):
                net.fetch(URL,"landing",(SITE,),origin=SITE)

    def test_restricted_hosts_and_origin(self):
        item=self.pick(HTTPS_PROXY="http://"+FIXTURE)
        for url,host in (("https://other.example/","other.example"),(URL,"ads.tiktok.com")):
            with patch("socket.create_connection",side_effect=AssertionError),self.assertRaises(ValueError):
                net.fetch(url,"landing",(host,),origin=host,market_route=item)

    def test_no_leak_and_no_direct_retry(self):
        req=lookup.Requests(market_mode=True)
        with patch.dict(os.environ,{"HTTPS_PROXY":"https://"+FIXTURE},clear=True):
            def fail():
                raise OSError("Tunnel connection failed: 407 "+FIXTURE)
            req.get("facebook",SITE,"search",fail)
            req.get("tiktok",SITE,"search",lambda:self.fail("retried"))
        diag=market.diagnose(req,"unavailable",["facebook","tiktok"],{})
        self.assertIn("egress_refused",diag["codes"])
        self.assertTrue(diag["network"][SITE]["authentication"])
        for token in ("p%40ss","local","proxy.example","8181",BASIC.decode()):
            self.assertNotIn(token,json.dumps(diag))

    def test_socks_local_dns_checks_ip(self):
        route=self.pick(HTTPS_PROXY="socks5://proxy.example")
        with patch("socket.getaddrinfo",return_value=[(None,None,None,None,("127.0.0.1",443))]), \
             patch("socket.create_connection",side_effect=AssertionError),self.assertRaises(ValueError):
            net.fetch(URL,"landing",(SITE,),origin=SITE,market_route=route)


def read_headers(sock):
    data=b""
    while b"\r\n\r\n" not in data and len(data)<65536:
        part=sock.recv(4096)
        if not part:
            raise EOFError
        data+=part
    return data


@unittest.skipUnless(shutil.which("openssl"),"Local TLS fixtures require the openssl command")
class LocalTLS(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        folder=tempfile.TemporaryDirectory()
        cls.addClassCleanup(folder.cleanup)
        cert,key=[Path(folder.name)/n for n in ("cert.pem","key.pem")]
        cfg=Path(folder.name)/"req.cnf"
        cfg.write_text("[req]\ndistinguished_name=dn\nprompt=no\nx509_extensions=ext\n"
            "[dn]\nCN=proxy.example\n[ext]\nsubjectAltName=DNS:proxy.example,DNS:"+SITE+"\n"
            "basicConstraints=critical,CA:TRUE\n",encoding="ascii")
        subprocess.run(["openssl","req","-newkey","rsa:2048","-x509","-nodes","-sha256",
                        "-days","1","-keyout",str(key),"-out",str(cert),"-config",str(cfg)],
                        check=True,stdout=subprocess.DEVNULL,stderr=subprocess.PIPE,timeout=30)
        cls.server=ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        cls.server.load_cert_chain(str(cert),str(key))
        cls.client=ssl.create_default_context(cafile=str(cert))

    def inner(self,sock):
        # The independent test endpoint sees only the GET after TLS.
        rx,tx=ssl.MemoryBIO(),ssl.MemoryBIO()
        stream=self.server.wrap_bio(rx,tx,server_side=True)
        def step(op,*args):
            while True:
                try:
                    return op(*args)
                except ssl.SSLWantReadError:
                    pass
                finally:
                    if tx.pending:
                        sock.sendall(tx.read())
                data=sock.recv(65536)
                if not data:
                    raise EOFError
                rx.write(data)
        step(stream.do_handshake)
        request=b""
        while b"\r\n\r\n" not in request:
            request+=step(stream.read,4096)
        self.assertIn(b"GET /ads?",request)
        self.assertIn(b"Host: "+SITE.encode(),request)
        for secret in (b"authorization:",b"cookie:",b"x-api-key:",BASIC.lower(),b"p@ss",b"proxy.example"):
            self.assertNotIn(secret,request.lower())
        step(stream.write,b"HTTP/1.1 200 OK\r\nConnection: close\r\nContent-Type: text/html\r\nContent-Length: 4\r\n\r\ngood")

    def exchange(self,protocol,deny=False,wrong_host=False):
        address=protocol+"://"+FIXTURE
        if wrong_host:
            address=address.replace("proxy.example","wrong.example")
        client,peer=socket.socketpair()
        client.settimeout(5)
        peer.settimeout(5)
        failures=[]
        def respond():
            sock=peer
            try:
                if protocol=="https":
                    sock=self.server.wrap_socket(sock,server_side=True)
                if protocol.startswith("socks"):
                    self.assertEqual(egress._exact(sock,4),b"\x05\x02\x00\x02")
                    sock.sendall(b"\x05\x02")
                    expected=b"\x01\x0alocal@test\x09p@ss:word"
                    self.assertEqual(egress._exact(sock,len(expected)),expected)
                    sock.sendall(b"\x01\x01" if deny else b"\x01\x00")
                    if deny:
                        return
                    target=bytes([3,len(SITE)])+SITE.encode() if protocol=="socks5h" else b"\x01\x08\x08\x08\x08"
                    expected=b"\x05\x01\x00"+target+b"\x01\xbb"
                    self.assertEqual(egress._exact(sock,len(expected)),expected)
                    sock.sendall(b"\x05\x00\x00\x01"+bytes(6))
                else:
                    msg=read_headers(sock)
                    self.assertTrue(msg.startswith(b"CONNECT "+SITE.encode()+b":443 "))
                    self.assertIn(b"Proxy-Authorization: Basic "+BASIC+b"\r\n",msg)
                    self.assertNotIn(b"q=shoe",msg)
                    if deny:
                        sock.sendall(b"HTTP/1.1 407 Refused\r\n\r\n")
                        return
                    sock.sendall(b"HTTP/1.1 200 OK\r\n\r\n")
                self.inner(sock)
            except BaseException as exc:
                if not (wrong_host and isinstance(exc,(ssl.SSLError,ConnectionError))):
                    failures.append(exc)
            finally:
                sock.close()
        gateway=threading.Thread(target=respond,daemon=True)
        gateway.start()
        try:
            with patch.dict(os.environ,{"HTTPS_PROXY":address},clear=True), \
                 patch("ssl.create_default_context",return_value=self.client), \
                 patch("socket.create_connection",return_value=client) as connect, \
                 patch("socket.getaddrinfo",return_value=[(None,None,None,None,("8.8.8.8",443))]) as dns:
                req=lookup.Requests(market_mode=True)
                data=req.get("facebook",SITE,"search",
                    lambda:market.get(SITE,URL.split(SITE)[1],req.proxy(SITE,False)))
                connect.assert_called_once()
                self.assertEqual(dns.call_count,int(protocol=="socks5"))
                if deny or wrong_host:
                    diag=market.diagnose(req,"unavailable",["facebook"],{})
                    self.assertIn("tls" if wrong_host else "egress_refused",diag["codes"])
                    self.assertIn(SITE,req.stopped)
                else:
                    self.assertEqual(data,"good",req.log)
        finally:
            client.close()
            gateway.join(timeout=6)
            self.assertFalse(gateway.is_alive())
            if failures:
                raise failures[0]

    def test_authenticated_http(self):
        self.exchange("http")

    def test_verified_tls_over_tls(self):
        self.exchange("https")

    def test_socks5_remote_dns(self):
        self.exchange("socks5h")

    def test_socks5_local_dns(self):
        self.exchange("socks5")

    def test_http_rejected(self):
        self.exchange("http",deny=True)

    def test_socks_auth_rejected(self):
        self.exchange("socks5h",deny=True)

    def test_wrong_gateway_cert(self):
        self.exchange("https",wrong_host=True)
