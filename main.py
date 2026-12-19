from pwn import *
import hashlib, secrets, json
from sympy import nextprime
from ecdsa import SECP256k1
from fpylll import IntegerMatrix, LLL, BKZ

HOST, PORT = "136.71.32.116", 6003

Pmod = 2**256 - 2**32 - 977
Nord = SECP256k1.order
gen = SECP256k1.generator
Gpt = (int(gen.x()), int(gen.y()))


def add(aa, bb):
    if aa is None:
        return bb
    if bb is None:
        return aa
    if aa[0] == bb[0] and (aa[1] + bb[1]) % Pmod == 0:
        return None
    if aa == bb:
        slope = 3 * aa[0] * aa[0] * pow(2 * aa[1], -1, Pmod) % Pmod
    else:
        slope = (bb[1] - aa[1]) * pow(bb[0] - aa[0], -1, Pmod) % Pmod
    xx = (slope * slope - aa[0] - bb[0]) % Pmod
    yy = (slope * (aa[0] - xx) - aa[1]) % Pmod
    return (xx, yy)


def mul(scalar, point):
    acc = None
    while scalar:
        if scalar & 1:
            acc = add(acc, point)
        point = add(point, point)
        scalar >>= 1
    return acc


def hash_to_int(*parts):
    text = "|".join(map(str, parts)).encode()
    return int.from_bytes(hashlib.sha256(text).digest(), "big") % Nord


def digitsum(num):
    total = 0
    while num:
        total += num % 10
        num //= 10
    return total


primes = set()
for exp in range(1, 190):
    for base in range(exp + 1, 4000):
        val = base ** exp
        if digitsum(val) + exp == base:
            primes.add(int(nextprime(val)))
        if base - exp > 9 * len(str(val)):
            break

primes = sorted(primes)
log.info("primes=%d" % len(primes))

conn = remote(HOST, PORT)
banner = conn.recvuntil(b"> ").decode()
youkey = int(banner.split("your private key = ")[1].split("\n")[0])
gpk = eval(banner.split("guardian pk = ")[1].split("\n")[0])
order = banner.split("release order = ")[1].split("\n")[0].strip()

conn.sendline(b"users")
udata = json.loads(conn.recvuntil(b"> ").decode().splitlines()[0])
pubkey = {name: tuple(info["pk"]) for name, info in udata.items()}

conn.sendline(b"vote")
conn.sendlineafter(b"name: ", b"you")
conn.sendlineafter(b"key: ", str(youkey).encode())
conn.sendlineafter(b"yes/no: ", b"yes")
conn.recvuntil(b"> ")

conn.sendline(b"ledger")
blocks = json.loads(conn.recvuntil(b"> ").decode().splitlines()[0])
mine = [blk for blk in blocks if blk["voter"] == "you"][0]
my_e = hash_to_int(
    tuple(mine["R"]), pubkey["you"], mine["proposal"], tuple(mine["ballot"])
)
my_r = (mine["s"] - my_e * youkey) % Nord


dval = None
for prime1 in primes:
    for prime2 in primes:
        if prime1 == prime2:
            continue
        try:
            cand = pow(65537, -1, (prime1 - 1) * (prime2 - 1))
        except ValueError:
            continue
        if hash_to_int(cand, pubkey["you"][0], mine["height"]) == my_r:
            dval = cand
            break
    if dval is not None:
        break

log.info("d bits=%d" % dval.bit_length())


# recover each voter's secret key from their proposal-1 signature
keys = {}
for name in ("alice", "bob", "carol"):
    blk = [b for b in blocks if b["voter"] == name and b["proposal"] == 1][0]
    sig_e = hash_to_int(
        tuple(blk["R"]), pubkey[name], blk["proposal"], tuple(blk["ballot"])
    )
    nonce = hash_to_int(dval, pubkey[name][0], blk["height"])
    keys[name] = (blk["s"] - nonce) * pow(sig_e, -1, Nord) % Nord
    assert mul(keys[name], Gpt) == pubkey[name]

for name in ("alice", "bob", "carol"):
    conn.sendline(b"vote")
    conn.sendlineafter(b"name: ", name.encode())
    conn.sendlineafter(b"key: ", str(keys[name]).encode())
    conn.sendlineafter(b"yes/no: ", b"yes")
    conn.recvuntil(b"> ")

# collect biased-nonce Guardian checkpoints
es = []
ss = []
for _ in range(90):
    conn.sendline(b"checkpoint")
    chk = json.loads(conn.recvuntil(b"> ").decode().splitlines()[0])
    es.append(hash_to_int("checkpoint", tuple(chk["R"]), gpk, chk["head"]))
    ss.append(chk["s"])

# solve the hidden number problem for the Guardian key via lattice reduction
bound = 1 << 250
count = len(es)
dim = count + 2
mat = IntegerMatrix(dim, dim)
for i in range(count):
    mat[i, i] = Nord
    mat[count, i] = es[i] * Nord
    mat[count + 1, i] = ss[i] * Nord
mat[count, count] = bound
mat[count + 1, count + 1] = bound * Nord

LLL.reduction(mat)
BKZ.reduction(mat, BKZ.Param(block_size=20))

guardkey = None
einv = pow(es[0], -1, Nord)
for row in range(dim):
    if mat[row, 0] % Nord == 0:
        kzero = abs(mat[row, 0] // Nord)
        for cand in (
            (ss[0] - kzero) * einv % Nord,
            (ss[0] + kzero) * einv % Nord
        ):
            if mul(cand, Gpt) == gpk:
                guardkey = cand
    if mat[row, count] % bound == 0:
        for sign in (1, -1):
            cand = sign * (mat[row, count] // bound) % Nord
            if mul(cand, Gpt) == gpk:
                guardkey = cand

if guardkey is None:
    log.error("HNP failed")
log.info("guardian key recovered")

# forge the release signature and claim the flag
nonce = secrets.randbelow(Nord - 1) + 1
Rpt = mul(nonce, Gpt)
sig = (nonce + hash_to_int("release", Rpt, gpk, order) * guardkey) % Nord

conn.sendline(b"release")
conn.sendlineafter(b"R.x: ", str(Rpt[0]).encode())
conn.sendlineafter(b"R.y: ", str(Rpt[1]).encode())
conn.sendlineafter(b"s: ", str(sig).encode())
print(conn.recvall(timeout=4).decode())
