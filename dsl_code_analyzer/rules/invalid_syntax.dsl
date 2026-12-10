// Contoh DSL tidak valid (kurang END dan tipe BOOLEAN tidak didefinisikan)
CHECK FUNCTION hitung_diskon
    REQUIRE PARAMETER TYPE harga FLOAT
    REQUIRE RETURN TYPE BOOLEAN
