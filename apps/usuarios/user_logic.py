# -*- coding: utf-8 -*-
import sqlite3
from core.database_manager import DatabaseManager

class UserLogic:
    def __init__(self, db_manager: DatabaseManager):
        self.db = db_manager

    def obtener_usuarios(self):
        """Retorna el listado de usuarios con el nombre de su sucursal asociada."""
        conn = self.db.connect()
        cursor = conn.cursor()
        query = """
            SELECT u.id, u.username, u.nombre, u.rol, u.activo, u.id_sucursal, s.nombre AS sucursal_nombre
            FROM usuarios u
            LEFT JOIN sucursales s ON u.id_sucursal = s.id
            ORDER BY u.id ASC
        """
        cursor.execute(query)
        rows = cursor.fetchall()
        conn.close()
        
        users = []
        for r in rows:
            users.append({
                "id": r[0],
                "username": r[1],
                "nombre": r[2],
                "rol": r[3],
                "activo": r[4],
                "id_sucursal": r[5],
                "sucursal_nombre": r[6] or "N/A"
            })
        return users

    def crear_usuario(self, username, password, nombre, rol, id_sucursal=1):
        """Crea un nuevo usuario en el sistema con validaciones."""
        username = username.strip()
        nombre = nombre.strip()
        
        if not username or not password or not nombre:
            return False, "Todos los campos son obligatorios."
        if len(password) < 4:
            return False, "La contraseña debe tener al menos 4 caracteres."
        if rol not in ("ADMIN", "OPERADOR", "AUDITOR"):
            return False, "Rol inválido."

        conn = self.db.connect()
        cursor = conn.cursor()
        try:
            # Validar si ya existe el usuario
            cursor.execute("SELECT id FROM usuarios WHERE username = ?", (username,))
            if cursor.fetchone():
                return False, f"El nombre de usuario '{username}' ya está registrado."

            cursor.execute("""
                INSERT INTO usuarios (username, password, nombre, rol, id_sucursal, activo)
                VALUES (?, ?, ?, ?, ?, 1)
            """, (username, password, nombre, rol, id_sucursal))
            conn.commit()
            return True, f"Usuario '{username}' registrado correctamente."
        except Exception as e:
            return False, f"Error al crear usuario: {str(e)}"
        finally:
            conn.close()

    def actualizar_usuario(self, id_usuario, username, password_opt, nombre, rol, activo, id_sucursal=1):
        """Actualiza la información de un usuario. Si password_opt no se pasa, no se altera."""
        username = username.strip()
        nombre = nombre.strip()
        
        if not username or not nombre:
            return False, "El nombre y usuario son obligatorios."
        if rol not in ("ADMIN", "OPERADOR", "AUDITOR"):
            return False, "Rol inválido."

        conn = self.db.connect()
        cursor = conn.cursor()
        try:
            # Validar si el username ya lo tiene otro usuario
            cursor.execute("SELECT id FROM usuarios WHERE username = ? AND id <> ?", (username, id_usuario))
            if cursor.fetchone():
                return False, f"El nombre de usuario '{username}' ya está en uso por otro registro."

            if password_opt and len(password_opt.strip()) >= 4:
                # Actualizar con contraseña
                cursor.execute("""
                    UPDATE usuarios 
                    SET username = ?, password = ?, nombre = ?, rol = ?, activo = ?, id_sucursal = ?
                    WHERE id = ?
                """, (username, password_opt.strip(), nombre, rol, int(activo), id_sucursal, id_usuario))
            else:
                # Actualizar sin tocar contraseña
                cursor.execute("""
                    UPDATE usuarios 
                    SET username = ?, nombre = ?, rol = ?, activo = ?, id_sucursal = ?
                    WHERE id = ?
                """, (username, nombre, rol, int(activo), id_sucursal, id_usuario))
                
            conn.commit()
            return True, f"Usuario '{username}' actualizado correctamente."
        except Exception as e:
            return False, f"Error al actualizar usuario: {str(e)}"
        finally:
            conn.close()

    def cambiar_estado_activo(self, id_usuario, activo):
        """Desactiva o activa lógicamente a un usuario."""
        conn = self.db.connect()
        cursor = conn.cursor()
        try:
            cursor.execute("UPDATE usuarios SET activo = ? WHERE id = ?", (int(activo), id_usuario))
            conn.commit()
            status = "activado" if activo else "desactivado"
            return True, f"Usuario {status} correctamente."
        except Exception as e:
            return False, f"Error al cambiar estado de usuario: {str(e)}"
        finally:
            conn.close()

    def obtener_sucursales(self):
        """Retorna todas las sucursales del sistema."""
        conn = self.db.connect()
        cursor = conn.cursor()
        cursor.execute("SELECT id, codigo, nombre, direccion, telefono, ciudad, activa FROM sucursales ORDER BY id ASC")
        rows = cursor.fetchall()
        conn.close()
        
        sucursales = []
        for r in rows:
            sucursales.append({
                "id": r[0],
                "codigo": r[1],
                "nombre": r[2],
                "direccion": r[3] or "",
                "telefono": r[4] or "",
                "ciudad": r[5] or "",
                "activa": r[6]
            })
        return sucursales

    def crear_sucursal(self, codigo, nombre, direccion="", telefono="", ciudad="BOGOTA"):
        """Crea una nueva sede física."""
        codigo = codigo.strip().upper()
        nombre = nombre.strip().upper()
        if not codigo or not nombre:
            return False, "Código y Nombre son obligatorios."

        conn = self.db.connect()
        cursor = conn.cursor()
        try:
            cursor.execute("SELECT id FROM sucursales WHERE codigo = ? OR nombre = ?", (codigo, nombre))
            if cursor.fetchone():
                return False, "Ya existe una sucursal con ese código o nombre."

            cursor.execute("""
                INSERT INTO sucursales (codigo, nombre, direccion, telefono, ciudad, activa)
                VALUES (?, ?, ?, ?, ?, 1)
            """, (codigo, nombre, direccion, telefono, ciudad))
            conn.commit()
            return True, f"Sucursal '{nombre}' creada exitosamente."
        except Exception as e:
            return False, f"Error al crear sucursal: {str(e)}"
        finally:
            conn.close()

    def actualizar_sucursal(self, id_sucursal, codigo, nombre, direccion, telefono, ciudad, activa):
        """Actualiza datos de la sucursal."""
        codigo = codigo.strip().upper()
        nombre = nombre.strip().upper()
        if not codigo or not nombre:
            return False, "Código y Nombre son obligatorios."

        conn = self.db.connect()
        cursor = conn.cursor()
        try:
            cursor.execute("SELECT id FROM sucursales WHERE (codigo = ? OR nombre = ?) AND id <> ?", (codigo, nombre, id_sucursal))
            if cursor.fetchone():
                return False, "El código o nombre ya están en uso por otra sucursal."

            cursor.execute("""
                UPDATE sucursales
                SET codigo = ?, nombre = ?, direccion = ?, telefono = ?, ciudad = ?, activa = ?
                WHERE id = ?
            """, (codigo, nombre, direccion, telefono, ciudad, int(activa), id_sucursal))
            conn.commit()
            return True, f"Sucursal '{nombre}' actualizada correctamente."
        except Exception as e:
            return False, f"Error al actualizar sucursal: {str(e)}"
        finally:
            conn.close()
