from core.database_manager import DatabaseManager

class InventoryLogic:
    def __init__(self, db_manager):
        self.db = db_manager

    def registrar_producto(self, sku, referencia, nombre, descripcion, ext_1, ext_2, linea, sub_linea, id_categoria, id_unidad, precio_venta, punto_reorden=0, porcentaje_iva=0.00, id_usuario=1, codigo_barras_ean=None, codigo_unspsc=None, unidad_medida_dian='94', tipo_item='PRODUCTO', porcentaje_inc=0.00, es_perecedero=0, imagen='/uploads/default_shoe.png'):
        query = """
        INSERT INTO productos (sku, referencia, nombre, descripcion, ext_1, ext_2, linea, sub_linea, id_categoria, id_unidad, precio_venta, punto_reorden, porcentaje_iva, id_usuario_crea, codigo_barras_ean, codigo_unspsc, unidad_medida_dian, tipo_item, porcentaje_inc, es_perecedero, imagen)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """
        params = (sku, referencia, nombre, descripcion, ext_1, ext_2, linea, sub_linea, id_categoria, id_unidad, precio_venta, punto_reorden, porcentaje_iva, id_usuario, codigo_barras_ean, codigo_unspsc, unidad_medida_dian, tipo_item, porcentaje_inc, es_perecedero, imagen)
        success, msg = self.db.execute_transaction([(query, params)])
        return success, msg

    def actualizar_producto(self, id_prod, data, id_usuario=1):
        """
        data: Diccionario con los campos a actualizar
        """
        # 1. Obtener datos previos para auditoría
        conn = self.db.connect()
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM productos WHERE id = ?", (id_prod,))
        old_data = str(cursor.fetchone())
        
        # 2. Construir UPDATE dinámico
        fields = ", ".join([f"{k} = ?" for k in data.keys()])
        query = f"UPDATE productos SET {fields}, id_usuario_modif = ?, fecha_modificacion = CURRENT_TIMESTAMP WHERE id = ?"
        params = list(data.values()) + [id_usuario, id_prod]
        
        # 3. Registrar en Auditoría
        new_data = str(data)
        query_aud = "INSERT INTO auditoria (tabla_afectada, id_registro, accion, id_usuario, datos_anteriores, datos_nuevos) VALUES (?, ?, ?, ?, ?, ?)"
        params_aud = ('productos', id_prod, 'MODIFICACION', id_usuario, old_data, new_data)
        
        success, msg = self.db.execute_transaction([(query, params), (query_aud, params_aud)])
        return success, msg


    def obtener_lista_productos(self):
        conn = self.db.connect()
        cursor = conn.cursor()
        query = """
            SELECT p.id, p.sku, p.referencia, p.nombre, p.linea, p.ext_1, p.ext_2, p.precio_venta, 
                   p.porcentaje_iva, p.porcentaje_inc, p.es_perecedero, p.sub_linea, p.imagen, p.activo, 
                   p.tipo_item, p.id_unidad, u.abreviacion 
            FROM productos p
            LEFT JOIN unidades_medida u ON p.id_unidad = u.id
        """
        cursor.execute(query)
        results = cursor.fetchall()
        conn.close()
        return results


    def registrar_movimiento(self, id_producto, id_bodega, tipo, cantidad, costo_unitario, documento_ref, observaciones="", cursor=None):
        """
        Registra un movimiento en el Kardex y actualiza las existencias de forma atómica.
        tipo: 'ENTRADA', 'SALIDA', 'AJUSTE', 'TRASLADO'
        """
        # 1. Insertar en Kardex
        query_kardex = """
        INSERT INTO kardex (id_producto, id_bodega, tipo_movimiento, cantidad, costo_unitario, documento_referencia, observaciones)
        VALUES (?, ?, ?, ?, ?, ?, ?)
        """
        params_kardex = (id_producto, id_bodega, tipo.upper(), cantidad, costo_unitario, documento_ref, observaciones)

        # 2. Calcular nueva cantidad para 'existencias'
        # Si es SALIDA, la cantidad debe restar.
        ajuste_cantidad = cantidad if tipo.upper() in ['ENTRADA', 'AJUSTE'] else -cantidad
        
        query_existencias = """
        INSERT INTO existencias (id_producto, id_bodega, cantidad)
        VALUES (?, ?, ?)
        ON CONFLICT(id_producto, id_bodega) DO UPDATE SET
        cantidad = cantidad + ?
        """
        params_existencias = (id_producto, id_bodega, ajuste_cantidad, ajuste_cantidad)

        # 3. Si es ENTRADA, calcular y actualizar el costo promedio ponderado móvil
        nuevo_costo = None
        if tipo.upper() == 'ENTRADA':
            local_conn = None
            curr_cursor = cursor
            if curr_cursor is None:
                local_conn = self.db.connect()
                curr_cursor = local_conn.cursor()
                
            try:
                # A. Obtener stock total actual (antes de sumar la nueva entrada)
                curr_cursor.execute("SELECT SUM(cantidad) FROM existencias WHERE id_producto = ?", (id_producto,))
                row_stock = curr_cursor.fetchone()
                stock_actual = float(row_stock[0]) if (row_stock and row_stock[0] is not None) else 0.0
                
                # B. Obtener costo promedio actual
                curr_cursor.execute("SELECT costo_promedio FROM productos WHERE id = ?", (id_producto,))
                row_prod = curr_cursor.fetchone()
                costo_actual = float(row_prod[0]) if (row_prod and row_prod[0] is not None) else 0.0
                
                # C. Calcular promedio ponderado
                cantidad_entrada = float(cantidad)
                costo_entrada = float(costo_unitario)
                
                total_stock_nuevo = stock_actual + cantidad_entrada
                if total_stock_nuevo > 0:
                    nuevo_costo = ((stock_actual * costo_actual) + (cantidad_entrada * costo_entrada)) / total_stock_nuevo
                else:
                    nuevo_costo = costo_entrada
                nuevo_costo = round(nuevo_costo, 2)
            finally:
                if local_conn:
                    local_conn.close()

        if cursor is not None:
            cursor.execute(query_kardex, params_kardex)
            cursor.execute(query_existencias, params_existencias)
            if nuevo_costo is not None:
                cursor.execute("UPDATE productos SET costo_promedio = ? WHERE id = ?", (nuevo_costo, id_producto))
            return True, "Operación exitosa"
        else:
            conn = self.db.connect()
            cursor_tx = conn.cursor()
            try:
                cursor_tx.execute(query_kardex, params_kardex)
                cursor_tx.execute(query_existencias, params_existencias)
                if nuevo_costo is not None:
                    cursor_tx.execute("UPDATE productos SET costo_promedio = ? WHERE id = ?", (nuevo_costo, id_producto))
                conn.commit()
                return True, "Operación exitosa"
            except Exception as e:
                conn.rollback()
                return False, str(e)
            finally:
                conn.close()

    def obtener_existencias(self, id_producto=None):
        conn = self.db.connect()
        cursor = conn.cursor()
        if id_producto:
            query = "SELECT p.nombre, b.nombre, e.cantidad FROM existencias e JOIN productos p ON e.id_producto = p.id JOIN bodegas b ON e.id_bodega = b.id WHERE p.id = ?"
            cursor.execute(query, (id_producto,))
        else:
            query = "SELECT p.nombre, b.nombre, e.cantidad FROM existencias e JOIN productos p ON e.id_producto = p.id JOIN bodegas b ON e.id_bodega = b.id"
            cursor.execute(query)
        
        results = cursor.fetchall()
        conn.close()
        return results

    def obtener_siguiente_id(self):
        conn = self.db.connect()
        cursor = conn.cursor()
        cursor.execute("SELECT MAX(id) FROM productos")
        result = cursor.fetchone()[0]
        conn.close()
        return (result or 0) + 1

    def registrar_traslado(self, id_producto, id_bodega_origen, id_bodega_destino, cantidad, id_usuario=1, observaciones=""):
        """Realiza un traslado de mercancía entre bodegas de forma atómica y controlada."""
        cantidad = float(cantidad)
        if cantidad <= 0:
            return False, "La cantidad a trasladar debe ser mayor a cero."
        if id_bodega_origen == id_bodega_destino:
            return False, "La bodega de origen y destino no pueden ser la misma."

        conn = self.db.connect()
        cursor = conn.cursor()
        try:
            # 1. Verificar stock en bodega origen
            cursor.execute("SELECT cantidad FROM existencias WHERE id_producto = ? AND id_bodega = ?", (id_producto, id_bodega_origen))
            row = cursor.fetchone()
            stock_origen = float(row[0]) if row else 0.0
            if stock_origen < cantidad:
                return False, f"Stock insuficiente en bodega origen. Disponible: {stock_origen}"

            # 2. Obtener costo promedio del producto
            cursor.execute("SELECT costo_promedio FROM productos WHERE id = ?", (id_producto,))
            row_p = cursor.fetchone()
            costo_unit = float(row_p[0]) if row_p else 0.0

            # 3. Realizar transacción de traslado
            cursor.execute("""
                UPDATE existencias SET cantidad = cantidad - ?
                WHERE id_producto = ? AND id_bodega = ?
            """, (cantidad, id_producto, id_bodega_origen))

            cursor.execute("""
                INSERT INTO existencias (id_producto, id_bodega, cantidad)
                VALUES (?, ?, ?)
                ON CONFLICT(id_producto, id_bodega) DO UPDATE SET
                cantidad = cantidad + ?
            """, (id_producto, id_bodega_destino, cantidad, cantidad))

            cursor.execute("""
                INSERT INTO kardex (id_producto, id_bodega, tipo_movimiento, cantidad, costo_unitario, documento_referencia, observaciones)
                VALUES (?, ?, 'TRASLADO', ?, ?, ?, ?)
            """, (id_producto, id_bodega_origen, cantidad, costo_unit, "TRAS-SALIDA", f"TRASLADO A BODEGA {id_bodega_destino}. {observaciones}"))

            cursor.execute("""
                INSERT INTO kardex (id_producto, id_bodega, tipo_movimiento, cantidad, costo_unitario, documento_referencia, observaciones)
                VALUES (?, ?, 'TRASLADO', ?, ?, ?, ?)
            """, (id_producto, id_bodega_destino, cantidad, costo_unit, "TRAS-ENTRADA", f"TRASLADO DESDE BODEGA {id_bodega_origen}. {observaciones}"))

            cursor.execute("""
                INSERT INTO auditoria (tabla_afectada, id_registro, accion, id_usuario, datos_nuevos)
                VALUES (?, ?, ?, ?, ?)
            """, ('existencias', id_producto, 'TRASLADO', id_usuario, f"Traslado de {cantidad} de Bodega {id_bodega_origen} a {id_bodega_destino}"))

            conn.commit()
            return True, f"Traslado de {cantidad} unidades realizado correctamente."
        except Exception as e:
            conn.rollback()
            return False, f"Error al procesar traslado: {str(e)}"
        finally:
            conn.close()

    def obtener_bodegas(self):
        """Retorna el listado de bodegas con el nombre de su sucursal asociada."""
        conn = self.db.connect()
        cursor = conn.cursor()
        query = """
            SELECT b.id, b.nombre, b.ubicacion, b.id_sucursal, s.nombre AS sucursal_nombre, b.es_virtual
            FROM bodegas b
            LEFT JOIN sucursales s ON b.id_sucursal = s.id
            ORDER BY b.id ASC
        """
        cursor.execute(query)
        rows = cursor.fetchall()
        conn.close()
        
        bodegas = []
        for r in rows:
            bodegas.append({
                "id": r[0],
                "nombre": r[1],
                "ubicacion": r[2] or "",
                "id_sucursal": r[3] or 1,
                "sucursal_nombre": r[4] or "N/A",
                "es_virtual": r[5] or 0
            })
        return bodegas

    def crear_bodega(self, nombre, ubicacion="", id_sucursal=1, es_virtual=0):
        """Crea una nueva bodega física o virtual."""
        nombre = nombre.strip().upper()
        if not nombre:
            return False, "El nombre de la bodega es obligatorio."

        conn = self.db.connect()
        cursor = conn.cursor()
        try:
            cursor.execute("SELECT id FROM bodegas WHERE nombre = ?", (nombre,))
            if cursor.fetchone():
                return False, f"Ya existe una bodega con el nombre '{nombre}'."

            cursor.execute("""
                INSERT INTO bodegas (nombre, ubicacion, id_sucursal, es_virtual)
                VALUES (?, ?, ?, ?)
            """, (nombre, ubicacion, id_sucursal, int(es_virtual)))
            conn.commit()
            return True, f"Bodega '{nombre}' creada exitosamente."
        except Exception as e:
            return False, f"Error al crear bodega: {str(e)}"
        finally:
            conn.close()

    def actualizar_bodega(self, id_bodega, nombre, ubicacion, id_sucursal, es_virtual):
        """Actualiza los datos de una bodega."""
        nombre = nombre.strip().upper()
        if not nombre:
            return False, "El nombre de la bodega es obligatorio."

        conn = self.db.connect()
        cursor = conn.cursor()
        try:
            cursor.execute("SELECT id FROM bodegas WHERE nombre = ? AND id <> ?", (nombre, id_bodega))
            if cursor.fetchone():
                return False, f"Ya existe otra bodega con el nombre '{nombre}'."

            cursor.execute("""
                UPDATE bodegas
                SET nombre = ?, ubicacion = ?, id_sucursal = ?, es_virtual = ?
                WHERE id = ?
            """, (nombre, ubicacion, id_sucursal, int(es_virtual), id_bodega))
            conn.commit()
            return True, f"Bodega '{nombre}' actualizada correctamente."
        except Exception as e:
            return False, f"Error al actualizar bodega: {str(e)}"
        finally:
            conn.close()



    def realizar_traslado(self, id_producto, cantidad, id_bodega_origen, id_bodega_destino, id_usuario, observaciones=""):
        if id_bodega_origen == id_bodega_destino:
            return False, "Bodega de origen y destino no pueden ser la misma."
        if cantidad <= 0:
            return False, "Cantidad debe ser mayor a 0."
            
        import datetime
        conn = self.db.connect()
        cursor = conn.cursor()
        try:
            # 1. Validar stock origen
            cursor.execute("SELECT cantidad FROM existencias WHERE id_producto = ? AND id_bodega = ?", (id_producto, id_bodega_origen))
            stock_row = cursor.fetchone()
            stock_origen = float(stock_row[0]) if stock_row else 0.0
            if stock_origen < cantidad:
                raise ValueError("Stock insuficiente en la bodega de origen.")
                
            cursor.execute("SELECT costo_promedio FROM productos WHERE id = ?", (id_producto,))
            costo_row = cursor.fetchone()
            costo_u = float(costo_row[0]) if (costo_row and costo_row[0] is not None) else 0.0
            
            doc_ref = f"TRAS-{datetime.datetime.now().strftime('%Y%m%d%H%M%S')}"
            
            # 2. Registrar Salida
            self.registrar_movimiento(id_producto, id_bodega_origen, 'SALIDA', cantidad, costo_u, doc_ref, f"Traslado a Bodega {id_bodega_destino}: {observaciones}", cursor)
            
            # 3. Registrar Entrada
            self.registrar_movimiento(id_producto, id_bodega_destino, 'ENTRADA', cantidad, costo_u, doc_ref, f"Traslado desde Bodega {id_bodega_origen}: {observaciones}", cursor)
            
            # 4. Auditoría
            cursor.execute("INSERT INTO auditoria (tabla_afectada, accion, id_usuario, datos_nuevos) VALUES (?, ?, ?, ?)",
                ('existencias', 'TRASLADO', id_usuario, f"Prod:{id_producto} | Cant:{cantidad} | Org:{id_bodega_origen} -> Dest:{id_bodega_destino}"))
                
            conn.commit()
            return True, "Traslado realizado con éxito."
        except Exception as e:
            conn.rollback()
            return False, str(e)
        finally:
            conn.close()
