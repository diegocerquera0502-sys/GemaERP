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
    print("  GEMA ERP - VALIDACIÓN DE TRANSFORMACIÓN Y RECETAS (ALIMENTOS)")
    print(SEP)
    
    headers = get_auth_headers()
    
    # 1. Crear Materia Prima 1: Harina
    print("1. Creando ingrediente: Harina (Materia Prima)")
    r1 = client.post("/productos", json={
        "sku": "MAT-FLOUR-001",
        "referencia": "HARINA-TRIGO",
        "nombre": "HARINA DE TRIGO",
        "descripcion": "MATERIA PRIMA HARINA",
        "color": "GENERAL",
        "talla": "UNICA",
        "precio_venta": 0.00,
        "costo_promedio": 1000.00,
        "tipo_item": "MATERIA_PRIMA"
    }, headers=headers)
    assert r1.status_code == 200, f"Error al crear Harina: {r1.text}"
    print(f"  {OK} Harina creada con éxito")

    # 2. Crear Materia Prima 2: Huevo
    print("2. Creando ingrediente: Huevo (Materia Prima)")
    r2 = client.post("/productos", json={
        "sku": "MAT-EGG-001",
        "referencia": "HUEVOS-AAA",
        "nombre": "HUEVOS FRESCOS AAA",
        "descripcion": "MATERIA PRIMA HUEVOS",
        "color": "GENERAL",
        "talla": "UNICA",
        "precio_venta": 0.00,
        "costo_promedio": 400.00,
        "tipo_item": "MATERIA_PRIMA"
    }, headers=headers)
    assert r2.status_code == 200, f"Error al crear Huevo: {r2.text}"
    print(f"  {OK} Huevo creado con éxito")

    # 3. Crear Materia Prima 3: Azúcar
    print("3. Creando ingrediente: Azúcar (Materia Prima)")
    r3 = client.post("/productos", json={
        "sku": "MAT-SUGAR-001",
        "referencia": "AZUCAR-REF",
        "nombre": "AZUCAR REFINADA",
        "color": "GENERAL",
        "talla": "UNICA",
        "precio_venta": 0.00,
        "costo_promedio": 2000.00,
        "tipo_item": "MATERIA_PRIMA"
    }, headers=headers)
    assert r3.status_code == 200
    print(f"  {OK} Azúcar creada con éxito")

    # 4. Crear Producto Terminado: Pastel
    print("4. Creando producto final: Pastel de Bodas (Terminado)")
    r4 = client.post("/productos", json={
        "sku": "PROD-CAKE-001",
        "referencia": "PASTEL-BODA",
        "nombre": "PASTEL DE BODAS ESPECIAL",
        "color": "GENERAL",
        "talla": "UNICA",
        "precio_venta": 45000.00,
        "costo_promedio": 0.00,
        "tipo_item": "PRODUCTO_TERMINADO"
    }, headers=headers)
    assert r4.status_code == 200
    print(f"  {OK} Pastel de Bodas creado con éxito")

    # Obtener IDs de los productos creados
    conn = sqlite3.connect("database/gemaerp.db")
    cur = conn.cursor()
    
    cur.execute("SELECT id FROM productos WHERE sku='MAT-FLOUR-001'")
    id_harina = cur.fetchone()[0]
    cur.execute("SELECT id FROM productos WHERE sku='MAT-EGG-001'")
    id_huevo = cur.fetchone()[0]
    cur.execute("SELECT id FROM productos WHERE sku='MAT-SUGAR-001'")
    id_azucar = cur.fetchone()[0]
    cur.execute("SELECT id FROM productos WHERE sku='PROD-CAKE-001'")
    id_pastel = cur.fetchone()[0]
    
    # 5. Cargar stock inicial a las materias primas
    cur.execute("INSERT OR REPLACE INTO existencias (id_producto, id_bodega, cantidad) VALUES (?, 1, 50.0)", (id_harina,))
    cur.execute("INSERT OR REPLACE INTO existencias (id_producto, id_bodega, cantidad) VALUES (?, 1, 100.0)", (id_huevo,))
    cur.execute("INSERT OR REPLACE INTO existencias (id_producto, id_bodega, cantidad) VALUES (?, 1, 10.0)", (id_azucar,))
    cur.execute("UPDATE productos SET costo_promedio = 1000.00 WHERE id = ?", (id_harina,))
    cur.execute("UPDATE productos SET costo_promedio = 400.00 WHERE id = ?", (id_huevo,))
    cur.execute("UPDATE productos SET costo_promedio = 2000.00 WHERE id = ?", (id_azucar,))
    conn.commit()
    print(f"  {INFO} Cargado stock y costo promedio de materias primas en Bodega Principal (Harina: 50@$1000, Huevo: 100@$400, Azúcar: 10@$2000)")

    # 6. Crear Receta (Fórmula)
    print("5. Creando Receta para Pastel de Bodas")
    r_recipe = client.post("/formulas", json={
        "id_producto_terminado": id_pastel,
        "nombre": "Receta Pastel Especial Boda",
        "instrucciones": "Batir harina y huevos, agregar azúcar, hornear.",
        "detalles": [
            {"id_insumo": id_harina, "cantidad_teorica": 2.0},
            {"id_insumo": id_huevo, "cantidad_teorica": 10.0},
            {"id_insumo": id_azucar, "cantidad_teorica": 1.0}
        ]
    }, headers=headers)
    assert r_recipe.status_code == 200, f"Error al crear receta: {r_recipe.text}"
    print(f"  {OK} Receta creada correctamente")

    # 7. Crear Orden de Producción
    print("6. Iniciando Orden de Producción para 2 Pasteles (Costo Labor: $5,000)")
    r_order = client.post("/produccion/ordenes", json={
        "id_producto": id_pastel,
        "cantidad_a_producir": 2.0,
        "costo_mano_obra": 5000.00,
        "observaciones": "Lote especial de bodas"
    }, headers=headers)
    assert r_order.status_code == 200
    print(f"  {OK} Orden de producción creada correctamente en borrador")

    # Obtener ID de la orden de producción
    cur.execute("SELECT MAX(id) FROM ordenes_produccion")
    id_orden = cur.fetchone()[0]

    # 8. Procesar/Completar la Orden de Producción
    print(f"7. Procesando Orden de Producción ID {id_orden} (Transformación en Cocina)")
    r_proc = client.post(f"/produccion/ordenes/{id_orden}/procesar", json={
        "consumos_reales": None
    }, headers=headers)
    assert r_proc.status_code == 200, f"Error al procesar producción: {r_proc.text}"
    print(f"  {OK} Orden completada y procesada")

    # 9. Validaciones de stock y costos
    print("\n8. Ejecutando aserciones de inventario y costos...")
    
    cur.execute("SELECT cantidad FROM existencias WHERE id_producto = ? AND id_bodega = 1", (id_harina,))
    stock_harina = float(cur.fetchone()[0])
    assert stock_harina == 46.0, f"Error en stock de harina: {stock_harina}"
    print(f"  {OK} Stock Harina: {stock_harina} (esperado 46.0)")

    cur.execute("SELECT cantidad FROM existencias WHERE id_producto = ? AND id_bodega = 1", (id_huevo,))
    stock_huevo = float(cur.fetchone()[0])
    assert stock_huevo == 80.0, f"Error en stock de huevos: {stock_huevo}"
    print(f"  {OK} Stock Huevos: {stock_huevo} (esperado 80.0)")

    cur.execute("SELECT cantidad FROM existencias WHERE id_producto = ? AND id_bodega = 1", (id_azucar,))
    stock_azucar = float(cur.fetchone()[0])
    assert stock_azucar == 8.0, f"Error en stock de azúcar: {stock_azucar}"
    print(f"  {OK} Stock Azúcar: {stock_azucar} (esperado 8.0)")

    cur.execute("SELECT cantidad FROM existencias WHERE id_producto = ? AND id_bodega = 1", (id_pastel,))
    stock_pastel = float(cur.fetchone()[0])
    assert stock_pastel == 2.0, f"Error en stock de pastel: {stock_pastel}"
    print(f"  {OK} Stock Pastel: {stock_pastel} (esperado 2.0)")

    cur.execute("SELECT costo_promedio FROM productos WHERE id = ?", (id_pastel,))
    costo_pastel = float(cur.fetchone()[0])
    assert costo_pastel == 10500.0, f"Error en costo promedio de pastel: {costo_pastel}"
    print(f"  {OK} Costo Ponderado del Pastel: ${costo_pastel:,.2f} (esperado $10,500.00)")

    # 10. Limpieza
    cur.execute("DELETE FROM ordenes_produccion_insumos WHERE id_orden = ?", (id_orden,))
    cur.execute("DELETE FROM ordenes_produccion WHERE id = ?", (id_orden,))
    cur.execute("DELETE FROM formulas_detalle WHERE id_formula IN (SELECT id FROM formulas WHERE id_producto_terminado = ?)", (id_pastel,))
    cur.execute("DELETE FROM formulas WHERE id_producto_terminado = ?", (id_pastel,))
    cur.execute("DELETE FROM existencias WHERE id_producto IN (?, ?, ?, ?)", (id_harina, id_huevo, id_azucar, id_pastel))
    cur.execute("DELETE FROM productos WHERE id IN (?, ?, ?, ?)", (id_harina, id_huevo, id_azucar, id_pastel))
    conn.commit()
    conn.close()

    print(SEP)
    print("  VALIDACIÓN EXITOSA - EL MÓDULO DE TRANSFORMACIÓN FUNCIONA 100%")
    print(SEP)

if __name__ == "__main__":
    run_tests()
