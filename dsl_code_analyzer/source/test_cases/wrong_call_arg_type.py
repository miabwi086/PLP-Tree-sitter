def hitung_diskon(harga: float, persen: int) -> float:
    potongan = harga * persen / 100.0
    return harga - potongan


def main():
    # Argumen 1 kirim INT (seharusnya FLOAT), argumen 2 kirim FLOAT (seharusnya INT)
    a = hitung_diskon(150000, 10.5)
    # Argumen 1 kirim STR (seharusnya FLOAT)
    b = hitung_diskon("150000", 10)
    return a
