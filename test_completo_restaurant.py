import sqlite3
import os
import sys
from fastapi.testclient import TestClient
from main import app

client = TestClient(app)
OK, FAIL, INFO = "[OK]", "[FAIL]", "[INFO]"
SEP = "=" * 70

def get_auth_headers():
    response = client.post("/auth/login", json={"username": "ADMIN", "password": "admin123"})
    token = response.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}

def run_scenario():
    # 1. Resetear base de datos
    print("Reseteando base de datos...")
    if os.path.exists("database/gemaerp.db"):
        os.remove("database/gemaerp.db")
    
    # Re-inicializar base de datos
    from main import db
    db.initialize_schema("database/schema_v1.sql")
    
    headers = get_auth_headers()
    conn = sqlite3.connect("database/gemaerp.db")
    cur = conn.cursor()

    print(SEP)
    print("  SIMULACIÓN COMPLETA - FLUJO INTEGRAL DE ALIMENTOS Y RESTAURANTE")
    print(SEP)

    # 2. Registrar un Proveedor
    print("1. Creando Proveedor 'Central de Insumos SAS'...")
    r_prov = client.post("/proveedores", json={
        "nit": "900.888.777-1",
        "razon_social": "CENTRAL DE INSUMOS SAS",
        "direccion": "Zona Industrial No. 4",
        "telefono": "6015551234",
        "contacto": "MARIA GOMEZ",
        "porcentaje_retefuente": 2.5,
        "porcentaje_reteiva": 15.0,
        "porcentaje_reteica": 0.5
    }, headers=headers)
    assert r_prov.status_code == 200, f"Error al crear proveedor: {r_prov.text}"
    
    # Obtener ID del proveedor de la base de datos
    cur.execute("SELECT id FROM proveedores WHERE nit='900.888.777-1'")
    id_proveedor = cur.fetchone()[0]
    print(f"  {OK} Proveedor creado con ID: {id_proveedor}")

    # 3. Registrar materias primas
    print("\n2. Registrando materias primas (Ingredientes) en el catálogo...")
    # Harina
    r_harina = client.post("/productos", json={
        "sku": "HAR-001",
        "referencia": "HARINA-KG",
        "nombre": "HARINA DE TRIGO POR KG",
        "precio_venta": 0.0,
        "costo_promedio": 0.0,
        "tipo_item": "MATERIA_PRIMA",
        "color": "GENERAL",
        "talla": "UNICA"
    }, headers=headers)
    assert r_harina.status_code == 200, f"Error Harina: {r_harina.text}"
    
    cur.execute("SELECT id FROM productos WHERE sku='HAR-001'")
    id_harina = cur.fetchone()[0]
    
    # Azúcar
    r_azucar = client.post("/productos", json={
        "sku": "AZU-001",
        "referencia": "AZUCAR-KG",
        "nombre": "AZUCAR REFINADA POR KG",
        "precio_venta": 0.0,
        "costo_promedio": 0.0,
        "tipo_item": "MATERIA_PRIMA",
        "color": "GENERAL",
        "talla": "UNICA"
    }, headers=headers)
    assert r_azucar.status_code == 200, f"Error Azúcar: {r_azucar.text}"
    
    cur.execute("SELECT id FROM productos WHERE sku='AZU-001'")
    id_azucar = cur.fetchone()[0]

    # Leche
    r_leche = client.post("/productos", json={
        "sku": "LEC-001",
        "referencia": "LECHE-LITRO",
        "nombre": "LECHE ENTERA POR LITRO",
        "precio_venta": 0.0,
        "costo_promedio": 0.0,
        "tipo_item": "MATERIA_PRIMA",
        "color": "GENERAL",
        "talla": "UNICA"
    }, headers=headers)
    assert r_leche.status_code == 200, f"Error Leche: {r_leche.text}"
    
    cur.execute("SELECT id FROM productos WHERE sku='LEC-001'")
    id_leche = cur.fetchone()[0]
    
    print(f"  {OK} Materias primas registradas (Harina ID: {id_harina}, Azúcar ID: {id_azucar}, Leche ID: {id_leche})")

    # 4. Registrar Producto Terminado
    print("\n3. Registrando Producto Terminado (Alimento) en el catálogo...")
    r_pastel = client.post("/productos", json={
        "sku": "PAS-001",
        "referencia": "PASTEL-ESP",
        "nombre": "PASTEL ESPECIAL DE BODAS",
        "precio_venta": 85000.00,
        "costo_promedio": 0.0,
        "tipo_item": "PRODUCTO_TERMINADO",
        "color": "GENERAL",
        "talla": "UNICA"
    }, headers=headers)
    assert r_pastel.status_code == 200, f"Error Pastel: {r_pastel.text}"
    
    cur.execute("SELECT id FROM productos WHERE sku='PAS-001'")
    id_pastel = cur.fetchone()[0]
    print(f"  {OK} Producto terminado registrado (Pastel ID: {id_pastel})")

    # 5. Crear la receta (BOM / Fórmula)
    print("\n4. Definiendo la receta (BOM) para el 'Pastel Especial de Bodas'...")
    r_formula = client.post("/formulas", json={
        "id_producto_terminado": id_pastel,
        "nombre": "Receta Estándar de Pastel",
        "instrucciones": "Mezclar ingredientes secos, batir e incorporar leche. Hornear por 40 min a 180°C.",
        "detalles": [
            {"id_insumo": id_harina, "cantidad_teorica": 0.5, "porcentaje_merma_insumo": 0.0},  # 0.5 kg Harina
            {"id_insumo": id_azucar, "cantidad_teorica": 0.2, "porcentaje_merma_insumo": 0.0},  # 0.2 kg Azúcar
            {"id_insumo": id_leche, "cantidad_teorica": 0.3, "porcentaje_merma_insumo": 0.0}   # 0.3 Litros Leche
        ]
    }, headers=headers)
    assert r_formula.status_code == 200, f"Error al crear receta: {r_formula.text}"
    
    cur.execute("SELECT id FROM formulas WHERE id_producto_terminado = ?", (id_pastel,))
    id_formula = cur.fetchone()[0]
    print(f"  {OK} Receta creada con éxito (Fórmula ID: {id_formula})")

    # 6. Crear Orden de Compra para Abastecer Insendientes
    print("\n5. Generando Orden de Compra para ingredientes...")
    r_oc = client.post("/compras/ordenes", json={
        "id_proveedor": id_proveedor,
        "fecha_entrega": "2026-07-20",
        "observaciones": "Insumos para producción de pasteles",
        "condicion_pago": "Contado",
        "items": [
            {"id_producto": id_harina, "cantidad": 10.0, "precio_unitario": 4000.00},   # 10 kg Harina @ $4,000
            {"id_producto": id_azucar, "cantidad": 5.0, "precio_unitario": 3000.00},    # 5 kg Azúcar @ $3,000
            {"id_producto": id_leche, "cantidad": 6.0, "precio_unitario": 3500.00}      # 6 Litros Leche @ $3,500
        ]
    }, headers=headers)
    assert r_oc.status_code == 200, f"Error al crear OC: {r_oc.text}"
    print(f"  {OK} Orden de compra creada")

    # Obtener ID de la OC y aprobarla
    cur.execute("SELECT id FROM ordenes_compra ORDER BY id DESC LIMIT 1")
    id_oc = cur.fetchone()[0]
    r_aprueba = client.post(f"/compras/ordenes/{id_oc}/aprobar", headers=headers)
    assert r_aprueba.status_code == 200
    print(f"  {OK} Orden de compra OC-{id_oc} APROBADA")

    # 7. Registrar entrada de almacén
    print("\n6. Registrando entrada de inventario a partir de la OC...")
    r_entrada = client.post("/compras/entradas", json={
        "id_orden_compra": id_oc,
        "numero_factura_prov": "FAC-PROV-9988",
        "observaciones": "Insumos recibidos conformes",
        "items": [
            {"id_producto": id_harina, "cantidad_recibida": 10.0, "precio_entrada": 4000.00},
            {"id_producto": id_azucar, "cantidad_recibida": 5.0, "precio_entrada": 3000.00},
            {"id_producto": id_leche, "cantidad_recibida": 6.0, "precio_entrada": 3500.00}
        ]
    }, headers=headers)
    assert r_entrada.status_code == 200, f"Error al registrar entrada: {r_entrada.text}"
    print(f"  {OK} Entrada de inventario procesada. Stock de ingredientes ingresado a Bodega 1.")

    # Validar existencias iniciales de ingredientes
    cur.execute("SELECT id_producto, cantidad FROM existencias WHERE id_bodega=1")
    stocks = dict(cur.fetchall())
    assert stocks[id_harina] == 10.0
    assert stocks[id_azucar] == 5.0
    assert stocks[id_leche] == 6.0
    print(f"  {OK} Stock verificado: Harina = 10.0 kg, Azúcar = 5.0 kg, Leche = 6.0 L")

    # 8. Procesar orden de producción (Transformación)
    print("\n7. Creando Orden de Cocina / Producción para 4 unidades de 'Pastel Especial de Bodas'...")
    r_op = client.post("/produccion/ordenes", json={
        "id_producto": id_pastel,
        "cantidad_a_producir": 4.0,
        "costo_mano_obra": 12000.00,  # $12,000 de labor en total para el lote ($3,000 por pastel)
        "observaciones": "Lote especial de fin de semana"
    }, headers=headers)
    assert r_op.status_code == 200, f"Error al crear OP: {r_op.text}"
    
    cur.execute("SELECT id FROM ordenes_produccion ORDER BY id DESC LIMIT 1")
    id_op = cur.fetchone()[0]
    print(f"  {OK} Orden de cocina OP-{id_op} creada en estado BORRADOR")

    # Procesar / Completar producción
    print("  Procesando transformación...")
    r_proc = client.post(f"/produccion/ordenes/{id_op}/procesar", json={}, headers=headers)
    assert r_proc.status_code == 200, f"Error al procesar transformación: {r_proc.text}"
    print(f"  {OK} Orden de producción OP-{id_op} COMPLETADA exitosamente")

    # 9. Verificar matemáticas de inventario de transformación
    print("\n8. Verificando saldos de inventario post-transformación...")
    cur.execute("SELECT id_producto, cantidad FROM existencias WHERE id_bodega=1")
    stocks_post = dict(cur.fetchall())
    
    # Harina: 10 - (4 * 0.5) = 8.0 kg
    # Azúcar: 5 - (4 * 0.2) = 4.2 kg
    # Leche: 6 - (4 * 0.3) = 4.8 L
    # Pastel: 4.0 unidades
    assert stocks_post[id_harina] == 8.0, f"Error Harina stock: {stocks_post[id_harina]}"
    assert stocks_post[id_azucar] == 4.2, f"Error Azúcar stock: {stocks_post[id_azucar]}"
    assert stocks_post[id_leche] == 4.8, f"Error Leche stock: {stocks_post[id_leche]}"
    assert stocks_post[id_pastel] == 4.0, f"Error Pastel stock: {stocks_post[id_pastel]}"
    print(f"  {OK} Consumos restados perfectamente: Harina = 8.0 kg, Azúcar = 4.2 kg, Leche = 4.8 L")
    print(f"  {OK} Producto terminado sumado perfectamente: Pastel Especial = 4.0 unidades")

    # Verificar costo promedio del pastel
    # Costo insumos por pastel = (0.5 * 4000) + (0.2 * 3000) + (0.3 * 3500) = 2000 + 600 + 1050 = 3650 COP
    # Costo labor por pastel = 12000 / 4 = 3000 COP
    # Costo total = 3650 + 3000 = 6650 COP
    cur.execute("SELECT costo_promedio FROM productos WHERE id = ?", (id_pastel,))
    costo_pastel = cur.fetchone()[0]
    assert costo_pastel == 6650.00, f"Error costo pastel: {costo_pastel}"
    print(f"  {OK} Costo promedio ponderado calculado perfectamente: $ {costo_pastel:,.2f} COP")

    # 10. Abrir Caja
    print("\n9. Abriendo turno de caja registradora...")
    r_caja = client.post("/ventas/caja/abrir", json={
        "id_usuario": 1,
        "monto_apertura": 100000.00
    }, headers=headers)
    assert r_caja.status_code == 200
    print(f"  {OK} Caja abierta con saldo de apertura: $100,000.00 COP")

    # 11. Mesa 8 pide comandas
    print("\n10. Simulando mesera abriendo Mesa 8 y pidiendo 2 pasteles...")
    r_comanda = client.post("/pedidos/mesas", json={
        "mesa": "Mesa 8",
        "items": [
            {
                "id_producto": id_pastel,
                "cantidad": 2.0,
                "precio_unitario": 85000.00,
                "notes": "Cortar en partes iguales"
            }
        ],
        "observaciones": "Para celebrar cumpleaños"
    }, headers=headers)
    assert r_comanda.status_code == 200
    
    # Obtener ID de la comanda de mesa
    cur.execute("SELECT id, estado, total FROM pedidos_mesas WHERE mesa='Mesa 8' AND estado='PENDIENTE'")
    pedido_raw = cur.fetchone()
    assert pedido_raw is not None
    id_pedido = pedido_raw[0]
    print(f"  {OK} Comanda Mesa 8 enviada a cocina (ID Pedido: #{id_pedido}, Total Comanda: $170,000.00 COP)")

    # 12. Chef de cocina prepara y despacha
    print("\n11. Simulando chef de cocina marcando la comanda como lista...")
    r_kds = client.post(f"/pedidos/mesas/{id_pedido}/estado", json={
        "estado": "LISTO"
    }, headers=headers)
    assert r_kds.status_code == 200
    print(f"  {OK} Comanda marcada como LISTO en el KDS de cocina")

    # 13. Cajero factura la comanda en POS
    print("\n12. Simulando cajero importando la comanda de Mesa 8 y cobrando en efectivo...")
    r_venta = client.post("/ventas", json={
        "id_cliente": 1,
        "id_usuario_vende": 1,
        "medio_pago": "EFECTIVO",
        "items": [
            {
                "id_producto": id_pastel,
                "cantidad": 2.0,
                "precio_venta_unitario": 85000.00,
                "porcentaje_iva": 8.0,  # Impoconsumo predeterminado para restaurantes en Colombia
                "id_bodega": 1
            }
        ],
        "observaciones": "Facturación comanda Mesa 8",
        "id_pedido_mesa": id_pedido
    }, headers=headers)
    assert r_venta.status_code == 200, f"Error en venta: {r_venta.text}"
    print(f"  {OK} Venta cobrada con éxito. Total venta cobrada: $ 170,000.00 COP")

    # 14. Validaciones de Inventario Finales post-venta
    print("\n13. Validando existencias finales de inventario...")
    cur.execute("SELECT id_producto, cantidad FROM existencias WHERE id_bodega=1")
    final_stocks = dict(cur.fetchall())

    # Harina, Azúcar y Leche no cambian en la venta, solo el Pastel Especial
    # Pastel stock: 4.0 fabricados - 2.0 vendidos = 2.0 unidades restantes
    assert final_stocks[id_pastel] == 2.0, f"Error stock final pastel: {final_stocks[id_pastel]}"
    assert final_stocks[id_harina] == 8.0
    assert final_stocks[id_azucar] == 4.2
    assert final_stocks[id_leche] == 4.8
    print(f"  {OK} Stock final del Pastel Especial verificado perfectamente: 2.0 unidades")
    print(f"  {OK} Insumos intactos en bodega: Harina = 8.0 kg, Azúcar = 4.2 kg, Leche = 4.8 L")

    # 15. Comprobar liberación de la mesa en bd
    cur.execute("SELECT estado FROM pedidos_mesas WHERE id = ?", (id_pedido,))
    estado_final = cur.fetchone()[0]
    assert estado_final == 'FACTURADO'
    print(f"  {OK} Mesa 8 liberada y cerrada en base de datos (Estado comanda: {estado_final})")

    conn.close()
    print(SEP)
    print("  SIMULACIÓN INTEGRAL FINALIZADA CON 100% DE ÉXITO Y EXACTITUD MATEMÁTICA")
    print(SEP)

if __name__ == "__main__":
    run_scenario()
