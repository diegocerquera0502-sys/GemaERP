import sqlite3
import os
from fastapi.testclient import TestClient
from main import app

client = TestClient(app)
OK, FAIL, INFO = "[OK]", "[FAIL]", "[INFO]"
SEP = "-" * 65

def get_auth_headers():
    response = client.post("/auth/login", json={"username": "ADMIN", "password": "admin123"})
    token = response.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}

def run_tests():
    print(SEP)
    print("  GEMA ERP - VALIDACIÓN DE PEDIDOS DE MESA, COCINA Y FACTURACIÓN")
    print(SEP)
    
    headers = get_auth_headers()
    
    # 1. Crear un producto de comida para ordenar: Pizza Margarita
    print("1. Registrando Pizza Margarita en el catálogo...")
    r_prod = client.post("/productos", json={
        "sku": "FOOD-PIZ-001",
        "referencia": "PIZZA-MARG",
        "nombre": "PIZZA MARGARITA FAMILIAR",
        "descripcion": "PIZZA CON QUESO Y TOMATE",
        "color": "GENERAL",
        "talla": "UNICA",
        "precio_venta": 35000.00,
        "costo_promedio": 12000.00,
        "tipo_item": "PRODUCTO_TERMINADO"
    }, headers=headers)
    assert r_prod.status_code == 200, f"Error al crear Pizza: {r_prod.text}"
    print(f"  {OK} Pizza registrada con éxito")

    # Obtener ID del producto
    conn = sqlite3.connect("database/gemaerp.db")
    cur = conn.cursor()
    cur.execute("SELECT id FROM productos WHERE sku='FOOD-PIZ-001'")
    id_pizza = cur.fetchone()[0]

    # 2. Tomar pedido desde la tablet para la Mesa 4
    print("2. Simulando mesera tomando pedido para Mesa 4...")
    r_order = client.post("/pedidos/mesas", json={
        "mesa": "Mesa 4",
        "items": [
            {
                "id_producto": id_pizza,
                "cantidad": 2.0,
                "precio_unitario": 35000.00,
                "notas": "Sin albahaca, bien dorada"
            }
        ],
        "observaciones": "Cliente habitual"
    }, headers=headers)
    assert r_order.status_code == 200, f"Error al crear pedido: {r_order.text}"
    print(f"  {OK} Pedido de mesa enviado a la cocina")

    # Obtener ID de la comanda de mesa
    cur.execute("SELECT id, estado, total FROM pedidos_mesas WHERE mesa='Mesa 4' AND estado='PENDIENTE'")
    pedido_raw = cur.fetchone()
    assert pedido_raw is not None, "El pedido de mesa no fue guardado."
    id_pedido = pedido_raw[0]
    total_pedido = float(pedido_raw[2])
    assert total_pedido == 70000.00
    print(f"  {OK} Pedido ID {id_pedido} verificado en base de datos (Total: $70,000.00)")

    # 3. Consultar pedidos activos para cocina
    print("3. Verificando que la cocina vea el pedido activo...")
    r_activos = client.get("/pedidos/mesas/activos", headers=headers)
    activos = r_activos.json()
    match = next((o for o in activos if o["id"] == id_pedido), None)
    assert match is not None
    assert match["estado"] == "PENDIENTE"
    assert match["items"][0]["notas"] == "Sin albahaca, bien dorada"
    print(f"  {OK} Cocina visualiza el pedido correctamente con las notas de cocina")

    # 4. Marcar plato de cocina como LISTO
    print("4. Simulando cocinero terminando la preparación del plato...")
    id_detalle = match["items"][0]["id"]
    r_item_state = client.post(f"/pedidos/mesas/{id_pedido}/items/{id_detalle}/estado", json={
        "estado_item": "LISTO"
    }, headers=headers)
    assert r_item_state.status_code == 200
    print(f"  {OK} Plato marcado como listo en la cocina")

    # Verificar que el estado general cambió a LISTO automáticamente
    cur.execute("SELECT estado FROM pedidos_mesas WHERE id = ?", (id_pedido,))
    estado_mesa = cur.fetchone()[0]
    assert estado_mesa == 'LISTO'
    print(f"  {OK} Estado general de Mesa 4 actualizado automáticamente a: {estado_mesa}")

    # 5. Cargar pedido de mesa en caja y facturar (POS checkout)
    print("5. Simulando cajero cargando la Mesa 4 y facturando en el POS...")
    
    # Crear stock en bodega para poder facturar (evitar error de existencias negativas)
    cur.execute("INSERT OR REPLACE INTO existencias (id_producto, id_bodega, cantidad) VALUES (?, 1, 10.0)", (id_pizza,))
    conn.commit()

    # Abrir caja para el usuario vendedor
    r_caja = client.post("/ventas/caja/abrir", json={
        "id_usuario": 1,
        "monto_apertura": 50000.00
    }, headers=headers)
    assert r_caja.status_code == 200, f"Error al abrir caja: {r_caja.text}"
    print(f"  {OK} Turno de caja abierto correctamente")

    # Ejecutar checkout
    r_sale = client.post("/ventas", json={
        "id_cliente": 1,
        "id_usuario_vende": 1,
        "medio_pago": "EFECTIVO",
        "items": [
            {
                "id_producto": id_pizza,
                "cantidad": 2.0,
                "precio_venta_unitario": 35000.00,
                "porcentaje_iva": 19.0,
                "id_bodega": 1
            }
        ],
        "observaciones": "Pago en efectivo",
        "id_pedido_mesa": id_pedido
    }, headers=headers)
    assert r_sale.status_code == 200, f"Error al procesar venta: {r_sale.text}"
    print(f"  {OK} Venta cobrada con éxito en el POS")

    # 6. Comprobar que la mesa se liberó (estado FACTURADO)
    print("6. Comprobando liberación de Mesa 4...")
    cur.execute("SELECT estado FROM pedidos_mesas WHERE id = ?", (id_pedido,))
    estado_final = cur.fetchone()[0]
    assert estado_final == 'FACTURADO'
    print(f"  {OK} Mesa 4 liberada correctamente (Estado final: {estado_final})")

    # 7. Limpieza
    cur.execute("DELETE FROM pedidos_mesas_detalle WHERE id_pedido = ?", (id_pedido,))
    cur.execute("DELETE FROM pedidos_mesas WHERE id = ?", (id_pedido,))
    cur.execute("DELETE FROM existencias WHERE id_producto = ?", (id_pizza,))
    cur.execute("DELETE FROM productos WHERE id = ?", (id_pizza,))
    conn.commit()
    conn.close()

    print(SEP)
    print("  VALIDACIÓN EXITOSA - PEDIDOS DE MESA, KDS Y POS INTEGRADOS AL 100%")
    print(SEP)

if __name__ == "__main__":
    run_tests()
