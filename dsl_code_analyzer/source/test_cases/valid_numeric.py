def hitung_diskon(harga: float, persen: int) -> float:
    potongan = harga * persen / 100.0
    return harga - potongan


def main():
    hasil = hitung_diskon(150000.0, 10)
    return hasil
