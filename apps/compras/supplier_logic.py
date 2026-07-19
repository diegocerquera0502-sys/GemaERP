class SupplierLogic:
    def __init__(self, db_manager):
        self.db = db_manager

    def registrar_proveedor(self, nit, razon_social, nombre_comercial, telefono, email, direccion, ciudad, lead_time=0, regimen_fiscal='NO RESPONSABLE', porcentaje_retefuente=0.00, condicion_pago='Contado', id_usuario=1, tipo_documento='NIT', digito_verificacion='', porcentaje_reteiva=0.00, porcentaje_reteica=0.00, responsabilidades_fiscales='R-99-PN', codigo_ciiu=None, tipo_persona='JURIDICA', departamento='BOGOTA D.C.', banco_nombre=None, banco_tipo_cuenta='AHORROS', banco_numero_cuenta=None):
        query = """
        INSERT INTO proveedores (nit, razon_social, nombre_comercial, telefono, email, direccion, ciudad, lead_time_dias, regimen_fiscal, porcentaje_retefuente, condicion_pago, id_usuario_crea, tipo_documento, digito_verificacion, porcentaje_reteiva, porcentaje_reteica, responsabilidades_fiscales, codigo_ciiu, tipo_persona, departamento, banco_nombre, banco_tipo_cuenta, banco_numero_cuenta)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """
        params = (nit, razon_social, nombre_comercial, telefono, email, direccion, ciudad, lead_time, regimen_fiscal, porcentaje_retefuente, condicion_pago, id_usuario, tipo_documento, digito_verificacion, porcentaje_reteiva, porcentaje_reteica, responsabilidades_fiscales, codigo_ciiu, tipo_persona, departamento, banco_nombre, banco_tipo_cuenta, banco_numero_cuenta)
        return self.db.execute_transaction([(query, params)])

    def actualizar_proveedor(self, id_prov, data, id_usuario=1):
        """
        data: Diccionario con los campos a actualizar
        """
        # 1. Auditoría: Datos previos
        conn = self.db.connect()
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM proveedores WHERE id = ?", (id_prov,))
        old_data = str(cursor.fetchone())
        
        # 2. Update dinámico
        fields = ", ".join([f"{k} = ?" for k in data.keys()])
        query = f"UPDATE proveedores SET {fields}, id_usuario_modif = ?, fecha_modificacion = CURRENT_TIMESTAMP WHERE id = ?"
        params = list(data.values()) + [id_usuario, id_prov]
        
        # 3. Registrar auditoría
        query_aud = "INSERT INTO auditoria (tabla_afectada, id_registro, accion, id_usuario, datos_anteriores, datos_nuevos) VALUES (?, ?, ?, ?, ?, ?)"
        params_aud = ('proveedores', id_prov, 'MODIFICACION', id_usuario, old_data, str(data))
        
        return self.db.execute_transaction([(query, params), (query_aud, params_aud)])

    def obtener_proveedores(self, activo=None):
        conn = self.db.connect()
        cursor = conn.cursor()
        if activo is None:
            query = """
                SELECT id, nit, razon_social, telefono, ciudad, lead_time_dias, 
                       porcentaje_retefuente, porcentaje_reteiva, porcentaje_reteica, activo,
                       email, direccion, tipo_persona, digito_verificacion, regimen_fiscal, 
                       condicion_pago, banco_nombre, banco_tipo_cuenta, banco_numero_cuenta 
                FROM proveedores
            """
            cursor.execute(query)
        else:
            query = """
                SELECT id, nit, razon_social, telefono, ciudad, lead_time_dias, 
                       porcentaje_retefuente, porcentaje_reteiva, porcentaje_reteica, activo,
                       email, direccion, tipo_persona, digito_verificacion, regimen_fiscal, 
                       condicion_pago, banco_nombre, banco_tipo_cuenta, banco_numero_cuenta 
                FROM proveedores 
                WHERE activo = ?
            """
            cursor.execute(query, (1 if activo else 0,))
        results = cursor.fetchall()
        conn.close()
        return results

    def buscar_proveedor_por_nit(self, nit):
        conn = self.db.connect()
        cursor = conn.cursor()
        query = "SELECT * FROM proveedores WHERE nit = ?"
        cursor.execute(query, (nit,))
        result = cursor.fetchone()
        conn.close()
        return result
