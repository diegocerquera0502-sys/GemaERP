import datetime

class TableOrdersLogic:
    def __init__(self, db_manager):
        self.db = db_manager

    def crear_pedido_mesa(self, mesa: str, id_usuario: int, items: list, observaciones: str = None):
        """
        Crea un pedido de mesa en estado PENDIENTE.
        items: lista de diccionarios: [{"id_producto": int, "cantidad": float, "precio_unitario": float, "notas": str}]
        """
        conn = self.db.connect()
        cursor = conn.cursor()
        try:
            total = sum(float(item["cantidad"]) * float(item["precio_unitario"]) for item in items)
            
            cursor.execute("""
                INSERT INTO pedidos_mesas (mesa, estado, id_usuario, total, observaciones)
                VALUES (?, 'PENDIENTE', ?, ?, ?)
            """, (mesa, id_usuario, total, observaciones))
            
            id_pedido = cursor.lastrowid
            
            for item in items:
                cursor.execute("""
                    INSERT INTO pedidos_mesas_detalle (id_pedido, id_producto, cantidad, precio_unitario, estado_item, notas)
                    VALUES (?, ?, ?, ?, 'PENDIENTE', ?)
                """, (id_pedido, item["id_producto"], item["cantidad"], item["precio_unitario"], item.get("notas", "")))
            
            conn.commit()
            return True, f"Pedido registrado con éxito para {mesa}. ID: {id_pedido}"
        except Exception as e:
            conn.rollback()
            return False, f"Error al crear pedido de mesa: {str(e)}"
        finally:
            conn.close()

    def obtener_pedidos_activos(self):
        """
        Retorna todos los pedidos activos (diferentes a FACTURADO y ANULADO).
        """
        conn = self.db.connect()
        cursor = conn.cursor()
        try:
            cursor.execute("""
                SELECT p.id, p.mesa, p.estado, p.id_usuario, p.fecha, p.total, p.observaciones, u.nombre
                FROM pedidos_mesas p
                JOIN usuarios u ON p.id_usuario = u.id
                WHERE p.estado NOT IN ('FACTURADO', 'ANULADO')
                ORDER BY p.id DESC
            """)
            pedidos_raw = cursor.fetchall()
            
            pedidos = []
            for r in pedidos_raw:
                id_pedido = r[0]
                
                cursor.execute("""
                    SELECT d.id, d.id_producto, d.cantidad, d.precio_unitario, d.estado_item, d.notas, p.nombre, p.sku
                    FROM pedidos_mesas_detalle d
                    JOIN productos p ON d.id_producto = p.id
                    WHERE d.id_pedido = ?
                """, (id_pedido,))
                detalles_raw = cursor.fetchall()
                
                detalles = [
                    {
                        "id": d[0],
                        "id_producto": d[1],
                        "cantidad": float(d[2]),
                        "precio_unitario": float(d[3]),
                        "estado_item": d[4],
                        "notas": d[5],
                        "producto_nombre": d[6],
                        "sku": d[7]
                    }
                    for d in detalles_raw
                ]
                
                pedidos.append({
                    "id": r[0],
                    "mesa": r[1],
                    "estado": r[2],
                    "id_usuario": r[3],
                    "fecha": str(r[4]),
                    "total": float(r[5]),
                    "observaciones": r[6],
                    "usuario_nombre": r[7],
                    "items": detalles
                })
            return pedidos
        except Exception as e:
            print(f"Error al obtener pedidos activos: {e}")
            return []
        finally:
            conn.close()

    def obtener_detalle_pedido(self, id_pedido: int):
        """
        Retorna la información completa de un pedido específico.
        """
        conn = self.db.connect()
        cursor = conn.cursor()
        try:
            cursor.execute("""
                SELECT p.id, p.mesa, p.estado, p.id_usuario, p.fecha, p.total, p.observaciones, u.nombre
                FROM pedidos_mesas p
                JOIN usuarios u ON p.id_usuario = u.id
                WHERE p.id = ?
            """, (id_pedido,))
            r = cursor.fetchone()
            if not r:
                return None

            cursor.execute("""
                SELECT d.id, d.id_producto, d.cantidad, d.precio_unitario, d.estado_item, d.notas, p.nombre, p.sku
                FROM pedidos_mesas_detalle d
                JOIN productos p ON d.id_producto = p.id
                WHERE d.id_pedido = ?
            """, (id_pedido,))
            detalles_raw = cursor.fetchall()
            
            detalles = [
                {
                    "id": d[0],
                    "id_producto": d[1],
                    "cantidad": float(d[2]),
                    "precio_unitario": float(d[3]),
                    "estado_item": d[4],
                    "notas": d[5],
                    "producto_nombre": d[6],
                    "sku": d[7]
                }
                for d in detalles_raw
            ]
            
            return {
                "id": r[0],
                "mesa": r[1],
                "estado": r[2],
                "id_usuario": r[3],
                "fecha": str(r[4]),
                "total": float(r[5]),
                "observaciones": r[6],
                "usuario_nombre": r[7],
                "items": detalles
            }
        except Exception as e:
            print(f"Error al obtener detalle pedido {id_pedido}: {e}")
            return None
        finally:
            conn.close()

    def actualizar_estado_pedido(self, id_pedido: int, nuevo_estado: str):
        """
        Actualiza el estado general de la mesa/pedido.
        """
        conn = self.db.connect()
        cursor = conn.cursor()
        try:
            cursor.execute("""
                UPDATE pedidos_mesas
                SET estado = ?
                WHERE id = ?
            """, (nuevo_estado, id_pedido))
            conn.commit()
            return True, f"Estado del pedido {id_pedido} cambiado a {nuevo_estado}."
        except Exception as e:
            conn.rollback()
            return False, f"Error al cambiar estado: {str(e)}"
        finally:
            conn.close()

    def actualizar_estado_item(self, id_pedido: int, id_item: int, nuevo_estado_item: str):
        """
        Actualiza el estado de preparación de un plato específico dentro de un pedido de cocina.
        """
        conn = self.db.connect()
        cursor = conn.cursor()
        try:
            cursor.execute("""
                UPDATE pedidos_mesas_detalle
                SET estado_item = ?
                WHERE id_pedido = ? AND id = ?
            """, (nuevo_estado_item, id_pedido, id_item))
            
            cursor.execute("""
                SELECT COUNT(*) FROM pedidos_mesas_detalle
                WHERE id_pedido = ? AND estado_item != 'LISTO'
            """, (id_pedido,))
            pendientes = cursor.fetchone()[0]
            
            if pendientes == 0:
                cursor.execute("""
                    UPDATE pedidos_mesas
                    SET estado = 'LISTO'
                    WHERE id = ? AND estado IN ('PENDIENTE', 'PREPARANDO')
                """, (id_pedido,))
            else:
                if nuevo_estado_item == 'PREPARANDO':
                    cursor.execute("""
                        UPDATE pedidos_mesas
                        SET estado = 'PREPARANDO'
                        WHERE id = ? AND estado = 'PENDIENTE'
                    """, (id_pedido,))
            
            conn.commit()
            return True, f"Estado del ítem {id_item} actualizado a {nuevo_estado_item}."
        except Exception as e:
            conn.rollback()
            return False, f"Error al actualizar ítem: {str(e)}"
        finally:
            conn.close()

    def marcar_pedido_facturado(self, id_pedido: int):
        """
        Marca la mesa como FACTURADO para liberarla.
        """
        return self.actualizar_estado_pedido(id_pedido, 'FACTURADO')
