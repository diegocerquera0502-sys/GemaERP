from core.database_manager import DatabaseManager

class WarehouseLogic:
    def __init__(self, db_manager):
        self.db = db_manager

    def registrar_entrada_almacen(self, id_oc, items, numero_factura, observaciones="", id_usuario=1, fecha_factura_proveedor=None, tipo_documento_soporte='FACTURA_ELECTRONICA'):
        """
        id_oc: ID de la Orden de Compra asociada
        items: Lista de tuplas (id_producto, cantidad, precio_entrada, ext_1, ext_2) o
               (id_producto, cantidad, precio_entrada, ext_1, ext_2, cantidad_rechazada, motivo_rechazo, lote, fecha_vencimiento)
        """
        conn = self.db.connect()
        cursor = conn.cursor()
        
        total_bruto = 0.0
        total_iva = 0.0
        total_inc = 0.0
        for it in items:
            id_prod = it[0]
            cant = float(it[1])
            precio = float(it[2])
            cursor.execute("SELECT porcentaje_iva, porcentaje_inc FROM productos WHERE id = ?", (id_prod,))
            p_row = cursor.fetchone()
            p_iva = float(p_row[0] or 0.0) if p_row else 0.0
            p_inc = float(p_row[1] or 0.0) if p_row else 0.0
            
            subt = cant * precio
            total_bruto += subt
            total_iva += subt * (p_iva / 100.0)
            total_inc += subt * (p_inc / 100.0)
            
        total_neto = total_bruto + total_iva + total_inc

        try:
            # Check if it is a credit purchase
            es_credito = False
            if id_oc:
                cursor.execute("SELECT condicion_pago FROM ordenes_compra WHERE id = ?", (id_oc,))
                oc_cond = cursor.fetchone()
                if oc_cond and oc_cond[0] != 'Contado':
                    es_credito = True

            saldo_pend = total_neto if es_credito else 0.00

            # 1. Insertar Cabecera de Entrada
            query_header = """
            INSERT INTO entradas_almacen (id_orden_compra, id_usuario_recibe, numero_factura_prov, total_bruto, total_neto, observaciones, fecha_factura_proveedor, tipo_documento_soporte, saldo_pendiente)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """
            cursor.execute(query_header, (id_oc, id_usuario, numero_factura, total_bruto, total_neto, observaciones, fecha_factura_proveedor, tipo_documento_soporte, saldo_pend))
            id_entrada = cursor.lastrowid

            for item in items:
                if len(item) == 5:
                    id_prod, cant, precio, e1, e2 = item
                    cant_rechazada = 0.00
                    motivo_rechazo = None
                    lote = None
                    fecha_vencimiento = None
                elif len(item) == 9:
                    id_prod, cant, precio, e1, e2, cant_rechazada, motivo_rechazo, lote, fecha_vencimiento = item
                else:
                    raise ValueError(f"Estructura de ítem inválida: {len(item)} elementos")

                # 2. Insertar Detalle de Entrada
                query_det = """
                INSERT INTO entradas_almacen_detalle (id_entrada, id_producto, ext_1, ext_2, cantidad_recibida, precio_entrada, total_linea, cantidad_rechazada, motivo_rechazo, lote, fecha_vencimiento)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """
                cursor.execute(query_det, (id_entrada, id_prod, e1, e2, cant, precio, float(cant) * float(precio), cant_rechazada, motivo_rechazo, lote, fecha_vencimiento))

                # 3. Registrar en Kardex
                query_kardex = """
                INSERT INTO kardex (id_producto, id_bodega, tipo_movimiento, cantidad, costo_unitario, documento_referencia, lote, fecha_vencimiento, observaciones)
                VALUES (?, 1, 'ENTRADA', ?, ?, ?, ?, ?, ?)
                """
                doc_ref = f"ENT-{id_entrada} (OC-{id_oc})" if id_oc else f"ENT-{id_entrada}"
                cursor.execute(query_kardex, (id_prod, cant, precio, doc_ref, lote, fecha_vencimiento, observaciones))

                # 4. Actualizar Existencias
                query_stock = """
                INSERT INTO existencias (id_producto, id_bodega, cantidad)
                VALUES (?, 1, ?)
                ON CONFLICT(id_producto, id_bodega) DO UPDATE SET
                cantidad = cantidad + ?
                """
                cursor.execute(query_stock, (id_prod, cant, cant))

                # 5. Actualizar Costo Promedio en Maestro de Productos
                query_costo = """
                UPDATE productos 
                SET costo_promedio = (COALESCE(costo_promedio, 0) + ?) / 2
                WHERE id = ?
                """
                cursor.execute(query_costo, (precio, id_prod))

            # 6. Actualizar estado de la OC si aplica (Soporte de Entregas Parciales)
            if id_oc:
                cursor.execute("""
                    SELECT ocd.id_producto, COALESCE(ocd.ext_1, 'N/A') as ext1, COALESCE(ocd.ext_2, 'N/A') as ext2, ocd.cantidad,
                           COALESCE((
                               SELECT SUM(ead.cantidad_recibida)
                               FROM entradas_almacen_detalle ead
                               JOIN entradas_almacen ea ON ead.id_entrada = ea.id
                               WHERE ea.id_orden_compra = ? 
                                 AND ead.id_producto = ocd.id_producto
                                 AND COALESCE(ead.ext_1, 'N/A') = COALESCE(ocd.ext_1, 'N/A')
                                 AND COALESCE(ead.ext_2, 'N/A') = COALESCE(ocd.ext_2, 'N/A')
                           ), 0) AS total_recibido
                    FROM ordenes_compra_detalle ocd
                    WHERE ocd.id_orden = ?
                """, (id_oc, id_oc))
                oc_items = cursor.fetchall()
                
                fully_received = True
                any_received = False
                for _, _, _, cant_pedida, cant_recibida in oc_items:
                    if cant_recibida < cant_pedida:
                        fully_received = False
                    if cant_recibida > 0:
                        any_received = True
                
                nuevo_estado = 'RECIBIDA' if fully_received else ('RECIBIDA_PARCIAL' if any_received else 'APROBADA')
                cursor.execute("UPDATE ordenes_compra SET estado = ? WHERE id = ?", (nuevo_estado, id_oc))

            # 7. Auditoría
            cursor.execute("INSERT INTO auditoria (tabla_afectada, id_registro, accion, id_usuario, datos_nuevos) VALUES (?, ?, ?, ?, ?)",
                           ('entradas_almacen', id_entrada, 'CREACION', id_usuario, f"Entrada desde OC-{id_oc}"))

            # 8. Contabilización Automática de Entrada de Almacén
            id_proveedor = 1
            if id_oc:
                cursor.execute("SELECT id_proveedor FROM ordenes_compra WHERE id = ?", (id_oc,))
                row_p = cursor.fetchone()
                if row_p:
                    id_proveedor = row_p[0]
                    
            from apps.finanzas.financial_logic import FinancialLogic
            fin_logic = FinancialLogic(self.db)
            fin_logic.contabilizar_entrada_tx(cursor, id_entrada, total_bruto, total_iva, total_inc, total_neto, id_proveedor, id_usuario, id_oc)

            conn.commit()
            return True, f"Entrada ENT-{id_entrada} procesada exitosamente"
        except Exception as e:
            conn.rollback()
            return False, str(e)
        finally:
            conn.close()

    def obtener_entradas(self):
        conn = self.db.connect()
        cursor = conn.cursor()
        query = """
        SELECT e.id, e.id_orden_compra, u.username, e.fecha_entrada, e.total_neto, e.fecha_factura_proveedor, e.tipo_documento_soporte 
        FROM entradas_almacen e
        JOIN usuarios u ON e.id_usuario_recibe = u.id
        ORDER BY e.id DESC
        """
        cursor.execute(query)
        res = cursor.fetchall()
        conn.close()
        return res
