#!/usr/bin/env python3
import socket, time, base64, re, struct, io, zipfile

HOST, PORT = "136.71.32.116", 6006
N1 = "101112131415161718191a1b1c1d1e1f"
N0 = "00000000000000000000000000000000"


def parse_logic(raw_zip):
    z = zipfile.ZipFile(io.BytesIO(raw_zip))
    data = z.read("logic-1-1")
    n = len(data) // 4
    s = [struct.unpack('<I', data[i*4:i*4+4])[0] for i in range(n)]
    rounds = []
    for r in range(12):
        base = r * 400
        if base + 330 >= len(s): break
        mid_hi = s[base+150]; mid_lo = s[base+330]
        ro = (mid_hi >> 6) & 0xFF
        t1hi = (mid_hi >> 15) & 0xFFFF
        droop_any = 1 if any((s[base+k] >> 14) & 1 for k in range(0, 400, 4)) else 0
        rounds.append((ro, droop_any, t1hi))
    ros = [r[0] for r in rounds]
    droops = sum(r[1] for r in rounds)
    t1s = set(r[2] for r in rounds)
    return ros, droops, t1s, len(s)


def main():
    s = socket.create_connection((HOST, PORT), timeout=10); s.settimeout(3.0)

    def recvq(w=4.0, q=0.5):
        buf=b""; end=time.time()+w
        while time.time()<end:
            try:
                d=s.recv(65536)
                if not d: break
                buf+=d; end=time.time()+q
            except socket.timeout: break
        return buf

    def send(c, w=4.0):
        s.sendall(c.encode()+b"\n"); return recvq(w)

    def ptag(resp):
        m=re.search(r"VALID\s+[0-9a-f]{32}\s+([0-9a-f]{32})", resp.decode('utf-8','replace'))
        return m.group(1) if m else None

    def probe():
        r=send("PROBE", 8.0).decode('utf-8','replace')
        m=re.search(r"PROBE_SR_B64\s+([A-Za-z0-9+/=]+)", r)
        if not m: return None, ("noprobe:"+r[:80])
        b=m.group(1); pad=(-len(b))%4
        try:
            raw=base64.b64decode(b+"="*pad)
            return parse_logic(raw), None
        except Exception as e:
            return None, "err:%s"%e

    print("BANNER:", recvq(5.0).decode('utf-8','replace')[:200].replace("\n"," | "))
    print("WRAPPED:", send("WRAPPED").decode('utf-8','replace').replace("\n"," | "))

    def eqset(h): return send("EQ %s"%h).decode('utf-8','replace').strip()

    def probe_raw():
        r=send("PROBE", 8.0).decode('utf-8','replace')
        m=re.search(r"PROBE_SR_B64\s+([A-Za-z0-9+/=]+)", r)
        if not m: return None
        b=m.group(1); pad=(-len(b))%4
        return base64.b64decode(b+"="*pad)

    print("\n### 0) EQ=0000 PROBE: 全サンプルの ro_acc 遷移(シリアル読み出し検出) ###")
    eqset("0000"); ptag(send("PLAY "+N1)); raw=probe_raw()
    if raw:
        z=zipfile.ZipFile(io.BytesIO(raw)); d=z.read("logic-1-1"); n=len(d)//4
        samp=[struct.unpack('<I',d[i*4:i*4+4])[0] for i in range(n)]
        seq=[]; prev=None
        for i,v in enumerate(samp):
            ro=(v>>6)&0xFF
            if ro!=prev: seq.append((i,ro)); prev=ro
        print(" distinct ro transitions:", seq[:60])
        # also full 32-bit distinct low-byte(non clk/t1) info: bits 1..14
        prev=None; seq2=[]
        for i,v in enumerate(samp):
            lo=v & 0x7FFF  # bits0..14 (clk,fin,rnd,ro,droop)
            if lo!=prev: seq2.append((i,hex(lo))); prev=lo
        print(" low15 transitions count:",len(seq2),"first:",seq2[:30])

    print("\n### A) EQ=0000, PLAY N1 を数回 + PROBE を繰り返し(indexが進むか) ###")
    eqset("0000")
    for k in range(4):
        t=ptag(send("PLAY "+N1))
        pr,err=probe()
        print(f" iter{k} tag={t} ro={pr[0] if pr else err} droops={pr[1] if pr else '-'} t1set={[hex(x) for x in pr[2]] if pr else '-'}")

    print("\n### B) 異なるnonceでro_accが変わるか ###")
    for n in [N0, N1, "ffffffffffffffffffffffffffffffff", "0123456789abcdef0123456789abcdef"]:
        t=ptag(send("PLAY "+n)); pr,err=probe()
        print(f" nonce={n[:8]}.. tag={t} ro={pr[0] if pr else err}")

    print("\n### C) EQ スイープ: round ro と droop閾値 ###")
    eqs=["0000","0001","0002","0004","0008","0010","0100","1000","8000","00ff","ff00","0f0f","ffff","5555","aaaa","1234","0003","0007","000f","001f"]
    for e in eqs:
        eqset(e); t=ptag(send("PLAY "+N1)); pr,err=probe()
        print(f" EQ={e} tag={t} ro={pr[0] if pr else err}")

    print("\n### D) fault を探す: 各EQで SHUFFLE 200 ###")
    for e in ["0000","ffff","7fff","3fff","1fff","0fff","00ff","000f"]:
        eqset(e); r=send("SHUFFLE 200",8.0).decode('utf-8','replace')
        m=re.search(r"STATS.*",r); print(f" EQ={e}: {m.group(0) if m else r[-100:]}")

    send("QUIT"); s.close()
    print("\n[done]")


if __name__=="__main__":
    main()


----------------

% python3 -I main.py
BANNER: ---------------------------------------------- |  | === SILICON WRAPPED 2026 // 081916 EDITION === | Top Artist: Lonny Breaux (wya bruh) | Top Track: Bend Ya | Minutes Oscillated: 38 min 19 sec (mostly watchi
WRAPPED: HELPER_DATA=8eb26e67fdec0fd907f30a69c4f4d1e826b33aad5261146abc588ca5 | WRAPPED_NONCE=5775e9712dda30b620aaec1f75e8c4eb | WRAPPED_CT=700adc34b86087377d4b9f9680787aafde0012a017688df95c3809d79af29d07 | WRAPPED_TAG=eeeeb0a152c899c6fede6b7f5c07917f | EQ=0000 | BUDGET=35000 | PROBE_BUDGET=50 | 

### 0) EQ=0000 PROBE: 全サンプルの ro_acc 遷移(シリアル読み出し検出) ###
 distinct ro transitions: [(0, 82)]
 low15 transitions count: 24 first: [(0, '0x1483'), (200, '0x1482'), (400, '0x1487'), (600, '0x1486'), (800, '0x148b'), (1000, '0x148a'), (1200, '0x148f'), (1400, '0x148e'), (1600, '0x1493'), (1800, '0x1492'), (2000, '0x1497'), (2200, '0x1496'), (2400, '0x149b'), (2600, '0x149a'), (2800, '0x149f'), (3000, '0x149e'), (3200, '0x14a3'), (3400, '0x14a2'), (3600, '0x14a7'), (3800, '0x14a6'), (4000, '0x14ab'), (4200, '0x14aa'), (4400, '0x14af'), (4600, '0x14ae')]

### A) EQ=0000, PLAY N1 を数回 + PROBE を繰り返し(indexが進むか) ###
 iter0 tag=173a36147ef3c764a8d3776e06b854cd ro=[82, 82, 82, 82, 82, 82, 82, 82, 82, 82, 82, 82] droops=0 t1set=['0xffff']
 iter1 tag=173a36147ef3c764a8d3776e06b854cd ro=[82, 82, 82, 82, 82, 82, 82, 82, 82, 82, 82, 82] droops=0 t1set=['0xffff']
 iter2 tag=173a36147ef3c764a8d3776e06b854cd ro=[82, 82, 82, 82, 82, 82, 82, 82, 82, 82, 82, 82] droops=0 t1set=['0xffff']
 iter3 tag=173a36147ef3c764a8d3776e06b854cd ro=[82, 82, 82, 82, 82, 82, 82, 82, 82, 82, 82, 82] droops=0 t1set=['0xffff']

### B) 異なるnonceでro_accが変わるか ###
 nonce=00000000.. tag=3e0987298b586ea30e9eb956efdc2164 ro=[82, 82, 82, 82, 82, 82, 82, 82, 82, 82, 82, 82]
 nonce=10111213.. tag=173a36147ef3c764a8d3776e06b854cd ro=[82, 82, 82, 82, 82, 82, 82, 82, 82, 82, 82, 82]
 nonce=ffffffff.. tag=abdbc00ee2af1e3d5a673f797bf7cb41 ro=[82, 82, 82, 82, 82, 82, 82, 82, 82, 82, 82, 82]
 nonce=01234567.. tag=2102d016ca82245586b08152c4f00389 ro=[82, 82, 82, 82, 82, 82, 82, 82, 82, 82, 82, 82]

### C) EQ スイープ: round ro と droop閾値 ###
 EQ=0000 tag=173a36147ef3c764a8d3776e06b854cd ro=[82, 82, 82, 82, 82, 82, 82, 82, 82, 82, 82, 82]
 EQ=0001 tag=173a36147ef3c764a8d3776e06b854cd ro=[82, 82, 82, 82, 82, 82, 82, 82, 82, 82, 82, 82]
 EQ=0002 tag=173a36147ef3c764a8d3776e06b854cd ro=[82, 82, 82, 82, 82, 82, 82, 82, 82, 82, 82, 82]
 EQ=0004 tag=173a36147ef3c764a8d3776e06b854cd ro=[82, 82, 82, 82, 82, 82, 82, 82, 82, 82, 82, 82]
 EQ=0008 tag=173a36147ef3c764a8d3776e06b854cd ro=[82, 82, 82, 82, 82, 82, 82, 82, 82, 82, 82, 82]
 EQ=0010 tag=173a36147ef3c764a8d3776e06b854cd ro=[82, 82, 82, 82, 82, 82, 82, 82, 82, 82, 82, 82]
 EQ=0100 tag=173a36147ef3c764a8d3776e06b854cd ro=[82, 83, 84, 85, 86, 87, 88, 89, 90, 91, 92, 93]
 EQ=1000 tag=173a36147ef3c764a8d3776e06b854cd ro=[82, 98, 114, 130, 146, 162, 178, 194, 210, 226, 242, 2]
 EQ=8000 tag=173a36147ef3c764a8d3776e06b854cd ro=[82, 210, 82, 210, 82, 210, 82, 210, 82, 210, 82, 210]
 EQ=00ff tag=173a36147ef3c764a8d3776e06b854cd ro=[82, 82, 82, 82, 82, 82, 82, 82, 82, 82, 82, 82]
 EQ=ff00 tag=173a36147ef3c764a8d3776e06b854cd ro=[82, 81, 80, 79, 78, 77, 76, 75, 74, 73, 72, 71]
 EQ=0f0f tag=173a36147ef3c764a8d3776e06b854cd ro=[82, 97, 112, 127, 142, 157, 172, 187, 202, 217, 232, 247]
 EQ=ffff tag=173a36147ef3c764a8d3776e06b854cd ro=[82, 81, 80, 79, 78, 77, 76, 75, 74, 73, 72, 71]
 EQ=5555 tag=173a36147ef3c764a8d3776e06b854cd ro=[82, 167, 252, 81, 166, 251, 80, 165, 250, 79, 164, 249]
 EQ=aaaa tag=173a36147ef3c764a8d3776e06b854cd ro=[82, 252, 166, 80, 250, 164, 78, 248, 162, 76, 246, 160]
 EQ=1234 tag=173a36147ef3c764a8d3776e06b854cd ro=[82, 100, 118, 136, 154, 172, 190, 208, 226, 244, 6, 24]
 EQ=0003 tag=173a36147ef3c764a8d3776e06b854cd ro=[82, 82, 82, 82, 82, 82, 82, 82, 82, 82, 82, 82]
 EQ=0007 tag=173a36147ef3c764a8d3776e06b854cd ro=[82, 82, 82, 82, 82, 82, 82, 82, 82, 82, 82, 82]
 EQ=000f tag=173a36147ef3c764a8d3776e06b854cd ro=[82, 82, 82, 82, 82, 82, 82, 82, 82, 82, 82, 82]
 EQ=001f tag=173a36147ef3c764a8d3776e06b854cd ro=[82, 82, 82, 82, 82, 82, 82, 82, 82, 82, 82, 82]

### D) fault を探す: 各EQで SHUFFLE 200 ###
 EQ=0000: STATS valid=200 fault=0 remaining=34771
 EQ=ffff: STATS valid=200 fault=0 remaining=34571
 EQ=7fff: STATS valid=200 fault=0 remaining=34371
 EQ=3fff: STATS valid=200 fault=0 remaining=34171
 EQ=1fff: STATS valid=200 fault=0 remaining=33971
 EQ=0fff: STATS valid=200 fault=0 remaining=33771
 EQ=00ff: STATS valid=200 fault=0 remaining=33571
 EQ=000f: STATS valid=200 fault=0 remaining=33371

[done]