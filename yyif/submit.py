#!/usr/bin/env python3
# python3 submit.py [proof.json] [host] [port]
import hashlib, socket, sys, time

PROOF = sys.argv[1] if len(sys.argv) > 1 else "proof.json"
HOST = sys.argv[2] if len(sys.argv) > 2 else "136.71.32.116"
PORT = int(sys.argv[3]) if len(sys.argv) > 3 else 6001

proof = open(PROOF).read()
s = socket.create_connection((HOST, PORT), timeout=30)
banner = s.recv(8192).decode(errors="replace")
print("=== banner ==="); print(banner)

try:
    challenge = banner.split("SHA256(")[1].split(" + N)")[0].strip()
except Exception:
    import re; challenge = re.findall(r"[0-9a-fA-F]{16,}", banner)[-1]
print("challenge =", challenge)

t0 = time.time(); nonce = 0
while int.from_bytes(hashlib.sha256((challenge + str(nonce)).encode()).digest(), "big") >> (256 - 20):
    nonce += 1

print(f"nonce = {nonce}  (PoW {time.time()-t0:.1f}s)")
s.sendall(f"{challenge}:{nonce}:{proof}\nEND_PROOF\n".encode())
s.settimeout(30); chunks = []
try:
    while True:
        d = s.recv(65536)
        if not d: break
        chunks.append(d)
except socket.timeout: pass
print("=== response ==="); print(b"".join(chunks).decode(errors="replace"))
