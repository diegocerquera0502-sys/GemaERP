import sqlite3
import datetime
from core.database_manager import DatabaseManager
from apps.inventarios.inventory_logic import InventoryLogic

class ProductionLogic:
    def __init__(self, db_manager: DatabaseManager):
        self.db = db_manager
        self.inv_logic = InventoryLogic(db_manager)

    def crear_formula(self, id_producto_terminado, nombre, instrucciones, detalles):
        """
        detalles: List of dicts [{"id_insumo": int, "cantidad_teorica": float, "porcentaje_merma_insumo": float}]
        """
        conn = self.db.connect()
        cursor = conn.cursor()
        try:
            # 1. Insertar Cabecera de la fórmula
            query_formula = """
            INSERT INTO formulas (id_producto_terminado, nombre, instrucciones, activo)
            VALUES (?, ?, ?, 1)
            """
            cursor.execute(query_formula, (id_producto_terminado, nombre, instrucciones))
            id_formula = cursor.lastrowid

            # 2. Insertar Detalles
            query_detalle = """
            INSERT INTO formulas_detalle (id_formula, id_insumo, cantidad_teorica, porcentaje_merma_insumo)
            VALUES (?, ?, ?, ?)
            """
            for det in detalles:
                cursor.execute(query_detalle, (
                    id_formula,
                    det["id_insumo"],
                    det["cantidad_teorica"],
                    det.get("porcentaje_merma_insumo", 0.00)
                ))
            conn.commit()
            return True, f"Fórmula creada exitosamente con ID {id_formula}"
        except Exception as e:
            conn.rollback()
            return False, f"Error al crear fórmula: {str(e)}"
        finally:
            conn.close()

    def obtener_formulas(self):
        conn = self.db.connect()
        cursor = conn.cursor()
        query = """
        SELECT f.id, f.id_producto_terminado, f.nombre, f.instrucciones, f.activo, p.nombre as producto_nombre, p.sku
        FROM formulas f
        JOIN productos p ON f.id_producto_terminado = p.id
        WHERE f.activo = 1
        """
        cursor.execute(query)
        rows = cursor.fetchall()
        conn.close()
        return rows

    def obtener_formula_por_producto(self, id_producto_terminado):
        conn = self.db.connect()
        cursor = conn.cursor()
        query_cab = """
        SELECT id, id_producto_terminado, nombre, instrucciones, activo 
        FROM formulas 
        WHERE id_producto_terminado = ? AND activo = 1
        """
        cursor.execute(query_cab, (id_producto_terminado,))
        cab = cursor.fetchone()
        
        if not cab:
            conn.close()
            return None
            
        id_formula = cab[0]
        query_det = """
        SELECT fd.id, fd.id_insumo, fd.cantidad_teorica, fd.porcentaje_merma_insumo, p.nombre, p.sku, p.costo_promedio
        FROM formulas_detalle fd
        JOIN productos p ON fd.id_insumo = p.id
        WHERE fd.id_formula = ?
        """
        cursor.execute(query_det, (id_formula,))
        detalles = cursor.fetchall()
        conn.close()
        
        return {
            "formula_id": cab[0],
            "id_producto_terminado": cab[1],
            "nombre": cab[2],
            "instrucciones": cab[3],
            "detalles": [
                {
                    "id": d[0],
                    "id_insumo": d[1],
                    "cantidad_teorica": d[2],
                    "porcentaje_merma_insumo": d[3],
                    "nombre": d[4],
                    "sku": d[5],
                    "costo_promedio": d[6]
                } for d in detalles
            ]
        }

    def obtener_formula_por_id(self, id_formula):
        conn = self.db.connect()
        cursor = conn.cursor()
        query_cab = """
        SELECT id, id_producto_terminado, nombre, instrucciones, activo 
        FROM formulas 
        WHERE id = ? AND activo = 1
        """
        cursor.execute(query_cab, (id_formula,))
        cab = cursor.fetchone()
        
        if not cab:
            conn.close()
            return None
            
        query_det = """
        SELECT fd.id, fd.id_insumo, fd.cantidad_teorica, fd.porcentaje_merma_insumo, p.nombre, p.sku, p.costo_promedio
        FROM formulas_detalle fd
        JOIN productos p ON fd.id_insumo = p.id
        WHERE fd.id_formula = ?
        """
        cursor.execute(query_det, (id_formula,))
        detalles = cursor.fetchall()
        conn.close()
        
        return {
            "formula_id": cab[0],
            "id_producto_terminado": cab[1],
            "nombre": cab[2],
            "instrucciones": cab[3],
            "detalles": [
                {
                    "id": d[0],
                    "id_insumo": d[1],
                    "cantidad_teorica": d[2],
                    "porcentaje_merma_insumo": d[3],
                    "nombre": d[4],
                    "sku": d[5],
                    "costo_promedio": d[6]
                } for d in detalles
            ]
        }

    def actualizar_formula(self, id_formula, id_producto_terminado, nombre, instrucciones, detalles):
        conn = self.db.connect()
        cursor = conn.cursor()
        try:
            # 1. Actualizar cabecera
            query_cab = """
            UPDATE formulas 
            SET id_producto_terminado = ?, nombre = ?, instrucciones = ?
            WHERE id = ?
            """
            cursor.execute(query_cab, (id_producto_terminado, nombre, instrucciones, id_formula))
            
            # 2. Borrar detalles antiguos
            cursor.execute("DELETE FROM formulas_detalle WHERE id_formula = ?", (id_formula,))
            
            # 3. Insertar nuevos detalles
            query_det = """
            INSERT INTO formulas_detalle (id_formula, id_insumo, cantidad_teorica, porcentaje_merma_insumo)
            VALUES (?, ?, ?, ?)
            """
            for det in detalles:
                cursor.execute(query_det, (
                    id_formula,
                    det["id_insumo"],
                    det["cantidad_teorica"],
                    det["porcentaje_merma_insumo"]
                ))
            
            conn.commit()
            return True, "Fórmula actualizada exitosamente"
        except Exception as e:
            conn.rollback()
            return False, f"Error al actualizar la fórmula: {str(e)}"
        finally:
            conn.close()

    def eliminar_formula(self, id_formula):
        query = "UPDATE formulas SET activo = 0 WHERE id = ?"
        success, msg = self.db.execute_transaction([(query, (id_formula,))])
        return success, msg

    def crear_orden_produccion(self, id_producto, cantidad_a_producir, costo_mano_obra=0.00, observaciones="", id_usuario=1):
        # 1. Obtener la receta del producto
        formula = self.obtener_formula_por_producto(id_producto)
        if not formula:
            return False, "El producto seleccionado no tiene una receta/fórmula activa."

        conn = self.db.connect()
        cursor = conn.cursor()
        try:
            # 2. Insertar Orden de Producción Cabecera
            query_cab = """
            INSERT INTO ordenes_produccion (id_producto, cantidad_a_producir, costo_mano_obra, estado, observaciones, id_usuario_crea)
            VALUES (?, ?, ?, 'ELABORACION', ?, ?)
            """
            cursor.execute(query_cab, (id_producto, cantidad_a_producir, costo_mano_obra, observaciones, id_usuario))
            id_orden = cursor.lastrowid

            # 3. Insertar insumos teóricos multiplicados por la cantidad a producir
            query_det = """
            INSERT INTO ordenes_produccion_insumos (id_orden, id_insumo, cantidad_teorica, cantidad_real, costo_unitario)
            VALUES (?, ?, ?, ?, ?)
            """
            for ing in formula["detalles"]:
                cant_teorica = float(ing["cantidad_teorica"]) * float(cantidad_a_producir)
                # Al inicio cantidad_real es igual a cantidad_teorica
                cursor.execute(query_det, (
                    id_orden,
                    ing["id_insumo"],
                    cant_teorica,
                    cant_teorica,
                    float(ing["costo_promedio"] or 0.00)
                ))
            conn.commit()
            return True, f"Orden de producción creada en estado ELABORACION con ID {id_orden}"
        except Exception as e:
            conn.rollback()
            return False, f"Error al crear orden de producción: {str(e)}"
        finally:
            conn.close()

    def obtener_ordenes_produccion(self):
        conn = self.db.connect()
        cursor = conn.cursor()
        query = """
        SELECT op.id, op.id_producto, op.cantidad_a_producir, op.costo_total_insumos, 
               op.costo_mano_obra, op.costo_total, op.estado, op.observaciones, 
               op.fecha_creacion, op.fecha_completado, p.nombre as producto_nombre, p.sku
        FROM ordenes_produccion op
        JOIN productos p ON op.id_producto = p.id
        ORDER BY op.id DESC
        """
        cursor.execute(query)
        rows = cursor.fetchall()
        conn.close()
        return rows

    def obtener_detalle_orden_produccion(self, id_orden):
        conn = self.db.connect()
        cursor = conn.cursor()
        query_cab = """
        SELECT op.id, op.id_producto, op.cantidad_a_producir, op.costo_total_insumos, 
               op.costo_mano_obra, op.costo_total, op.estado, op.observaciones, 
               op.fecha_creacion, op.fecha_completado, p.nombre as producto_nombre, p.sku
        FROM ordenes_produccion op
        JOIN productos p ON op.id_producto = p.id
        WHERE op.id = ?
        """
        cursor.execute(query_cab, (id_orden,))
        cab = cursor.fetchone()
        
        if not cab:
            conn.close()
            return None

        query_det = """
        SELECT opi.id, opi.id_insumo, opi.cantidad_teorica, opi.cantidad_real, opi.costo_unitario, p.nombre, p.sku
        FROM ordenes_produccion_insumos opi
        JOIN productos p ON opi.id_insumo = p.id
        WHERE opi.id_orden = ?
        """
        cursor.execute(query_det, (id_orden,))
        insumos = cursor.fetchall()
        conn.close()

        return {
            "id": cab[0],
            "id_producto": cab[1],
            "cantidad_a_producir": cab[2],
            "costo_total_insumos": cab[3],
            "costo_mano_obra": cab[4],
            "costo_total": cab[5],
            "estado": cab[6],
            "observaciones": cab[7],
            "fecha_creacion": cab[8],
            "fecha_completado": cab[9],
            "producto_nombre": cab[10],
            "sku": cab[11],
            "insumos": [
                {
                    "id": r[0],
                    "id_insumo": r[1],
                    "cantidad_teorica": r[2],
                    "cantidad_real": r[3],
                    "costo_unitario": r[4],
                    "nombre": r[5],
                    "sku": r[6]
                } for r in insumos
            ]
        }

    def procesar_orden_produccion(self, id_orden, consumos_reales=None, id_usuario=1):
        """
        id_orden: int
        consumos_reales: dict opcional {id_insumo: cantidad_real}
        """
        conn = self.db.connect()
        cursor = conn.cursor()

        try:
            # 1. Obtener la orden
            cursor.execute("SELECT id_producto, cantidad_a_producir, costo_mano_obra, estado FROM ordenes_produccion WHERE id = ?", (id_orden,))
            orden = cursor.fetchone()
            if not orden:
                conn.close()
                return False, "Orden de producción no encontrada."
            
            id_producto_terminado, cantidad_prod, costo_mano_obra, estado = orden
            if estado != 'ELABORACION':
                conn.close()
                return False, f"La orden ya se encuentra en estado {estado} y no puede ser procesada."

            # 2. Obtener insumos teóricos
            cursor.execute("SELECT id_insumo, cantidad_teorica, id FROM ordenes_produccion_insumos WHERE id_orden = ?", (id_orden,))
            insumos = cursor.fetchall()

            costo_total_insumos = 0.00

            # 3. Validar stock de materias primas y descontar
            for ins in insumos:
                id_insumo, cant_teorica, row_id = ins
                cant_real = float(cant_teorica)
                if consumos_reales and str(id_insumo) in consumos_reales:
                    cant_real = float(consumos_reales[str(id_insumo)])
                elif consumos_reales and id_insumo in consumos_reales:
                    cant_real = float(consumos_reales[id_insumo])

                # Consultar stock actual en Bodega Principal (ID = 1)
                cursor.execute("SELECT COALESCE(cantidad, 0.00) FROM existencias WHERE id_producto = ? AND id_bodega = 1", (id_insumo,))
                stock_row = cursor.fetchone()
                stock_actual = float(stock_row[0]) if stock_row else 0.00

                if stock_actual < cant_real:
                    # Buscar nombre del insumo
                    cursor.execute("SELECT nombre FROM productos WHERE id = ?", (id_insumo,))
                    ins_nombre = cursor.fetchone()[0]
                    conn.rollback()
                    conn.close()
                    return False, f"Stock insuficiente para el insumo '{ins_nombre}'. Requerido: {cant_real}, Disponible: {stock_actual}"

                # Obtener costo promedio de la materia prima
                cursor.execute("SELECT costo_promedio FROM productos WHERE id = ?", (id_insumo,))
                costo_insumo = float(cursor.fetchone()[0] or 0.00)

                # Descontar del inventario mediante Kardex (SALIDA)
                # Insertar en Kardex
                query_kardex = """
                INSERT INTO kardex (id_producto, id_bodega, tipo_movimiento, cantidad, costo_unitario, documento_referencia, observaciones)
                VALUES (?, 1, 'SALIDA', ?, ?, ?, 'CONSUMO EN TRANSFORMACION DE COCINA')
                """
                cursor.execute(query_kardex, (id_insumo, cant_real, costo_insumo, f"OP-{id_orden}"))

                # Actualizar existencias
                query_existencias = """
                UPDATE existencias SET cantidad = cantidad - ?
                WHERE id_producto = ? AND id_bodega = 1
                """
                cursor.execute(query_existencias, (cant_real, id_insumo))

                # Actualizar el insumo en la orden de producción
                query_up_ins = """
                UPDATE ordenes_produccion_insumos
                SET cantidad_real = ?, costo_unitario = ?
                WHERE id = ?
                """
                cursor.execute(query_up_ins, (cant_real, costo_insumo, row_id))

                costo_total_insumos += (cant_real * costo_insumo)

            # 4. Calcular costos del producto terminado
            costo_total = costo_total_insumos + float(costo_mano_obra)
            costo_unit_terminado = costo_total / float(cantidad_prod)

            # 5. Cargar stock del producto terminado (ENTRADA)
            # Insertar en Kardex
            query_kardex_in = """
            INSERT INTO kardex (id_producto, id_bodega, tipo_movimiento, cantidad, costo_unitario, documento_referencia, observaciones)
            VALUES (?, 1, 'ENTRADA', ?, ?, ?, 'ENTRADA POR TRANSFORMACION DE COCINA')
            """
            cursor.execute(query_kardex_in, (id_producto_terminado, cantidad_prod, costo_unit_terminado, f"OP-{id_orden}"))

            # Sumar existencias
            query_existencias_in = """
            INSERT INTO existencias (id_producto, id_bodega, cantidad)
            VALUES (?, 1, ?)
            ON CONFLICT(id_producto, id_bodega) DO UPDATE SET
            cantidad = cantidad + ?
            """
            cursor.execute(query_existencias_in, (id_producto_terminado, cantidad_prod, cantidad_prod))

            # Recalcular costo promedio ponderado del producto terminado
            # Obtener stock previo a sumar esta producción
            cursor.execute("SELECT SUM(cantidad) FROM existencias WHERE id_producto = ?", (id_producto_terminado,))
            stock_total_actual_row = cursor.fetchone()
            stock_previo = float(stock_total_actual_row[0] or 0.00) - float(cantidad_prod)
            if stock_previo < 0.00:
                stock_previo = 0.00

            cursor.execute("SELECT costo_promedio FROM productos WHERE id = ?", (id_producto_terminado,))
            costo_promedio_previo = float(cursor.fetchone()[0] or 0.00)

            total_stock_nuevo = stock_previo + float(cantidad_prod)
            if total_stock_nuevo > 0:
                nuevo_costo_promedio = ((stock_previo * costo_promedio_previo) + (float(cantidad_prod) * costo_unit_terminado)) / total_stock_nuevo
            else:
                nuevo_costo_promedio = costo_unit_terminado

            cursor.execute("UPDATE productos SET costo_promedio = ? WHERE id = ?", (nuevo_costo_promedio, id_producto_terminado))

            # 6. Actualizar Cabecera de la Orden
            query_up_cab = """
            UPDATE ordenes_produccion
            SET costo_total_insumos = ?, costo_total = ?, estado = 'COMPLETADA', 
                fecha_completado = CURRENT_TIMESTAMP, observaciones = ?
            WHERE id = ?
            """
            cursor.execute(query_up_cab, (
                costo_total_insumos,
                costo_total,
                f"Producción completada. Costo Unitario Insumos + Labor: ${costo_unit_terminado:,.2f}",
                id_orden
            ))

            conn.commit()
            return True, f"Orden de producción completada exitosamente. Costo unitario cargado: ${costo_unit_terminado:,.2f}"
        except Exception as e:
            conn.rollback()
            return False, f"Error crítico al procesar producción: {str(e)}"
        finally:
            conn.close()

    def anular_orden_produccion(self, id_orden, id_usuario=1):
        conn = self.db.connect()
        cursor = conn.cursor()
        try:
            cursor.execute("SELECT estado, id_producto, cantidad_a_producir, costo_total FROM ordenes_produccion WHERE id = ?", (id_orden,))
            row = cursor.fetchone()
            if not row:
                conn.close()
                return False, "Orden de producción no encontrada."
            
            estado, id_producto, cantidad, costo_total = row
            if estado == 'ANULADA':
                conn.close()
                return False, "La orden ya se encuentra anulada."
            
            if estado == 'ELABORACION':
                # Solo cambiamos estado
                cursor.execute("UPDATE ordenes_produccion SET estado = 'ANULADA' WHERE id = ?", (id_orden,))
                conn.commit()
                conn.close()
                return True, "Orden de producción en borrador anulada correctamente."

            if estado == 'COMPLETADA':
                # Revertir entrada de producto terminado
                cursor.execute("SELECT COALESCE(cantidad,0.00) FROM existencias WHERE id_producto = ? AND id_bodega = 1", (id_producto,))
                stock_terminado = float(cursor.fetchone()[0] or 0.00)
                if stock_terminado < float(cantidad):
                    conn.close()
                    return False, f"No se puede anular: stock insuficiente del producto terminado. Disponible: {stock_terminado}, A descargar: {cantidad}"

                # Descargar producto terminado
                cursor.execute("UPDATE existencias SET cantidad = cantidad - ? WHERE id_producto = ? AND id_bodega = 1", (cantidad, id_producto))
                cursor.execute("INSERT INTO kardex (id_producto, id_bodega, tipo_movimiento, cantidad, costo_unitario, documento_referencia, observaciones) VALUES (?, 1, 'SALIDA', ?, 0, ?, 'ANULACION ORDEN DE PRODUCCION')", (id_producto, cantidad, f"OP-{id_orden}"))

                # Revertir consumos de insumos
                cursor.execute("SELECT id_insumo, cantidad_real, costo_unitario FROM ordenes_produccion_insumos WHERE id_orden = ?", (id_orden,))
                insumos = cursor.fetchall()
                for ins in insumos:
                    id_ins, cant_real, costo_unit = ins
                    # Cargar stock
                    cursor.execute("UPDATE existencias SET cantidad = cantidad + ? WHERE id_producto = ? AND id_bodega = 1", (cant_real, id_ins))
                    cursor.execute("INSERT INTO kardex (id_producto, id_bodega, tipo_movimiento, cantidad, costo_unitario, documento_referencia, observaciones) VALUES (?, 1, 'ENTRADA', ?, ?, ?, 'REVERSIÓN DE CONSUMO POR ANULACIÓN')", (id_ins, cant_real, costo_unit, f"OP-{id_orden}"))

                # Cambiar estado
                cursor.execute("UPDATE ordenes_produccion SET estado = 'ANULADA' WHERE id = ?", (id_orden,))
                conn.commit()
                return True, "Orden de producción anulada e inventarios revertidos correctamente."
        except Exception as e:
            conn.rollback()
            return False, f"Error al anular orden de producción: {str(e)}"
        finally:
            conn.close()
