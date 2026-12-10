// Aturan DSL untuk memeriksa tipe numerik int/float pada
// simple_order_management.py (student_code.py).

// Baris 52 (mypy: arg-type) -> order.calculate_tax("0.11") padahal tax_rate: float
CHECK FUNCTION Order.calculate_tax
    REQUIRE PARAMETER TYPE tax_rate FLOAT
    REQUIRE RETURN TYPE FLOAT
    REQUIRE CALL ARGUMENT 1 TYPE FLOAT
END

// Baris 48 (sesuai) -> order.apply_discount(discount) dengan discount: float
CHECK FUNCTION Order.apply_discount
    REQUIRE PARAMETER TYPE percentage FLOAT
    REQUIRE RETURN TYPE FLOAT
    REQUIRE CALL ARGUMENT 1 TYPE FLOAT
END

// Baris 99, 100 (sesuai) -> order.add_item(product1, 1), order.add_item(product2, 2)
CHECK FUNCTION Order.add_item
    REQUIRE PARAMETER TYPE quantity INT
    REQUIRE CALL ARGUMENT 2 TYPE INT
END

// Baris 94, 95 (lolos mypy, ditolak ketat DSL) -> Product(..., 7500000) & Product(..., 150000) bertipe INT padahal price: float
CHECK FUNCTION Product
    REQUIRE PARAMETER TYPE product_id INT
    REQUIRE PARAMETER TYPE name STR
    REQUIRE PARAMETER TYPE price FLOAT
    REQUIRE CALL ARGUMENT 3 TYPE FLOAT
END

// Baris 102 (lolos mypy, ditolak ketat DSL) -> service.process_order(order, 10) bertipe INT padahal discount: float
CHECK FUNCTION OrderService.process_order
    REQUIRE PARAMETER TYPE discount FLOAT
    REQUIRE CALL ARGUMENT 2 TYPE FLOAT
END
