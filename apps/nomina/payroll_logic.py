import sqlite3
import datetime
import hashlib

class PayrollLogic:
    SMMLV = 1750905.00
    AUX_TRANSPORTE = 249095.00
    
    RIESGOS_ARL = {
        'CLASE I': 0.00522,
        'CLASE II': 0.01044,
        'CLASE III': 0.02436,
        'CLASE IV': 0.04350,
        'CLASE V': 0.06960
    }

    def __init__(self, db_manager):
        self.db = db_manager

    # --- CRUD DE EMPLEADOS ---
    def obtener_empleados(self, activos_only=False):
        conn = self.db.connect()
        cursor = conn.cursor()
        if activos_only:
            cursor.execute("""
                SELECT id, tipo_documento, documento, nombre_completo, telefono, email, 
                       direccion, banco_nombre, banco_tipo_cuenta, banco_numero_cuenta, 
                       salario_base, tipo_contrato, fecha_ingreso, fecha_retiro, riesgo_arl, activo
                FROM empleados WHERE activo = 1 ORDER BY nombre_completo ASC
            """)
        else:
            cursor.execute("""
                SELECT id, tipo_documento, documento, nombre_completo, telefono, email, 
                       direccion, banco_nombre, banco_tipo_cuenta, banco_numero_cuenta, 
                       salario_base, tipo_contrato, fecha_ingreso, fecha_retiro, riesgo_arl, activo
                FROM empleados ORDER BY nombre_completo ASC
            """)
        res = cursor.fetchall()
        conn.close()
        return res

    def registrar_empleado(self, tipo_documento, documento, nombre_completo, telefono, email, 
                           direccion, banco_nombre, banco_tipo_cuenta, banco_numero_cuenta, 
                           salario_base, tipo_contrato, fecha_ingreso, riesgo_arl, activo=1):
        
        query = """
            INSERT INTO empleados (
                tipo_documento, documento, nombre_completo, telefono, email, 
                direccion, banco_nombre, banco_tipo_cuenta, banco_numero_cuenta, 
                salario_base, tipo_contrato, fecha_ingreso, riesgo_arl, activo
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """
        params = (
            tipo_documento, documento.strip(), nombre_completo.strip().upper(), telefono, email,
            direccion, banco_nombre, banco_tipo_cuenta, banco_numero_cuenta,
            float(salario_base), tipo_contrato, fecha_ingreso, riesgo_arl, int(activo)
        )
        
        success, msg = self.db.execute_transaction([(query, params)])
        if success:
            return True, "Empleado registrado correctamente."
        else:
            return False, f"Error al registrar empleado: {msg}"

    def actualizar_empleado(self, id_empleado, tipo_documento, documento, nombre_completo, telefono, email, 
                             direccion, banco_nombre, banco_tipo_cuenta, banco_numero_cuenta, 
                             salario_base, tipo_contrato, fecha_ingreso, fecha_retiro, riesgo_arl, activo):
        
        query = """
            UPDATE empleados SET
                tipo_documento = ?, documento = ?, nombre_completo = ?, telefono = ?, email = ?, 
                direccion = ?, banco_nombre = ?, banco_tipo_cuenta = ?, banco_numero_cuenta = ?, 
                salario_base = ?, tipo_contrato = ?, fecha_ingreso = ?, fecha_retiro = ?, riesgo_arl = ?, activo = ?
            WHERE id = ?
        """
        params = (
            tipo_documento, documento.strip(), nombre_completo.strip().upper(), telefono, email,
            direccion, banco_nombre, banco_tipo_cuenta, banco_numero_cuenta,
            float(salario_base), tipo_contrato, fecha_ingreso, 
            fecha_retiro if fecha_retiro else None, riesgo_arl, int(activo), id_empleado
        )
        
        success, msg = self.db.execute_transaction([(query, params)])
        if success:
            return True, "Empleado actualizado correctamente."
        else:
            return False, f"Error al actualizar empleado: {msg}"

    # --- LÓGICA DE LIQUIDACIÓN DE NÓMINA ---
    def calcular_valores_empleado(self, salario_base, riesgo_arl, dias_trabajados, 
                                  horas_extras=0.0, otros_devengados=0.0, otras_deducciones=0.0):
        # 1. Devengados
        salario_devengado = (salario_base / 30.0) * dias_trabajados
        
        # Auxilio de transporte (se paga proporcional a los días laborados si el salario base <= 2 SMMLV)
        tiene_auxilio = salario_base <= (2 * self.SMMLV)
        auxilio_transporte = (self.AUX_TRANSPORTE / 30.0) * dias_trabajados if tiene_auxilio else 0.0
        
        total_devengado = salario_devengado + auxilio_transporte + horas_extras + otros_devengados
        
        # 2. IBC (Ingreso Base de Cotización para Salud, Pensión, ARL, CCF)
        # En Colombia, el auxilio de transporte no hace base para la seguridad social.
        ibc = salario_devengado + horas_extras + otros_devengados
        
        # 3. Deducciones del Empleado
        deduccion_salud = ibc * 0.04
        deduccion_pension = ibc * 0.04
        
        # Fondo de Solidaridad Pensional (FSP)
        # Se calcula el 1% si el IBC >= 4 SMMLV
        deduccion_fsp = ibc * 0.01 if ibc >= (4 * self.SMMLV) else 0.0
        
        total_deducido = deduccion_salud + deduccion_pension + deduccion_fsp + otras_deducciones
        neto_pagar = total_devengado - total_deducido
        
        # 4. Aportes Patronales (Costo del Empleador)
        aporte_salud_patron = ibc * 0.085
        aporte_pension_patron = ibc * 0.12
        tasa_arl = self.RIESGOS_ARL.get(riesgo_arl, 0.00522)
        aporte_arl_patron = ibc * tasa_arl
        aporte_ccf_patron = ibc * 0.04
        
        # 5. Provisiones para Prestaciones Sociales
        # Cesantías y Prima toman como base todo lo devengado (incluido el auxilio de transporte)
        base_prestaciones = salario_devengado + auxilio_transporte + horas_extras + otros_devengados
        
        provision_cesantias = base_prestaciones * 0.0833
        # Intereses de cesantías: 12% anual sobre las cesantías provistas (1% mensual)
        provision_intereses_cesantias = provision_cesantias * 0.12
        provision_prima = base_prestaciones * 0.0833
        
        # Vacaciones: no incluyen el auxilio de transporte en su base, se provisiona sobre el básico devengado
        provision_vacaciones = salario_devengado * 0.0417

        # Redondear todos los valores a 2 decimales para la precisión contable de partida doble
        return {
            "salario_devengado": round(salario_devengado, 2),
            "auxilio_transporte": round(auxilio_transporte, 2),
            "total_devengado": round(total_devengado, 2),
            "ibc": round(ibc, 2),
            "deduccion_salud": round(deduccion_salud, 2),
            "deduccion_pension": round(deduccion_pension, 2),
            "deduccion_fsp": round(deduccion_fsp, 2),
            "total_deducido": round(total_deducido, 2),
            "neto_pagar": round(neto_pagar, 2),
            "aporte_salud_patron": round(aporte_salud_patron, 2),
            "aporte_pension_patron": round(aporte_pension_patron, 2),
            "aporte_arl_patron": round(aporte_arl_patron, 2),
            "aporte_ccf_patron": round(aporte_ccf_patron, 2),
            "provision_cesantias": round(provision_cesantias, 2),
            "provision_intereses_cesantias": round(provision_intereses_cesantias, 2),
            "provision_prima": round(provision_prima, 2),
            "provision_vacaciones": round(provision_vacaciones, 2)
        }

    def generar_periodo_nomina(self, mes, anio):
        """
        Genera el borrador de nómina mensual para todos los empleados activos.
        Si ya existe una nómina para ese mes y año en estado BORRADOR, se limpia y se vuelve a generar.
        """
        conn = self.db.connect()
        cursor = conn.cursor()
        try:
            # 1. Validar si ya existe
            cursor.execute("SELECT id, estado FROM nominas WHERE mes = ? AND anio = ?", (mes, anio))
            existente = cursor.fetchone()
            
            if existente:
                id_nomina, estado = existente
                if estado != 'BORRADOR':
                    return False, f"La nómina del período {mes}/{anio} ya se encuentra liquidada y no puede ser modificada."
                # Si es borrador, eliminamos los detalles anteriores para re-generar
                cursor.execute("DELETE FROM nominas_detalle WHERE id_nomina = ?", (id_nomina,))
            else:
                # Si no existe, crear la cabecera
                hoy_str = datetime.date.today().strftime("%Y-%m-%d")
                cursor.execute("""
                    INSERT INTO nominas (mes, anio, fecha_liquidacion, estado)
                    VALUES (?, ?, ?, 'BORRADOR')
                """, (mes, anio, hoy_str))
                id_nomina = cursor.lastrowid

            # 2. Consultar empleados activos
            cursor.execute("""
                SELECT id, salario_base, riesgo_arl FROM empleados 
                WHERE activo = 1 AND fecha_ingreso <= ?
            """, (f"{anio}-{str(mes).zfill(2)}-30",)) # Simplificación para empleados ingresados en el período
            empleados = cursor.fetchall()
            
            if not empleados:
                conn.rollback()
                return False, "No hay empleados activos registrados para este período."

            # 3. Procesar y guardar el detalle de cada empleado con valores por defecto (30 días)
            for id_emp, salario_base, riesgo_arl in empleados:
                calcs = self.calcular_valores_empleado(
                    salario_base=salario_base,
                    riesgo_arl=riesgo_arl,
                    dias_trabajados=30,
                    horas_extras=0.0,
                    otros_devengados=0.0,
                    otras_deducciones=0.0
                )
                
                cursor.execute("""
                    INSERT INTO nominas_detalle (
                        id_nomina, id_empleado, dias_trabajados, salario_devengado, auxilio_transporte,
                        horas_extras_recargos, otros_devengados, deduccion_salud, deduccion_pension,
                        deduccion_fsp, otras_deducciones, total_devengado, total_deducido, neto_pagar,
                        ibc, aporte_salud_patron, aporte_pension_patron, aporte_arl_patron, aporte_ccf_patron,
                        provision_cesantias, provision_intereses_cesantias, provision_prima, provision_vacaciones
                    ) VALUES (?, ?, 30, ?, ?, 0.0, 0.0, ?, ?, ?, 0.0, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """, (
                    id_nomina, id_emp,
                    calcs["salario_devengado"], calcs["auxilio_transporte"],
                    calcs["deduccion_salud"], calcs["deduccion_pension"], calcs["deduccion_fsp"],
                    calcs["total_devengado"], calcs["total_deducido"], calcs["neto_pagar"], calcs["ibc"],
                    calcs["aporte_salud_patron"], calcs["aporte_pension_patron"], calcs["aporte_arl_patron"], calcs["aporte_ccf_patron"],
                    calcs["provision_cesantias"], calcs["provision_intereses_cesantias"], calcs["provision_prima"], calcs["provision_vacaciones"]
                ))

            # 4. Recalcular totales de la cabecera
            self._recalcular_totales_cabecera_tx(cursor, id_nomina)
            
            conn.commit()
            return True, id_nomina
        except Exception as e:
            conn.rollback()
            return False, str(e)
        finally:
            conn.close()

    def _recalcular_totales_cabecera_tx(self, cursor, id_nomina):
        cursor.execute("""
            SELECT SUM(total_devengado), SUM(total_deducido), SUM(neto_pagar)
            FROM nominas_detalle WHERE id_nomina = ?
        """, (id_nomina,))
        sumas = cursor.fetchone()
        
        tot_dev = round(sumas[0] or 0.0, 2)
        tot_ded = round(sumas[1] or 0.0, 2)
        tot_neto = round(sumas[2] or 0.0, 2)
        
        cursor.execute("""
            UPDATE nominas SET
                total_devengados = ?,
                total_deducciones = ?,
                total_neto = ?
            WHERE id = ?
        """, (tot_dev, tot_ded, tot_neto, id_nomina))

    def obtener_detalle_nomina_periodo(self, id_nomina):
        conn = self.db.connect()
        cursor = conn.cursor()
        
        # 1. Cabecera
        cursor.execute("SELECT id, mes, anio, fecha_liquidacion, estado, total_devengados, total_deducciones, total_neto, cune FROM nominas WHERE id = ?", (id_nomina,))
        cab_row = cursor.fetchone()
        if not cab_row:
            conn.close()
            return None, []
            
        cabecera = {
            "id": cab_row[0],
            "mes": cab_row[1],
            "anio": cab_row[2],
            "fecha_liquidacion": cab_row[3],
            "estado": cab_row[4],
            "total_devengados": cab_row[5],
            "total_deducciones": cab_row[6],
            "total_neto": cab_row[7],
            "cune": cab_row[8]
        }
        
        # 2. Detalles de Empleados
        cursor.execute("""
            SELECT nd.id, nd.id_empleado, emp.nombre_completo, emp.documento, emp.salario_base, emp.riesgo_arl,
                   nd.dias_trabajados, nd.salario_devengado, nd.auxilio_transporte, nd.horas_extras_recargos, nd.otros_devengados,
                   nd.deduccion_salud, nd.deduccion_pension, nd.deduccion_fsp, nd.otras_deducciones,
                   nd.total_devengado, nd.total_deducido, nd.neto_pagar, nd.ibc,
                   nd.aporte_salud_patron, nd.aporte_pension_patron, nd.aporte_arl_patron, nd.aporte_ccf_patron,
                   nd.provision_cesantias, nd.provision_intereses_cesantias, nd.provision_prima, nd.provision_vacaciones
            FROM nominas_detalle nd
            JOIN empleados emp ON nd.id_empleado = emp.id
            WHERE nd.id_nomina = ?
            ORDER BY emp.nombre_completo ASC
        """, (id_nomina,))
        
        detalles = []
        for r in cursor.fetchall():
            detalles.append({
                "id": r[0],
                "id_empleado": r[1],
                "nombre_completo": r[2],
                "documento": r[3],
                "salario_base": r[4],
                "riesgo_arl": r[5],
                "dias_trabajados": r[6],
                "salario_devengado": r[7],
                "auxilio_transporte": r[8],
                "horas_extras_recargos": r[9],
                "otros_devengados": r[10],
                "deduccion_salud": r[11],
                "deduccion_pension": r[12],
                "deduccion_fsp": r[13],
                "otras_deducciones": r[14],
                "total_devengado": r[15],
                "total_deducido": r[16],
                "neto_pagar": r[17],
                "ibc": r[18],
                "aporte_salud_patron": r[19],
                "aporte_pension_patron": r[20],
                "aporte_arl_patron": r[21],
                "aporte_ccf_patron": r[22],
                "provision_cesantias": r[23],
                "provision_intereses_cesantias": r[24],
                "provision_prima": r[25],
                "provision_vacaciones": r[26]
            })
            
        conn.close()
        return cabecera, detalles

    def actualizar_linea_nomina(self, id_detalle, dias_trabajados, horas_extras, otros_devengados, otras_deducciones):
        """
        Modifica los valores variables de un empleado en la nómina borrador y recalcula todo legalmente.
        """
        conn = self.db.connect()
        cursor = conn.cursor()
        try:
            # 1. Obtener datos actuales del empleado para la línea
            cursor.execute("""
                SELECT nd.id_nomina, emp.salario_base, emp.riesgo_arl, n.estado
                FROM nominas_detalle nd
                JOIN empleados emp ON nd.id_empleado = emp.id
                JOIN nominas n ON nd.id_nomina = n.id
                WHERE nd.id = ?
            """, (id_detalle,))
            info = cursor.fetchone()
            if not info:
                conn.close()
                return False, "La línea de nómina no existe."
            
            id_nomina, salario_base, riesgo_arl, estado_nomina = info
            if estado_nomina != 'BORRADOR':
                conn.close()
                return False, "No se pueden modificar registros de una nómina ya liquidada."

            # 2. Recalcular
            calcs = self.calcular_valores_empleado(
                salario_base=salario_base,
                riesgo_arl=riesgo_arl,
                dias_trabajados=dias_trabajados,
                horas_extras=horas_extras,
                otros_devengados=otros_devengados,
                otras_deducciones=otras_deducciones
            )
            
            # 3. Guardar recálculos
            cursor.execute("""
                UPDATE nominas_detalle SET
                    dias_trabajados = ?,
                    salario_devengado = ?,
                    auxilio_transporte = ?,
                    horas_extras_recargos = ?,
                    otros_devengados = ?,
                    deduccion_salud = ?,
                    deduccion_pension = ?,
                    deduccion_fsp = ?,
                    otras_deducciones = ?,
                    total_devengado = ?,
                    total_deducido = ?,
                    neto_pagar = ?,
                    ibc = ?,
                    aporte_salud_patron = ?,
                    aporte_pension_patron = ?,
                    aporte_arl_patron = ?,
                    aporte_ccf_patron = ?,
                    provision_cesantias = ?,
                    provision_intereses_cesantias = ?,
                    provision_prima = ?,
                    provision_vacaciones = ?
                WHERE id = ?
            """, (
                dias_trabajados, calcs["salario_devengado"], calcs["auxilio_transporte"],
                horas_extras, otros_devengados,
                calcs["deduccion_salud"], calcs["deduccion_pension"], calcs["deduccion_fsp"], otras_deducciones,
                calcs["total_devengado"], calcs["total_deducido"], calcs["neto_pagar"], calcs["ibc"],
                calcs["aporte_salud_patron"], calcs["aporte_pension_patron"], calcs["aporte_arl_patron"], calcs["aporte_ccf_patron"],
                calcs["provision_cesantias"], calcs["provision_intereses_cesantias"], calcs["provision_prima"], calcs["provision_vacaciones"],
                id_detalle
            ))

            # 4. Recalcular cabecera
            self._recalcular_totales_cabecera_tx(cursor, id_nomina)
            
            conn.commit()
            return True, "Registro de nómina actualizado correctamente."
        except Exception as e:
            conn.rollback()
            return False, str(e)
        finally:
            conn.close()

    def obtener_nominas(self):
        conn = self.db.connect()
        cursor = conn.cursor()
        cursor.execute("SELECT id, mes, anio, fecha_liquidacion, estado, total_devengados, total_deducciones, total_neto FROM nominas ORDER BY anio DESC, mes DESC")
        res = cursor.fetchall()
        conn.close()
        return res

    # --- CONTABILIZACIÓN E INTEGRACIÓN FINANCIERA ---
    def liquidar_y_contabilizar_nomina(self, id_nomina, id_usuario=1):
        """
        Cierra contablemente la nómina, genera el CUNE y crea el comprobante contable automático.
        Implementado de manera atómica con partida doble al centavo.
        """
        conn = self.db.connect()
        cursor = conn.cursor()
        try:
            # 1. Validar estado de la nómina
            cursor.execute("SELECT mes, anio, estado FROM nominas WHERE id = ?", (id_nomina,))
            cab = cursor.fetchone()
            if not cab:
                conn.close()
                return False, "La nómina no existe."
            
            mes, anio, estado = cab
            if estado != 'BORRADOR':
                conn.close()
                return False, "La nómina ya se encuentra liquidada y contabilizada."

            # 2. Cargar detalles
            cursor.execute("""
                SELECT nd.id, nd.id_empleado, emp.documento, emp.nombre_completo,
                       nd.salario_devengado, nd.auxilio_transporte, nd.horas_extras_recargos, nd.otros_devengados,
                       nd.deduccion_salud, nd.deduccion_pension, nd.deduccion_fsp, nd.otras_deducciones,
                       nd.total_devengado, nd.total_deducido, nd.neto_pagar, nd.ibc,
                       nd.aporte_salud_patron, nd.aporte_pension_patron, nd.aporte_arl_patron, nd.aporte_ccf_patron,
                       nd.provision_cesantias, nd.provision_intereses_cesantias, nd.provision_prima, nd.provision_vacaciones
                FROM nominas_detalle nd
                JOIN empleados emp ON nd.id_empleado = emp.id
                WHERE nd.id_nomina = ?
            """, (id_nomina,))
            detalles = cursor.fetchall()
            
            if not detalles:
                conn.close()
                return False, "La nómina no tiene ningún empleado asociado."

            # 3. Generar CUNE simulado (Nómina Electrónica Colombia DIAN)
            cune_seed = f"NOM-{id_nomina}-{mes}-{anio}-{datetime.datetime.now().isoformat()}"
            cune = hashlib.sha256(cune_seed.encode()).hexdigest()

            # 4. Obtener consecutivo del comprobante contable de tipo 'NOMINA'
            cursor.execute("SELECT COALESCE(MAX(numero), 0) + 1 FROM comprobantes WHERE tipo_comprobante = 'NOMINA'")
            numero_comprobante = cursor.fetchone()[0]
            
            # Último día del mes correspondiente a la nómina
            if mes in [1, 3, 5, 7, 8, 10, 12]:
                dia_fin = 31
            elif mes in [4, 6, 9, 11]:
                dia_fin = 30
            else:
                # Febrero
                dia_fin = 29 if anio % 4 == 0 else 28
                
            fecha_comprobante = f"{anio}-{str(mes).zfill(2)}-{dia_fin}"
            concepto_comprobante = f"LIQUIDACION Y CONTABILIZACION NOMINA MENSUAL PERIODO {str(mes).zfill(2)}/{anio}"

            # Insertar cabecera del comprobante contable
            cursor.execute("""
                INSERT INTO comprobantes (tipo_comprobante, numero, fecha, concepto, id_usuario)
                VALUES ('NOMINA', ?, ?, ?, ?)
            """, (numero_comprobante, fecha_comprobante, concepto_comprobante, id_usuario))
            id_comprobante = cursor.lastrowid

            # Helper para insertar detalles de comprobante
            def add_comprobante_linea(cuenta, tercero, debito, credito, desc):
                # Validar existencia de la cuenta en cuentas_puc
                cursor.execute("SELECT COUNT(*) FROM cuentas_puc WHERE codigo = ?", (cuenta,))
                if cursor.fetchone()[0] == 0:
                    raise ValueError(f"La cuenta contable '{cuenta}' no está registrada en el PUC.")
                
                cursor.execute("""
                    INSERT INTO comprobantes_detalle (id_comprobante, codigo_cuenta, id_tercero, debito, credito, descripcion)
                    VALUES (?, ?, ?, ?, ?, ?)
                """, (id_comprobante, cuenta, str(tercero), round(debito, 2), round(credito, 2), desc.upper()))

            # 5. Generar movimientos contables de nómina por empleado (para mantener auxiliar de terceros perfecto)
            for det in detalles:
                (nd_id, emp_id, doc, nombre,
                 sal_dev, aux_trans, h_extras, o_dev,
                 ded_salud, ded_pension, ded_fsp, o_ded,
                 tot_dev, tot_ded, neto, ibc,
                 ap_salud, ap_pension, ap_arl, ap_ccf,
                 prov_ces, prov_int_ces, prov_prima, prov_vac) = det

                desc_emp = f"NOMINA {str(mes).zfill(2)}/{anio} - {nombre}"

                # ---- DÉBITOS (GASTOS) ----
                # Gasto Sueldo (510506) - Salario devengado, horas extras, otros devengados
                base_sueldo = sal_dev + h_extras + o_dev
                if base_sueldo > 0:
                    add_comprobante_linea('510506', doc, base_sueldo, 0.0, desc_emp)
                
                # Gasto Auxilio de Transporte (510527)
                if aux_trans > 0:
                    add_comprobante_linea('510527', doc, aux_trans, 0.0, desc_emp)
                
                # Gasto Salud Empleador (510569)
                if ap_salud > 0:
                    add_comprobante_linea('510569', doc, ap_salud, 0.0, desc_emp)
                
                # Gasto Pensión Empleador (510570)
                if ap_pension > 0:
                    add_comprobante_linea('510570', doc, ap_pension, 0.0, desc_emp)
                
                # Gasto ARL (510568)
                if ap_arl > 0:
                    add_comprobante_linea('510568', doc, ap_arl, 0.0, desc_emp)
                
                # Gasto Caja Compensación (510572)
                if ap_ccf > 0:
                    add_comprobante_linea('510572', doc, ap_ccf, 0.0, desc_emp)
                
                # Gasto Cesantías (510530)
                if prov_ces > 0:
                    add_comprobante_linea('510530', doc, prov_ces, 0.0, desc_emp)
                
                # Gasto Intereses sobre Cesantías (510533)
                if prov_int_ces > 0:
                    add_comprobante_linea('510533', doc, prov_int_ces, 0.0, desc_emp)
                
                # Gasto Prima (510536)
                if prov_prima > 0:
                    add_comprobante_linea('510536', doc, prov_prima, 0.0, desc_emp)
                
                # Gasto Vacaciones (510539)
                if prov_vac > 0:
                    add_comprobante_linea('510539', doc, prov_vac, 0.0, desc_emp)

                # ---- CRÉDITOS (PASIVOS Y DEDUCCIONES) ----
                # Pasivo Salarios por Pagar (250505) - Neto a pagar al empleado
                if neto > 0:
                    add_comprobante_linea('250505', doc, 0.0, neto, desc_emp)
                
                # Pasivo Salud por Pagar (237005) - Deducción empleado + aporte patronal
                total_salud_pasivo = ded_salud + ap_salud
                if total_salud_pasivo > 0:
                    add_comprobante_linea('237005', doc, 0.0, total_salud_pasivo, desc_emp)
                
                # Pasivo Pensión por Pagar (238030) - Deducción empleado + FSP + aporte patronal
                total_pension_pasivo = ded_pension + ded_fsp + ap_pension
                if total_pension_pasivo > 0:
                    add_comprobante_linea('238030', doc, 0.0, total_pension_pasivo, desc_emp)
                
                # Pasivo ARL por Pagar (237006)
                if ap_arl > 0:
                    add_comprobante_linea('237006', doc, 0.0, ap_arl, desc_emp)
                
                # Pasivo CCF por Pagar (237010)
                if ap_ccf > 0:
                    add_comprobante_linea('237010', doc, 0.0, ap_ccf, desc_emp)
                
                # Pasivo Cesantías Consolidadas (261005)
                if prov_ces > 0:
                    add_comprobante_linea('261005', doc, 0.0, prov_ces, desc_emp)
                
                # Pasivo Intereses Cesantías Consolidados (261010)
                if prov_int_ces > 0:
                    add_comprobante_linea('261010', doc, 0.0, prov_int_ces, desc_emp)
                
                # Pasivo Primas Consolidadas (261020)
                if prov_prima > 0:
                    add_comprobante_linea('261020', doc, 0.0, prov_prima, desc_emp)
                
                # Pasivo Vacaciones Consolidadas (261015)
                if prov_vac > 0:
                    add_comprobante_linea('261015', doc, 0.0, prov_vac, desc_emp)
                
                # Pasivo Otras Deducciones (237095) - Si aplica
                if o_ded > 0:
                    add_comprobante_linea('237095', doc, 0.0, o_ded, desc_emp)

            # Verificar la Partida Doble totalizada del comprobante
            cursor.execute("""
                SELECT SUM(debito), SUM(credito) FROM comprobantes_detalle WHERE id_comprobante = ?
            """, (id_comprobante,))
            sumas = cursor.fetchone()
            sum_deb = round(sumas[0] or 0.0, 2)
            sum_cred = round(sumas[1] or 0.0, 2)
            
            if abs(sum_deb - sum_cred) > 0.01:
                raise ValueError(f"Descuadre en el asiento contable: Débitos ({sum_deb:,.2f}) != Créditos ({sum_cred:,.2f}) por {abs(sum_deb-sum_cred):,.2f}.")

            # 6. Actualizar cabecera de la nómina
            cursor.execute("""
                UPDATE nominas SET
                    estado = 'LIQUIDADA',
                    cune = ?
                WHERE id = ?
            """, (cune, id_nomina))

            conn.commit()
            return True, f"Nómina de {mes}/{anio} liquidada y contabilizada correctamente en el comprobante NOMINA-{numero_comprobante}."
        except Exception as e:
            conn.rollback()
            return False, str(e)
        finally:
            conn.close()
