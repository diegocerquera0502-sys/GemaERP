import sqlite3
from core.database_manager import DatabaseManager

class PurchaseOrderLogic:
    def __init__(self, db_manager):
        self.db = db_manager

    def crear_orden_compra(self, id_proveedor, items, fecha_entrega=None, observaciones="", id_usuario=1, condicion_pago='Contado', centro_costo='GENERAL', moneda='COP', tasa_cambio_trm=1.00):
        """
        id_proveedor: ID del proveedor
        items: Lista de tuplas (id_producto, cantidad, precio_unitario, ext_1, ext_2, iva_porc, inc_porc)
        """
        res_calc = self._calcular_totales(id_proveedor, items, tasa_cambio_trm)
        if not res_calc: return False, "Error al calcular totales"
        total_bruto, total_iva, total_inc, total_retencion, total_reteiva, total_reteica, total_neto = res_calc
        
        conn = self.db.connect()
        cursor = conn.cursor()
        try:
            # 1. Cabecera (Estado POR APROBACION por defecto al crear)
            query_header = """
            INSERT INTO ordenes_compra (id_proveedor, total_bruto, total_iva, total_retencion, total_neto, fecha_entrega, observaciones, estado, condicion_pago, total_reteiva, total_reteica, centro_costo, moneda, tasa_cambio_trm, total_inc) 
            VALUES (?, ?, ?, ?, ?, ?, ?, 'POR APROBACION', ?, ?, ?, ?, ?, ?, ?)
            """
            params_header = (id_proveedor, total_bruto, total_iva, total_retencion, total_neto, fecha_entrega, observaciones, condicion_pago, total_reteiva, total_reteica, centro_costo, moneda, tasa_cambio_trm, total_inc)
            cursor.execute(query_header, params_header)
            id_orden = cursor.lastrowid
            
            # 2. Detalles
            self._insertar_detalles(cursor, id_orden, items)
            
            # 3. Auditoría
            cursor.execute("INSERT INTO auditoria (tabla_afectada, id_registro, accion, id_usuario, datos_nuevos) VALUES (?, ?, ?, ?, ?)",
                           ('ordenes_compra', id_orden, 'CREACION', id_usuario, f"Total OC: {total_neto} - Estado: POR APROBACION"))
            
            conn.commit()
            return True, f"Orden OC-{id_orden} creada en ELABORACION"
        except Exception as e:
            conn.rollback()
            return False, str(e)
        finally:
            conn.close()

    def actualizar_orden_compra(self, id_orden, id_proveedor, items, fecha_entrega=None, observaciones="", id_usuario=1, condicion_pago='Contado', centro_costo='GENERAL', moneda='COP', tasa_cambio_trm=1.00):
        """ Actualiza una OC existente si está en ELABORACION """
        conn = self.db.connect()
        cursor = conn.cursor()
        try:
            cursor.execute("SELECT estado FROM ordenes_compra WHERE id = ?", (id_orden,))
            if cursor.fetchone()[0] != 'ELABORACION':
                return False, "Solo se pueden editar órdenes en ELABORACIÓN"

            res_calc = self._calcular_totales(id_proveedor, items, tasa_cambio_trm)
            total_bruto, total_iva, total_inc, total_retencion, total_reteiva, total_reteica, total_neto = res_calc

            # 1. Update Cabecera
            query_upd = """
            UPDATE ordenes_compra SET id_proveedor=?, total_bruto=?, total_iva=?, total_retencion=?, total_neto=?, fecha_entrega=?, observaciones=?, condicion_pago=?, total_reteiva=?, total_reteica=?, centro_costo=?, moneda=?, tasa_cambio_trm=?, total_inc=?
            WHERE id=?
            """
            cursor.execute(query_upd, (id_proveedor, total_bruto, total_iva, total_retencion, total_neto, fecha_entrega, observaciones, condicion_pago, total_reteiva, total_reteica, centro_costo, moneda, tasa_cambio_trm, total_inc, id_orden))

            # 2. Reemplazar Detalles
            cursor.execute("DELETE FROM ordenes_compra_detalle WHERE id_orden = ?", (id_orden,))
            self._insertar_detalles(cursor, id_orden, items)

            # 3. Auditoría
            cursor.execute("INSERT INTO auditoria (tabla_afectada, id_registro, accion, id_usuario, datos_nuevos) VALUES (?, ?, ?, ?, ?)",
                           ('ordenes_compra', id_orden, 'MODIFICACION', id_usuario, f"Actualizada en ELABORACION"))

            conn.commit()
            return True, f"Orden OC-{id_orden} actualizada"
        except Exception as e:
            conn.rollback()
            return False, str(e)
        finally:
            conn.close()

    def _calcular_totales(self, id_proveedor, items, tasa_cambio_trm=1.00):
        total_bruto = 0.0
        total_iva = 0.0
        total_inc = 0.0
        for item in items:
            cant = float(item[1])
            precio = float(item[2])
            iva = float(item[5]) if len(item) > 5 else 0.0
            inc = float(item[6]) if len(item) > 6 else 0.0
            total_bruto += cant * precio
            total_iva += (cant * precio) * (iva / 100.0)
            total_inc += (cant * precio) * (inc / 100.0)
        
        conn = self.db.connect()
        cursor = conn.cursor()
        cursor.execute("SELECT porcentaje_retefuente, porcentaje_reteiva, porcentaje_reteica FROM proveedores WHERE id = ?", (id_proveedor,))
        res = cursor.fetchone()
        conn.close()
        if not res: return None
        rete_porc = res[0] or 0
        reteiva_porc = res[1] or 0
        reteica_porc = res[2] or 0
        
        # Base mínima de retención en la fuente para compras en Colombia (2026: 27 UVT)
        # Valor UVT 2026 = 49,799 COP. 27 UVT = 1,344,573 COP.
        base_uvt = 27 * 49799.0
        total_bruto_cop = total_bruto * float(tasa_cambio_trm)
        if total_bruto_cop >= base_uvt:
            total_retencion = total_bruto * (rete_porc / 100)
        else:
            total_retencion = 0.0
            
        total_reteiva = total_iva * (reteiva_porc / 100.0)
        total_reteica = total_bruto * (reteica_porc / 100.0)
        
        total_neto = total_bruto + total_iva + total_inc - total_retencion - total_reteiva - total_reteica
        return total_bruto, total_iva, total_inc, total_retencion, total_reteiva, total_reteica, total_neto

    def _insertar_detalles(self, cursor, id_orden, items):
        query_detail = """
        INSERT INTO ordenes_compra_detalle (id_orden, id_producto, ext_1, ext_2, cantidad, precio_unitario, porcentaje_iva, valor_iva, porcentaje_inc, valor_inc, total_linea) 
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """
        for item in items:
            id_prod = item[0]
            cant = item[1]
            precio = item[2]
            e1 = item[3] if len(item) > 3 else "N/A"
            e2 = item[4] if len(item) > 4 else "N/A"
            iva_p = item[5] if len(item) > 5 else 0.0
            inc_p = item[6] if len(item) > 6 else 0.0
            v_iva = (float(cant) * float(precio)) * (float(iva_p) / 100.0)
            v_inc = (float(cant) * float(precio)) * (float(inc_p) / 100.0)
            t_linea = (float(cant) * float(precio)) + v_iva + v_inc
            cursor.execute(query_detail, (id_orden, id_prod, e1, e2, cant, precio, iva_p, v_iva, inc_p, v_inc, t_linea))

    def enviar_a_aprobacion(self, id_orden, id_usuario=1):
        query = "UPDATE ordenes_compra SET estado = 'POR APROBACION' WHERE id = ?"
        query_aud = "INSERT INTO auditoria (tabla_afectada, id_registro, accion, id_usuario, datos_nuevos) VALUES (?, ?, ?, ?, ?)"
        params_aud = ('ordenes_compra', id_orden, 'MODIFICACION', id_usuario, 'Enviada a POR APROBACION')
        return self.db.execute_transaction([(query, (id_orden,)), (query_aud, params_aud)])

    def anular_orden_compra(self, id_orden, id_usuario=1):
        query = "UPDATE ordenes_compra SET estado = 'ANULADA', fecha_anulacion = CURRENT_TIMESTAMP, id_usuario_anula = ? WHERE id = ?"
        query_aud = "INSERT INTO auditoria (tabla_afectada, id_registro, accion, id_usuario, datos_nuevos) VALUES (?, ?, ?, ?, ?)"
        params_aud = ('ordenes_compra', id_orden, 'ANULACION', id_usuario, 'Estado cambiado a ANULADA')
        return self.db.execute_transaction([(query, (id_usuario, id_orden)), (query_aud, params_aud)])

    def aprobar_orden_compra(self, id_orden, id_usuario=1):
        query = "UPDATE ordenes_compra SET estado = 'APROBADA', fecha_aprobacion = CURRENT_TIMESTAMP, id_usuario_aprueba = ? WHERE id = ?"
        query_aud = "INSERT INTO auditoria (tabla_afectada, id_registro, accion, id_usuario, datos_nuevos) VALUES (?, ?, ?, ?, ?)"
        params_aud = ('ordenes_compra', id_orden, 'APROBACION', id_usuario, 'Estado cambiado a APROBADA')
        return self.db.execute_transaction([(query, (id_usuario, id_orden)), (query_aud, params_aud)])

    def completar_orden_compra(self, id_orden, id_usuario=1):
        query = "UPDATE ordenes_compra SET estado = 'COMPLETADA' WHERE id = ? AND estado IN ('PARCIAL', 'APROBADA')"
        query_aud = "INSERT INTO auditoria (tabla_afectada, id_registro, accion, id_usuario, datos_nuevos) VALUES (?, ?, ?, ?, ?)"
        params_aud = ('ordenes_compra', id_orden, 'COMPLETADA', id_usuario, 'Orden finalizada manualmente (recepción incompleta/parcial)')
        return self.db.execute_transaction([(query, (id_orden,)), (query_aud, params_aud)])

    def revertir_a_elaboracion(self, id_orden, id_usuario=1):
        query = "UPDATE ordenes_compra SET estado = 'ELABORACION' WHERE id = ?"
        query_aud = "INSERT INTO auditoria (tabla_afectada, id_registro, accion, id_usuario, datos_nuevos) VALUES (?, ?, ?, ?, ?)"
        params_aud = ('ordenes_compra', id_orden, 'MODIFICACION', id_usuario, 'Revertida a ELABORACION')
        return self.db.execute_transaction([(query, (id_orden,)), (query_aud, params_aud)])

    def obtener_ordenes(self):
        conn = self.db.connect()
        cursor = conn.cursor()
        query = """
        SELECT oc.id, p.razon_social, oc.fecha_orden, oc.fecha_entrega, oc.total_neto, oc.estado 
        FROM ordenes_compra oc
        JOIN proveedores p ON oc.id_proveedor = p.id
        ORDER BY oc.id DESC
        """
        cursor.execute(query)
        res = cursor.fetchall()
        conn.close()
        return res

    def obtener_detalle_orden(self, id_orden):
        conn = self.db.connect()
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()
        
        # 1. Cabecera como Diccionario (Seguro para nombres de columna)
        cursor.execute("SELECT oc.*, p.razon_social, p.nit FROM ordenes_compra oc JOIN proveedores p ON oc.id_proveedor = p.id WHERE oc.id = ?", (id_orden,))
        row = cursor.fetchone()
        header = dict(row) if row else None

        # 2. Ítems como Tuplas (Compatible con Treeview.insert)
        conn.row_factory = None # Volvemos a tuplas para los items
        cursor = conn.cursor()
        query_i = """
            SELECT d.cantidad, p.sku, p.nombre, d.precio_unitario, d.total_linea, d.porcentaje_iva, d.valor_iva, d.porcentaje_inc, d.valor_inc, d.cantidad_recibida, d.id_producto, p.ext_1, p.ext_2
            FROM ordenes_compra_detalle d
            LEFT JOIN productos p ON d.id_producto = p.id
            WHERE d.id_orden = ?
        """
        cursor.execute(query_i, (id_orden,))
        items = cursor.fetchall()
        
        conn.close()
        return header, items
