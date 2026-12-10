def hitung_diskon(harga: float, persen: int) -> int:
    potongan = harga * persen // 100
    return int(harga - potongan)


def main():
    hasil = hitung_diskon(150000.0, 10)
    return hasil
