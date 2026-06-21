import sqlite3
import hashlib
import datetime
import xml.etree.ElementTree as ET
import time

class DianLogic:
    """
    Clase que implementa el módulo de Integración Electrónica con la DIAN (Fase C).
    Soporta la generación de XML UBL 2.1, firmado digital (simulado), cálculo de CUFE y
    la simulación del Web Service oficial de validación previa de la DIAN en Colombia (2026).
    
    Esta clase está diseñada con puntos de extensión claros (placeholders) para que
    un desarrollador pueda integrar en el futuro certificados digitales y Web Services reales.
    """
    
    # Parámetros del Emisor (Datos de PymeControl o del Negocio Real)
    # NOTA: Estos campos pueden ser configurados en el futuro mediante archivo de config o variables de entorno.
    EMISOR_NIT = "800220330"
    EMISOR_DV = "3"
    EMISOR_NOMBRE = "PYMECONTROL SOLUCIONES S.A.S."
    EMISOR_REGIMEN = "RESPONSABLE DE IVA"
    EMISOR_RESPONSABILIDAD = "O-47" # Regimen ordinario / Comerciante
    EMISOR_DIRECCION = "CARRERA 7 #156-80"
    EMISOR_CIUDAD = "BOGOTA"
    EMISOR_DEPARTAMENTO = "BOGOTA D.C."
    EMISOR_PAIS = "CO"

    # PLACEHOLDER DE CONFIGURACIÓN REAL DE LA DIAN:
    # URL de endpoints SOAP / REST de la DIAN en ambiente de Pruebas (Habilitación) y Producción.
    DIAN_ENDPOINT_TEST = "https://vpfe-hab.dian.gov.co/wcf/facturaelectronica.svc"
    DIAN_ENDPOINT_PROD = "https://vpfe.dian.gov.co/wcf/facturaelectronica.svc"
    
    def __init__(self, db_manager):
        self.db = db_manager

    def calcular_cufe(self, prefijo, numero, fecha, total_bruto, total_iva, total_inc, total_neto, cliente_nit):
        """
        Calcula el Código Único de Factura Electrónica (CUFE) o Código Único de Documento Equivalente (CUDG).
        Fórmula reglamentaria de la DIAN (con hash SHA-384):
        CUFE = SHA-384(NumFac + FecFac + HorFac + ValFac + CodImp1 + ValImp1 + CodImp2 + ValImp2 + ValFacNet + NitOfe + DocAdq)
        """
        # Formatear valores para eliminar decimales innecesarios o separadores al concatenar
        num_str = f"{prefijo or ''}{numero}"
        fecha_str = str(fecha).replace(" ", "T")
        
        val_fac = f"{float(total_bruto):.2f}"
        val_iva = f"{float(total_iva):.2f}"
        val_inc = f"{float(total_inc):.2f}"
        val_net = f"{float(total_neto):.2f}"
        
        # Concatenar cadena de entrada oficial del CUFE
        cadena_cufe = (
            f"{num_str}"
            f"{fecha_str}"
            f"{val_fac}"
            f"01{val_iva}"   # 01 = Código DIAN del IVA
            f"04{val_inc}"   # 04 = Código DIAN del Impuesto al Consumo (INC)
            f"{val_net}"
            f"{self.EMISOR_NIT}"
            f"{cliente_nit}"
        )
        
        # Calcular el hash SHA-384
        sha = hashlib.sha384(cadena_cufe.encode('utf-8'))
        return sha.hexdigest()

    def generar_xml_ubl_21(self, venta_data, cliente_data, items_data, cufe_val, firma_placeholder="FIRMADO_XML_DSIG_SHA256_MOCK"):
        """
        Genera el contenido del archivo XML estructurado cumpliendo con el estándar UBL 2.1
        de facturación electrónica en Colombia.
        """
        fecha_solo = venta_data['fecha_venta'][:10]
        hora_solo = venta_data['fecha_venta'][11:19] if len(venta_data['fecha_venta']) > 11 else "00:00:00"
        
        prefijo = venta_data['prefijo_factura'] or ""
        numero = venta_data['numero_factura']
        num_factura = f"{prefijo}-{numero}" if prefijo else str(numero)
        
        # Crear estructura XML usando f-strings para mantener el formato limpio y pedagógico
        xml_template = f"""<?xml version="1.0" encoding="UTF-8" standalone="no"?>
<Invoice xmlns="urn:oasis:names:specification:ubl:schema:xsd:Invoice-2"
         xmlns:cac="urn:oasis:names:specification:ubl:schema:xsd:CommonAggregateComponents-2"
         xmlns:cbc="urn:oasis:names:specification:ubl:schema:xsd:CommonBasicComponents-2"
         xmlns:ds="http://www.w3.org/2000/09/xmldsig#"
         xmlns:ext="urn:oasis:names:specification:ubl:schema:xsd:CommonExtensionComponents-2">
    <ext:UBLExtensions>
        <ext:UBLExtension>
            <ext:ExtensionContent>
                <!-- PLACEHOLDER DE FIRMA DIGITAL REAL -->
                <!-- Aquí se inserta el bloque <ds:Signature> firmado usando criptografía XMLDsig y
                     el certificado digital X.509 (.p12/.pfx) del emisor. -->
                <ds:Signature Id="xmldsig-signature">
                    <ds:SignedInfo>
                        <ds:CanonicalizationMethod Algorithm="http://www.w3.org/TR/2001/REC-xml-c14n-20010315" />
                        <ds:SignatureMethod Algorithm="http://www.w3.org/2001/04/xmldsig-more#rsa-sha256" />
                        <ds:Reference URI="">
                            <ds:Transforms>
                                <ds:Transform Algorithm="http://www.w3.org/2000/09/xmldsig#enveloped-signature" />
                            </ds:Transforms>
                            <ds:DigestMethod Algorithm="http://www.w3.org/2001/04/xmlenc#sha256" />
                            <ds:DigestValue>{firma_placeholder}</ds:DigestValue>
                        </ds:Reference>
                    </ds:SignedInfo>
                    <ds:SignatureValue>MOCK_SIGNATURE_VALUE_HASH_HEX_BASE64_PLACEHOLDER</ds:SignatureValue>
                    <ds:KeyInfo>
                        <ds:X509Data>
                            <ds:X509Certificate>MOCK_X509_CERTIFICATE_PEM_FORMAT_COLOMBIA_DIAN</ds:X509Certificate>
                        </ds:X509Data>
                    </ds:KeyInfo>
                </ds:Signature>
            </ext:ExtensionContent>
        </ext:UBLExtension>
    </ext:UBLExtensions>
    <cbc:UBLVersionID>2.1</cbc:UBLVersionID>
    <cbc:CustomizationID>10</cbc:CustomizationID>
    <cbc:ProfileID>DIAN 2.1</cbc:ProfileID>
    <cbc:ProfileExecutionID>1</cbc:ProfileExecutionID>
    <cbc:ID>{num_factura}</cbc:ID>
    <cbc:UUID schemeName="CUFE-SHA384">{cufe_val}</cbc:UUID>
    <cbc:IssueDate>{fecha_solo}</cbc:IssueDate>
    <cbc:IssueTime>{hora_solo}-05:00</cbc:IssueTime>
    <cbc:InvoiceTypeCode>01</cbc:InvoiceTypeCode> <!-- 01 = Factura Electrónica de Venta -->
    <cbc:DocumentCurrencyCode>COP</cbc:DocumentCurrencyCode>
    
    <!-- Información del Emisor (Vendedor) -->
    <cac:AccountingSupplierParty>
        <cbc:AdditionalAccountID>2</cbc:AdditionalAccountID> <!-- 2 = Persona Jurídica -->
        <cac:Party>
            <cac:PartyName>
                <cbc:Name>{self.EMISOR_NOMBRE}</cbc:Name>
            </cac:PartyName>
            <cac:PhysicalLocation>
                <cac:Address>
                    <cbc:AddressLine>{self.EMISOR_DIRECCION}</cbc:AddressLine>
                    <cbc:CityName>{self.EMISOR_CIUDAD}</cbc:CityName>
                    <cbc:CountrySubentity>{self.EMISOR_DEPARTAMENTO}</cbc:CountrySubentity>
                    <cac:Country>
                        <cbc:IdentificationCode>{self.EMISOR_PAIS}</cbc:IdentificationCode>
                    </cac:Country>
                </cac:Address>
            </cac:PhysicalLocation>
            <cac:PartyTaxScheme>
                <cbc:RegistrationName>{self.EMISOR_NOMBRE}</cbc:RegistrationName>
                <cbc:CompanyID schemeAgencyID="195" schemeID="{self.EMISOR_DV}">{self.EMISOR_NIT}</cbc:CompanyID>
                <cac:TaxScheme>
                    <cbc:ID>01</cbc:ID> <!-- 01 = IVA -->
                    <cbc:Name>IVA</cbc:Name>
                </cac:TaxScheme>
            </cac:PartyTaxScheme>
        </cac:Party>
    </cac:AccountingSupplierParty>
    
    <!-- Información del Adquirente (Comprador) -->
    <cac:AccountingCustomerParty>
        <cbc:AdditionalAccountID>{'1' if cliente_data['tipo_persona'] == 'NATURAL' else '2'}</cbc:AdditionalAccountID>
        <cac:Party>
            <cac:PartyName>
                <cbc:Name>{cliente_data['nombre']}</cbc:Name>
            </cac:PartyName>
            <cac:PhysicalLocation>
                <cac:Address>
                    <cbc:AddressLine>{cliente_data['direccion'] or 'DIRECCION CONOCIDA'}</cbc:AddressLine>
                    <cbc:CityName>{cliente_data['ciudad']}</cbc:CityName>
                    <cbc:CountrySubentity>{cliente_data['departamento']}</cbc:CountrySubentity>
                    <cac:Country>
                        <cbc:IdentificationCode>CO</cbc:IdentificationCode>
                    </cac:Country>
                </cac:Address>
            </cac:PhysicalLocation>
            <cac:PartyTaxScheme>
                <cbc:RegistrationName>{cliente_data['nombre']}</cbc:RegistrationName>
                <cbc:CompanyID schemeAgencyID="195" schemeID="{cliente_data['digito_verificacion'] or '0'}">{cliente_data['nit']}</cbc:CompanyID>
                <cac:TaxScheme>
                    <cbc:ID>ZZ</cbc:ID> <!-- ZZ = No aplica impuesto específico directo -->
                    <cbc:Name>No aplica</cbc:Name>
                </cac:TaxScheme>
            </cac:PartyTaxScheme>
        </cac:Party>
    </cac:AccountingCustomerParty>
    
    <!-- Medios de Pago -->
    <cac:PaymentMeans>
        <cbc:ID>1</cbc:ID>
        <cbc:PaymentMeansCode>{'10' if venta_data['medio_pago'] == 'EFECTIVO' else '30' if venta_data['medio_pago'] == 'CREDITO' else '42'}</cbc:PaymentMeansCode>
        <cbc:PaymentDueDate>{fecha_solo}</cbc:PaymentDueDate>
    </cac:PaymentMeans>
    
    <!-- Totales de Impuestos de la Factura -->
    <cac:TaxTotal>
        <cbc:TaxAmount currencyID="COP">{float(venta_data['total_iva'] + venta_data['impuesto_consumo'] + venta_data['impuesto_bolsas']):.2f}</cbc:TaxAmount>
        <cac:TaxSubtotal>
            <cbc:TaxableAmount currencyID="COP">{float(venta_data['total_bruto']):.2f}</cbc:TaxableAmount>
            <cbc:TaxAmount currencyID="COP">{float(venta_data['total_iva']):.2f}</cbc:TaxAmount>
            <cac:TaxScheme>
                <cbc:ID>01</cbc:ID>
                <cbc:Name>IVA</cbc:Name>
            </cac:TaxScheme>
        </cac:TaxSubtotal>
    </cac:TaxTotal>
    
    <!-- Resumen de Totales Monetarios -->
    <cac:LegalMonetaryTotal>
        <cbc:LineExtensionAmount currencyID="COP">{float(venta_data['total_bruto']):.2f}</cbc:LineExtensionAmount>
        <cbc:TaxExclusiveAmount currencyID="COP">{float(venta_data['total_bruto']):.2f}</cbc:TaxExclusiveAmount>
        <cbc:TaxInclusiveAmount currencyID="COP">{float(venta_data['total_neto']):.2f}</cbc:TaxInclusiveAmount>
        <cbc:PayableAmount currencyID="COP">{float(venta_data['total_neto']):.2f}</cbc:PayableAmount>
    </cac:LegalMonetaryTotal>
"""

        # Agregar los detalles de las líneas de productos
        for idx, item in enumerate(items_data, 1):
            prod_subt = float(item['cantidad']) * float(item['precio_venta_unitario'])
            prod_iva = float(item['valor_iva'])
            xml_template += f"""
    <!-- Línea de ítem #{idx} -->
    <cac:InvoiceLine>
        <cbc:ID>{idx}</cbc:ID>
        <cbc:InvoicedQuantity unitCode="94">{float(item['cantidad']):.2f}</cbc:InvoicedQuantity>
        <cbc:LineExtensionAmount currencyID="COP">{prod_subt:.2f}</cbc:LineExtensionAmount>
        <cac:Item>
            <cbc:Description>{item['nombre']}</cbc:Description>
            <cac:StandardItemIdentification>
                <cbc:ID>{item['sku']}</cbc:ID>
            </cac:StandardItemIdentification>
        </cac:Item>
        <cac:Price>
            <cbc:PriceAmount currencyID="COP">{float(item['precio_venta_unitario']):.2f}</cbc:PriceAmount>
        </cac:Price>
    </cac:InvoiceLine>"""

        xml_template += "\n</Invoice>"
        return xml_template

    def generar_application_response_dian(self, prefijo, numero, cufe_val, estado="APROBADA", error_msg=""):
        """
        Genera un XML del ApplicationResponse simulando la respuesta oficial
        de validación previa emitida por la DIAN en Colombia.
        """
        fecha_c = datetime.datetime.now().strftime("%Y-%m-%d")
        hora_c = datetime.datetime.now().strftime("%H:%M:%S")
        num_factura = f"{prefijo}-{numero}" if prefijo else str(numero)
        
        status_code = "02" if estado == "APROBADA" else "04"
        status_desc = "DOCUMENTO VALIDADO Y APROBADO POR LA DIAN" if estado == "APROBADA" else f"DOCUMENTO RECHAZADO: {error_msg}"
        
        xml_resp = f"""<?xml version="1.0" encoding="UTF-8"?>
<ApplicationResponse xmlns="urn:oasis:names:specification:ubl:schema:xsd:ApplicationResponse-2"
                     xmlns:cac="urn:oasis:names:specification:ubl:schema:xsd:CommonAggregateComponents-2"
                     xmlns:cbc="urn:oasis:names:specification:ubl:schema:xsd:CommonBasicComponents-2">
    <cbc:ID>DIAN-AR-{cufe_val[:8].upper()}</cbc:ID>
    <cbc:UUID>{hashlib.md5(cufe_val.encode()).hexdigest()}</cbc:UUID>
    <cbc:IssueDate>{fecha_c}</cbc:IssueDate>
    <cbc:IssueTime>{hora_c}-05:00</cbc:IssueTime>
    <cac:SenderParty>
        <cac:PartyName>
            <cbc:Name>DIAN - Direccion de Impuestos y Aduanas Nacionales</cbc:Name>
        </cac:PartyName>
    </cac:SenderParty>
    <cac:ReceiverParty>
        <cac:PartyName>
            <cbc:Name>{self.EMISOR_NOMBRE}</cbc:Name>
        </cac:PartyName>
    </cac:ReceiverParty>
    <cac:DocumentResponse>
        <cac:Response>
            <cbc:ResponseCode>{status_code}</cbc:ResponseCode>
            <cbc:Description>{status_desc}</cbc:Description>
        </cac:Response>
        <cac:DocumentReference>
            <cbc:ID>{num_factura}</cbc:ID>
            <cbc:UUID>{cufe_val}</cbc:UUID>
            <cbc:DocumentTypeCode>01</cbc:DocumentTypeCode>
        </cac:DocumentReference>
    </cac:DocumentResponse>
</ApplicationResponse>"""
        return xml_resp

    def transmitir_a_dian(self, id_venta):
        """
        Realiza la transmisión electrónica sincrónica simulada de la venta a la DIAN.
        Genera el XML UBL 2.1, calcula el CUFE, firma el documento, invoca al Web Service
        simulado, y registra la respuesta de validación previa en la base de datos.
        
        Retorna:
            (success, estado_dian, mensaje)
        """
        conn = self.db.connect()
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()
        
        try:
            # 1. Obtener la cabecera de la venta
            cursor.execute("""
                SELECT v.*, c.nit, c.nombre, c.tipo_documento, c.tipo_persona, c.ciudad, c.departamento, c.direccion, c.digito_verificacion
                FROM ventas v
                JOIN clientes c ON v.id_cliente = c.id
                WHERE v.id = ?
            """, (id_venta,))
            venta = cursor.fetchone()
            if not venta:
                return False, "PENDIENTE", f"La venta ID {id_venta} no existe en el sistema."
            
            # Si ya está aprobada, no hacer nada
            if venta['estado_dian'] == 'APROBADA':
                return True, "APROBADA", f"La venta ya fue transmitida y aprobada por la DIAN anteriormente."

            # 2. Obtener el detalle de la venta
            cursor.execute("""
                SELECT vd.*, p.sku, p.nombre, p.referencia 
                FROM ventas_detalle vd
                JOIN productos p ON vd.id_producto = p.id
                WHERE vd.id_venta = ?
            """, (id_venta,))
            detalles_row = cursor.fetchall()
            items_list = [dict(row) for row in detalles_row]

            # Convertir objetos Row a diccionarios
            venta_dict = dict(venta)
            cliente_dict = {
                'nit': venta['nit'],
                'nombre': venta['nombre'],
                'tipo_documento': venta['tipo_documento'],
                'tipo_persona': venta['tipo_persona'],
                'ciudad': venta['ciudad'],
                'departamento': venta['departamento'],
                'direccion': venta['direccion'],
                'digito_verificacion': venta['digito_verificacion']
            }

            # 3. Calcular CUFE
            cufe_val = self.calcular_cufe(
                prefijo=venta_dict['prefijo_factura'],
                numero=venta_dict['numero_factura'],
                fecha=venta_dict['fecha_venta'],
                total_bruto=venta_dict['total_bruto'],
                total_iva=venta_dict['total_iva'],
                total_inc=venta_dict['impuesto_consumo'],
                total_neto=venta_dict['total_neto'],
                cliente_nit=venta_dict['nit']
            )

            # 4. Generar XML UBL 2.1
            # Para fines demostrativos, calculamos una firma hash mock
            firma_mock = hashlib.sha256(f"{cufe_val}_firma_certificado".encode()).hexdigest()
            xml_doc = self.generar_xml_ubl_21(venta_dict, cliente_dict, items_list, cufe_val, firma_mock)

            # 5. SIMULACIÓN DE CONEXIÓN A LA DIAN (WEB SERVICE API CALL)
            # Simulamos un leve delay de red (0.3 segundos)
            time.sleep(0.3)
            
            # Lógica de Validación Previa:
            # Simulamos que la DIAN aprueba el 97% de las ventas.
            # Fallará (Rechazará) si el NIT del adquirente contiene caracteres no numéricos y no es Consumidor Final,
            # o si el consecutivo de la factura es negativo (inconsistencias en numeración).
            estado_dian_res = "APROBADA"
            msg_error = ""
            
            # Regla de rechazo simulada para validación del adquirente
            if not venta_dict['nit'].isdigit() and venta_dict['nit'] != '222222222222':
                estado_dian_res = "RECHAZADA"
                msg_error = "NIT del Adquirente posee formato incorrecto o contiene caracteres no numéricos."
            elif int(venta_dict['numero_factura'] or 0) <= 0:
                estado_dian_res = "RECHAZADA"
                msg_error = "Consecutivo de factura es inválido o menor a 1."

            # Generar ApplicationResponse
            xml_resp = self.generar_application_response_dian(
                prefijo=venta_dict['prefijo_factura'],
                numero=venta_dict['numero_factura'],
                cufe_val=cufe_val,
                estado=estado_dian_res,
                error_msg=msg_error
            )

            # 6. Actualizar atómicamente la venta en la Base de Datos
            fecha_hoy = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            
            cursor.close()
            cursor = conn.cursor()
            cursor.execute("""
                UPDATE ventas SET
                    estado_dian = ?,
                    cufe = ?,
                    xml_documento = ?,
                    xml_respuesta = ?,
                    fecha_transmision = ?
                WHERE id = ?
            """, (estado_dian_res, cufe_val, xml_doc, xml_resp, fecha_hoy, id_venta))
            
            conn.commit()
            
            if estado_dian_res == "APROBADA":
                return True, "APROBADA", f"Factura #{venta_dict['prefijo_factura'] or ''}-{venta_dict['numero_factura']} transmitida y aprobada por la DIAN. CUFE: {cufe_val[:15]}..."
            else:
                return False, "RECHAZADA", f"Factura rechazada por la DIAN: {msg_error}"
                
        except Exception as e:
            # Contingencia Offline de Red:
            # Si hay algún fallo en la comunicación (excepciones de conexión o base de datos),
            # dejamos la venta en estado 'PENDIENTE' para su posterior reintento.
            if conn: conn.rollback()
            return False, "PENDIENTE", f"Fallo de conexión o contingencia DIAN: {str(e)}"
        finally:
            if conn: conn.close()
