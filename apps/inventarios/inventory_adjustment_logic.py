# -*- coding: utf-8 -*-
import sqlite3
import datetime
from core.database_manager import DatabaseManager

class InventoryAdjustmentLogic:
    def __init__(self, db_manager: DatabaseManager):
        self.db = db_manager

    def obtener_ajustes(self):
        """Retorna todos los ajustes de inventario registrados."""
        conn = self.db.connect()
        cursor = conn.cursor()
        query = """
            SELECT a.id, a.fecha, a.motivo, a.tipo_movimiento, a.observaciones, 
                   b.nombre AS bodega_nombre, u.nombre AS usuario_nombre,
                   (SELECT SUM(total_linea) FROM inventario_ajustes_detalle WHERE id_ajuste = a.id) AS total_ajuste
            FROM inventario_ajustes a
            JOIN bodegas b ON a.id_bodega = b.id
            JOIN usuarios u ON a.id_usuario = u.id
            ORDER BY a.id DESC
        """
        cursor.execute(query)
        rows = cursor.fetchall()
        conn.close()
        
        ajustes = []
        for r in rows:
            ajustes.append({
                "id": r[0],
                "fecha": r[1],
                "motivo": r[2],
                "tipo_movimiento": r[3],
                "observaciones": r[4] or "",
                "bodega_nombre": r[5],
                "usuario_nombre": r[6],
                "total": r[7] or 0.0
            })
        return ajustes

    def obtener_detalle_ajuste(self, id_ajuste):
        """Retorna los ítems detallados de un ajuste específico."""
        conn = self.db.connect()
        cursor = conn.cursor()
        query = """
            SELECT ad.id_producto, p.nombre, p.sku, ad.cantidad, ad.costo_unitario, ad.total_linea
            FROM inventario_ajustes_detalle ad
            JOIN productos p ON ad.id_producto = p.id
            WHERE ad.id_ajuste = ?
        """
        cursor.execute(query, (id_ajuste,))
        rows = cursor.fetchall()
        conn.close()
        
        items = []
        for r in rows:
            items.append({
                "id_producto": r[0],
                "nombre": r[1],
                "sku": r[2],
                "cantidad": r[3],
                "costo_unitario": r[4],
                "total_linea": r[5]
            })
        return items

    def registrar_ajuste(self, motivo, tipo_movimiento, id_bodega, id_usuario, items, observaciones=""):
        """
        Registra un ajuste manual de inventario (ENTRADA o SALIDA) con impacto contable (PUC) y en Kardex.
        items: Lista de tuplas (id_producto, cantidad, costo_unitario)
        """
        tipo_movimiento = tipo_movimiento.upper()
        if tipo_movimiento not in ('ENTRADA', 'SALIDA'):
            return False, "Tipo de movimiento inválido (Debe ser ENTRADA o SALIDA)."
        if not items:
            return False, "Debe agregar al menos un ítem al ajuste."
        
        conn = self.db.connect()
        cursor = conn.cursor()
        try:
            # 1. Crear cabecera
            cursor.execute("""
                INSERT INTO inventario_ajustes (motivo, observaciones, tipo_movimiento, id_bodega, id_usuario)
                VALUES (?, ?, ?, ?, ?)
            """, (motivo.upper(), observaciones.upper(), tipo_movimiento, id_bodega, id_usuario))
            id_ajuste = cursor.lastrowid
            
            total_ajuste = 0.0
            for id_prod, cant, costo in items:
                cant = float(cant)
                costo = float(costo)
                if cant <= 0:
                    raise ValueError("La cantidad de todos los ítems debe ser mayor a cero.")
                
                tot_l = cant * costo
                total_ajuste += tot_l
                
                # 2. Guardar detalle
                cursor.execute("""
                    INSERT INTO inventario_ajustes_detalle (id_ajuste, id_producto, cantidad, costo_unitario, total_linea)
                    VALUES (?, ?, ?, ?, ?)
                """, (id_ajuste, id_prod, cant, costo, tot_l))
                
                # 3. Modificar existencias
                cant_signo = cant if tipo_movimiento == 'ENTRADA' else -cant
                cursor.execute("""
                    INSERT INTO existencias (id_producto, id_bodega, cantidad)
                    VALUES (?, ?, ?)
                    ON CONFLICT(id_producto, id_bodega) DO UPDATE SET
                    cantidad = cantidad + ?
                """, (id_prod, id_bodega, cant_signo, cant_signo))
                
                # 4. Insertar Kardex
                cursor.execute("""
                    INSERT INTO kardex (id_producto, id_bodega, tipo_movimiento, cantidad, costo_unitario, documento_referencia, observaciones)
                    VALUES (?, ?, 'AJUSTE', ?, ?, ?, ?)
                """, (id_prod, id_bodega, cant, costo, f"AJUS-{id_ajuste}", f"Ajuste {tipo_movimiento} ({motivo}). {observaciones}"))
                
                # Si es ENTRADA, recalcular costo promedio en productos
                if tipo_movimiento == 'ENTRADA':
                    cursor.execute("SELECT SUM(cantidad) FROM existencias WHERE id_producto = ?", (id_prod,))
                    row_stock = cursor.fetchone()
                    stock_post_adjustment = float(row_stock[0]) if (row_stock and row_stock[0] is not None) else 0.0
                    stock_actual = stock_post_adjustment - cant
                    if stock_actual < 0:
                        stock_actual = 0.0

                    cursor.execute("SELECT costo_promedio FROM productos WHERE id = ?", (id_prod,))
                    row_prod = cursor.fetchone()
                    costo_actual = float(row_prod[0]) if (row_prod and row_prod[0] is not None) else 0.0

                    cantidad_entrada = float(cant)
                    costo_entrada = float(costo)

                    total_stock_nuevo = stock_actual + cantidad_entrada
                    if total_stock_nuevo > 0:
                        nuevo_costo = ((stock_actual * costo_actual) + (cantidad_entrada * costo_entrada)) / total_stock_nuevo
                    else:
                        nuevo_costo = costo_entrada
                    nuevo_costo = round(nuevo_costo, 2)

                    cursor.execute("""
                        UPDATE productos 
                        SET costo_promedio = ?
                        WHERE id = ?
                    """, (nuevo_costo, id_prod))

            # 5. Contabilizar Ajuste (Partida Doble PUC)
            cursor.execute("SELECT COALESCE(MAX(numero), 0) + 1 FROM comprobantes WHERE tipo_comprobante = 'DIARIO'")
            numero_c = cursor.fetchone()[0]
            
            concepto = f"AJUSTE INVENTARIO - {motivo.upper()} (AJUS-{id_ajuste})"
            fecha_c = datetime.date.today().strftime("%Y-%m-%d")
            
            cursor.execute("""
                INSERT INTO comprobantes (tipo_comprobante, numero, fecha, concepto, id_usuario)
                VALUES ('DIARIO', ?, ?, ?, ?)
            """, (numero_c, fecha_c, concepto, id_usuario))
            id_comprobante = cursor.lastrowid
            
            # Cuenta de inventario general
            cuenta_inventario = '143505' 
            # Cuenta de contrapartida según el movimiento
            if tipo_movimiento == 'ENTRADA':
                # Sobrantes de inventario (Ingreso: 429595)
                cuenta_contra = '429595'
                # Débito: Inventario (Activo aumenta)
                cursor.execute("""
                    INSERT INTO comprobantes_detalle (id_comprobante, codigo_cuenta, id_tercero, debito, credito, descripcion)
                    VALUES (?, ?, '11111111111', ?, 0.0, ?)
                """, (id_comprobante, cuenta_inventario, total_ajuste, concepto))
                # Crédito: Ingresos Diversos (Ingreso aumenta)
                cursor.execute("""
                    INSERT INTO comprobantes_detalle (id_comprobante, codigo_cuenta, id_tercero, debito, credito, descripcion)
                    VALUES (?, ?, '11111111111', 0.0, ?, ?)
                """, (id_comprobante, cuenta_contra, total_ajuste, concepto))
            else:
                # Mermas y pérdidas (Gasto: 519595)
                cuenta_contra = '519595'
                # Débito: Gastos Diversos (Gasto aumenta)
                cursor.execute("""
                    INSERT INTO comprobantes_detalle (id_comprobante, codigo_cuenta, id_tercero, debito, credito, descripcion)
                    VALUES (?, ?, '11111111111', ?, 0.0, ?)
                """, (id_comprobante, cuenta_contra, total_ajuste, concepto))
                # Crédito: Inventario (Activo disminuye)
                cursor.execute("""
                    INSERT INTO comprobantes_detalle (id_comprobante, codigo_cuenta, id_tercero, debito, credito, descripcion)
                    VALUES (?, ?, '11111111111', 0.0, ?, ?)
                """, (id_comprobante, cuenta_inventario, total_ajuste, concepto))
            
            # Auditoría
            cursor.execute("""
                INSERT INTO auditoria (tabla_afectada, id_registro, accion, id_usuario, datos_nuevos)
                VALUES ('inventario_ajustes', ?, 'CREACION', ?, ?)
            """, (id_ajuste, id_usuario, f"Ajuste {tipo_movimiento} ({motivo}) por ${total_ajuste:,.2f}"))
            
            conn.commit()
            return True, f"Ajuste de inventario AJUS-{id_ajuste} registrado exitosamente por ${total_ajuste:,.2f}."
        except Exception as e:
            conn.rollback()
            return False, f"Error al registrar ajuste: {str(e)}"
        finally:
            conn.close()

    def obtener_conteos(self):
        """Retorna todas las auditorías físicas de conteo registradas."""
        conn = self.db.connect()
        cursor = conn.cursor()
        query = """
            SELECT c.id, c.fecha, c.estado, c.observaciones, c.fecha_procesado,
                   b.nombre AS bodega_nombre, u.nombre AS usuario_nombre,
                   (SELECT COUNT(*) FROM inventario_conteos_detalle WHERE id_conteo = c.id) AS total_items,
                   (SELECT SUM(ABS(diferencia)) FROM inventario_conteos_detalle WHERE id_conteo = c.id) AS total_desviacion
            FROM inventario_conteos c
            JOIN bodegas b ON c.id_bodega = b.id
            JOIN usuarios u ON c.id_usuario = u.id
            ORDER BY c.id DESC
        """
        cursor.execute(query)
        rows = cursor.fetchall()
        conn.close()
        
        conteos = []
        for r in rows:
            conteos.append({
                "id": r[0],
                "fecha": r[1],
                "estado": r[2],
                "observaciones": r[3] or "",
                "fecha_procesado": r[4] or "",
                "bodega_nombre": r[5],
                "usuario_nombre": r[6],
                "total_items": r[7] or 0,
                "total_desviacion": r[8] or 0.0
            })
        return conteos

    def obtener_detalle_conteo(self, id_conteo):
        """Retorna el listado de productos de una auditoría física de inventario."""
        conn = self.db.connect()
        cursor = conn.cursor()
        query = """
            SELECT cd.id_producto, p.nombre, p.sku, cat.nombre AS categoria, cd.stock_teorico, cd.stock_fisico, cd.diferencia
            FROM inventario_conteos_detalle cd
            JOIN productos p ON cd.id_producto = p.id
            LEFT JOIN categorias cat ON p.id_categoria = cat.id
            WHERE cd.id_conteo = ?
            ORDER BY p.nombre ASC
        """
        cursor.execute(query, (id_conteo,))
        rows = cursor.fetchall()
        conn.close()
        
        items = []
        for r in rows:
            items.append({
                "id_producto": r[0],
                "nombre": r[1],
                "sku": r[2],
                "categoria": r[3] or "N/A",
                "stock_teorico": r[4],
                "stock_fisico": r[5],
                "diferencia": r[6]
            })
        return items

    def crear_conteo_fisico(self, id_bodega, id_categoria, id_usuario, observaciones=""):
        """
        Crea una nueva auditoría física cargando las existencias teóricas actuales del sistema.
        Si id_categoria está definido (> 0), se realiza un conteo selectivo filtrado.
        """
        conn = self.db.connect()
        cursor = conn.cursor()
        
        try:
            # 1. Registrar cabecera
            cursor.execute("""
                INSERT INTO inventario_conteos (id_bodega, id_categoria, observaciones, estado, id_usuario)
                VALUES (?, ?, ?, 'BORRADOR', ?)
            """, (id_bodega, id_categoria, observaciones.upper(), id_usuario))
            id_conteo = cursor.lastrowid
            
            # 2. Consultar productos y su stock teórico actual
            if id_categoria and int(id_categoria) > 0:
                query_prods = """
                    SELECT p.id, COALESCE(e.cantidad, 0.0) AS stock
                    FROM productos p
                    LEFT JOIN existencias e ON p.id = e.id_producto AND e.id_bodega = ?
                    WHERE p.activo = 1 AND p.id_categoria = ?
                """
                cursor.execute(query_prods, (id_bodega, id_categoria))
            else:
                query_prods = """
                    SELECT p.id, COALESCE(e.cantidad, 0.0) AS stock
                    FROM productos p
                    LEFT JOIN existencias e ON p.id = e.id_producto AND e.id_bodega = ?
                    WHERE p.activo = 1
                """
                cursor.execute(query_prods, (id_bodega,))
                
            rows = cursor.fetchall()
            
            if not rows:
                raise ValueError("No se encontraron productos activos que coincidan con los filtros para iniciar el conteo.")
                
            # 3. Guardar detalles
            for id_prod, stock_teorico in rows:
                cursor.execute("""
                    INSERT INTO inventario_conteos_detalle (id_conteo, id_producto, stock_teorico, stock_fisico, diferencia)
                    VALUES (?, ?, ?, 0.0, ?)
                """, (id_conteo, id_prod, stock_teorico, -stock_teorico))
                
            conn.commit()
            return True, f"Auditoría de inventario físico #{id_conteo} creada en estado BORRADOR."
        except Exception as e:
            conn.rollback()
            return False, f"Error al iniciar toma física: {str(e)}"
        finally:
            conn.close()

    def guardar_borrador_conteo(self, id_conteo, items_fisicos):
        """
        Actualiza el stock físico de los productos auditados en un conteo borrador.
        items_fisicos: lista de tuplas (id_producto, stock_fisico)
        """
        conn = self.db.connect()
        cursor = conn.cursor()
        try:
            # Validar que el conteo esté en borrador
            cursor.execute("SELECT estado FROM inventario_conteos WHERE id = ?", (id_conteo,))
            state = cursor.fetchone()
            if not state or state[0] != 'BORRADOR':
                return False, "Solo se pueden guardar borradores de conteos en estado BORRADOR."
                
            for id_prod, stock_fis in items_fisicos:
                stock_fis = float(stock_fis)
                # Obtener stock teórico para calcular la diferencia
                cursor.execute("SELECT stock_teorico FROM inventario_conteos_detalle WHERE id_conteo = ? AND id_producto = ?", (id_conteo, id_prod))
                row = cursor.fetchone()
                if row:
                    stock_teorico = float(row[0])
                    dif = stock_fis - stock_teorico
                    cursor.execute("""
                        UPDATE inventario_conteos_detalle 
                        SET stock_fisico = ?, diferencia = ?
                        WHERE id_conteo = ? AND id_producto = ?
                    """, (stock_fis, dif, id_conteo, id_prod))
                    
            conn.commit()
            return True, "Borrador de conteo guardado exitosamente."
        except Exception as e:
            conn.rollback()
            return False, f"Error al guardar borrador de conteo: {str(e)}"
        finally:
            conn.close()

    def procesar_conteo_fisico(self, id_conteo, id_usuario):
        """
        Cierra y procesa una auditoría física, generando los ajustes automáticos (faltantes/sobrantes)
        para sincronizar el stock del sistema con el físico y guardando el asiento contable PUC y Kardex.
        """
        conn = self.db.connect()
        cursor = conn.cursor()
        
        try:
            # 1. Validar estado de la auditoría
            cursor.execute("SELECT estado, id_bodega, observaciones FROM inventario_conteos WHERE id = ?", (id_conteo,))
            row_c = cursor.fetchone()
            if not row_c or row_c[0] != 'BORRADOR':
                return False, "La auditoría física ya ha sido procesada o anulada."
            
            id_bodega = row_c[1]
            obs_cab = row_c[2] or ""
            
            # 2. Obtener discrepancias
            cursor.execute("""
                SELECT id_producto, stock_teorico, stock_fisico, diferencia, 
                       (SELECT costo_promedio FROM productos WHERE id = id_producto) AS costo_p
                FROM inventario_conteos_detalle
                WHERE id_conteo = ? AND diferencia <> 0.00
            """, (id_conteo,))
            discrepancias = cursor.fetchall()
            
            if discrepancias:
                items_entrada = [] # (id_prod, cantidad, costo)
                items_salida = []  # (id_prod, cantidad, costo)
                
                for id_prod, stock_t, stock_f, dif, costo_p in discrepancias:
                    costo_p = float(costo_p or 0.0)
                    if dif > 0:
                        items_entrada.append((id_prod, dif, costo_p))
                    else:
                        items_salida.append((id_prod, abs(dif), costo_p))
                
                # Registrar ajustes masivos en el backend
                if items_entrada:
                    success, msg_ent = self.registrar_ajuste_interno(
                        cursor, motivo="INVENTARIO_FISICO", tipo_movimiento="ENTRADA", 
                        id_bodega=id_bodega, id_usuario=id_usuario, items=items_entrada, 
                        observaciones=f"Ajuste automático por sobrante toma física #{id_conteo}. {obs_cab}"
                    )
                    if not success: raise ValueError(f"Fallo ajuste por sobrante: {msg_ent}")
                    
                if items_salida:
                    success, msg_sal = self.registrar_ajuste_interno(
                        cursor, motivo="INVENTARIO_FISICO", tipo_movimiento="SALIDA", 
                        id_bodega=id_bodega, id_usuario=id_usuario, items=items_salida, 
                        observaciones=f"Ajuste automático por faltante toma física #{id_conteo}. {obs_cab}"
                    )
                    if not success: raise ValueError(f"Fallo ajuste por faltante: {msg_sal}")

            # 3. Cambiar estado a PROCESADO
            cursor.execute("""
                UPDATE inventario_conteos 
                SET estado = 'PROCESADO', fecha_procesado = CURRENT_TIMESTAMP 
                WHERE id = ?
            """, (id_conteo,))
            
            conn.commit()
            return True, f"Auditoría física #{id_conteo} procesada. El stock teórico ha sido sincronizado con el conteo físico."
        except Exception as e:
            conn.rollback()
            return False, f"Error al procesar toma física: {str(e)}"
        finally:
            conn.close()

    def registrar_ajuste_interno(self, cursor, motivo, tipo_movimiento, id_bodega, id_usuario, items, observaciones=""):
        """Método de ayuda interno para registrar ajustes reutilizando la misma transacción activa."""
        cursor.execute("""
            INSERT INTO inventario_ajustes (motivo, observaciones, tipo_movimiento, id_bodega, id_usuario)
            VALUES (?, ?, ?, ?, ?)
        """, (motivo.upper(), observaciones.upper(), tipo_movimiento, id_bodega, id_usuario))
        id_ajuste = cursor.lastrowid
        
        total_ajuste = 0.0
        for id_prod, cant, costo in items:
            cant = float(cant)
            costo = float(costo)
            tot_l = cant * costo
            total_ajuste += tot_l
            
            cursor.execute("""
                INSERT INTO inventario_ajustes_detalle (id_ajuste, id_producto, cantidad, costo_unitario, total_linea)
                VALUES (?, ?, ?, ?, ?)
            """, (id_ajuste, id_prod, cant, costo, tot_l))
            
            cant_signo = cant if tipo_movimiento == 'ENTRADA' else -cant
            cursor.execute("""
                INSERT INTO existencias (id_producto, id_bodega, cantidad)
                VALUES (?, ?, ?)
                ON CONFLICT(id_producto, id_bodega) DO UPDATE SET
                cantidad = cantidad + ?
            """, (id_prod, id_bodega, cant_signo, cant_signo))
            
            cursor.execute("""
                INSERT INTO kardex (id_producto, id_bodega, tipo_movimiento, cantidad, costo_unitario, documento_referencia, observaciones)
                VALUES (?, ?, 'AJUSTE', ?, ?, ?, ?)
            """, (id_prod, id_bodega, cant, costo, f"AJUS-{id_ajuste}", f"Ajuste {tipo_movimiento} ({motivo}). {observaciones}"))
            
            if tipo_movimiento == 'ENTRADA':
                cursor.execute("""
                    UPDATE productos 
                    SET costo_promedio = (COALESCE(costo_promedio, 0) + ?) / 2
                    WHERE id = ?
                """, (costo, id_prod))

        # Contabilidad PUC
        cursor.execute("SELECT COALESCE(MAX(numero), 0) + 1 FROM comprobantes WHERE tipo_comprobante = 'DIARIO'")
        numero_c = cursor.fetchone()[0]
        concepto = f"AJUSTE INVENTARIO - {motivo.upper()} (AJUS-{id_ajuste})"
        fecha_c = datetime.date.today().strftime("%Y-%m-%d")
        
        cursor.execute("""
            INSERT INTO comprobantes (tipo_comprobante, numero, fecha, concepto, id_usuario)
            VALUES ('DIARIO', ?, ?, ?, ?)
        """, (numero_c, fecha_c, concepto, id_usuario))
        id_comprobante = cursor.lastrowid
        
        cuenta_inventario = '143505'
        if tipo_movimiento == 'ENTRADA':
            cuenta_contra = '429595'
            cursor.execute("""
                INSERT INTO comprobantes_detalle (id_comprobante, codigo_cuenta, id_tercero, debito, credito, descripcion)
                VALUES (?, ?, '11111111111', ?, 0.0, ?)
            """, (id_comprobante, cuenta_inventario, total_ajuste, concepto))
            cursor.execute("""
                INSERT INTO comprobantes_detalle (id_comprobante, codigo_cuenta, id_tercero, debito, credito, descripcion)
                VALUES (?, ?, '11111111111', 0.0, ?, ?)
            """, (id_comprobante, cuenta_contra, total_ajuste, concepto))
        else:
            cuenta_contra = '519595'
            cursor.execute("""
                INSERT INTO comprobantes_detalle (id_comprobante, codigo_cuenta, id_tercero, debito, credito, descripcion)
                VALUES (?, ?, '11111111111', ?, 0.0, ?)
            """, (id_comprobante, cuenta_contra, total_ajuste, concepto))
            cursor.execute("""
                INSERT INTO comprobantes_detalle (id_comprobante, codigo_cuenta, id_tercero, debito, credito, descripcion)
                VALUES (?, ?, '11111111111', 0.0, ?, ?)
            """, (id_comprobante, cuenta_inventario, total_ajuste, concepto))
            
        return True, "Ajuste interno exitoso"

    def anular_conteo_fisico(self, id_conteo, id_usuario):
        """Anula una auditoría física de inventario."""
        conn = self.db.connect()
        cursor = conn.cursor()
        try:
            cursor.execute("SELECT estado FROM inventario_conteos WHERE id = ?", (id_conteo,))
            state = cursor.fetchone()
            if not state or state[0] != 'BORRADOR':
                return False, "Solo se pueden anular auditorías físicas en estado BORRADOR."
                
            cursor.execute("UPDATE inventario_conteos SET estado = 'ANULADO' WHERE id = ?", (id_conteo,))
            conn.commit()
            return True, "Auditoría física anulada correctamente."
        except Exception as e:
            return False, f"Error al anular conteo: {str(e)}"
        finally:
            conn.close()

    def obtener_valoracion_inventario(self, id_bodega=None):
        """Retorna la valoración total de inventario (Stock x Costo Promedio)."""
        conn = self.db.connect()
        cursor = conn.cursor()
        
        if id_bodega and int(id_bodega) > 0:
            query = """
                SELECT p.id, p.sku, p.nombre, cat.nombre AS categoria, 
                       b.nombre AS bodega_nombre, COALESCE(e.cantidad, 0.0) AS cantidad,
                       COALESCE(p.costo_promedio, 0.0) AS costo_promedio,
                       (COALESCE(e.cantidad, 0.0) * COALESCE(p.costo_promedio, 0.0)) AS valor_total
                FROM productos p
                JOIN existencias e ON p.id = e.id_producto
                JOIN bodegas b ON e.id_bodega = b.id
                LEFT JOIN categorias cat ON p.id_categoria = cat.id
                WHERE p.activo = 1 AND b.id = ?
                ORDER BY p.nombre ASC
            """
            cursor.execute(query, (id_bodega,))
        else:
            query = """
                SELECT p.id, p.sku, p.nombre, cat.nombre AS categoria, 
                       b.nombre AS bodega_nombre, COALESCE(e.cantidad, 0.0) AS cantidad,
                       COALESCE(p.costo_promedio, 0.0) AS costo_promedio,
                       (COALESCE(e.cantidad, 0.0) * COALESCE(p.costo_promedio, 0.0)) AS valor_total
                FROM productos p
                JOIN existencias e ON p.id = e.id_producto
                JOIN bodegas b ON e.id_bodega = b.id
                LEFT JOIN categorias cat ON p.id_categoria = cat.id
                WHERE p.activo = 1
                ORDER BY p.nombre ASC
            """
            cursor.execute(query)
            
        rows = cursor.fetchall()
        conn.close()
        
        valoracion = []
        for r in rows:
            valoracion.append({
                "id_producto": r[0],
                "sku": r[1],
                "nombre": r[2],
                "categoria": r[3] or "GENERAL",
                "bodega_nombre": r[4],
                "cantidad": r[5],
                "costo_promedio": r[6],
                "valor_total": r[7]
            })
        return valoracion
