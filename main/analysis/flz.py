"""FastLZ compressed length as OP Mainnet's Fjord fee rule computes it (op-geth core/types/rollup_cost.go,
FlzCompressLen, itself a port of Solady's LibZip.flzCompress). Used to check the size estimate that the OP Mainnet
model applies to signature bytes (analysis/op_fastlz_check.py)."""


def flz_compress_len(ib: bytes) -> int:
    n = 0
    ht = [0] * 8192
    L = len(ib)

    def u24(i):
        return ib[i] | (ib[i + 1] << 8) | (ib[i + 2] << 16)

    def cmp(p, q, e):
        l = 0
        e -= q
        while l < e:
            if ib[p + l] != ib[q + l]:
                e = 0
            l += 1
        return l

    def literals(r):
        nonlocal n
        n += 0x21 * (r // 0x20)
        r %= 0x20
        if r != 0:
            n += r + 1

    def match(l):
        nonlocal n
        l -= 1
        n += 3 * (l // 262)
        n += 3 if l % 262 >= 6 else 2

    def hsh(v):
        return ((2654435769 * v) >> 19) & 0x1fff

    def set_next_hash(ip):
        ht[hsh(u24(ip))] = ip
        return ip + 1

    a = 0
    ip_limit = L - 13 if L >= 13 else 0
    ip = a + 2
    while ip < ip_limit:
        r = d = 0
        while True:
            s = u24(ip)
            h = hsh(s)
            r = ht[h]
            ht[h] = ip
            d = ip - r
            if ip >= ip_limit:
                break
            ip += 1
            if d <= 0x1fff and s == u24(r):
                break
        if ip >= ip_limit:
            break
        ip -= 1
        if ip > a:
            literals(ip - a)
        l = cmp(r + 3, ip + 3, ip_limit + 9)
        match(l)
        ip = set_next_hash(set_next_hash(ip + l))
        a = ip
    literals(L - a)
    return n


if __name__ == "__main__":
    import os
    for k in (1000, 4400, 6100):
        x = os.urandom(k)
        print(k, flz_compress_len(x), flz_compress_len(bytes(k)))
